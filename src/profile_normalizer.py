"""Normalización e indexación de perfiles v1/v2 y promoción automática de evidencias."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Literal

from pydantic import Field

from src.schema import (
    Achievement,
    Certification,
    Education,
    Experience,
    Language,
    Profile,
    Project,
    Reference,
    Responsibility,
    SkillEntry,
    Skills,
    _StrictModel,
)

SourceKind = Literal[
    "experience",
    "responsibility",
    "achievement",
    "project",
    "skill",
    "education",
    "certification",
    "language",
    "reference",
]

_LEFT_BOUNDARY = r"(?:^|(?<=[\s(\[{,;/:\"'\u2014\u2013]))"
_RIGHT_BOUNDARY = (
    r"(?:$|(?=[\s)\]},;:/\"'!?\u2014\u2013\u2026])|(?=\.(?:\s|$|[,;:)\]}!?])))"
)


def _normalize_name(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().casefold())


def _clean_id(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _make_deterministic_id(prefix: str, key_parts: tuple[object, ...], used_ids: set[str]) -> str:
    payload = json.dumps(key_parts, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:10]
    candidate = f"{prefix}_{digest}"
    if candidate not in used_ids:
        used_ids.add(candidate)
        return candidate
    suffix = 2
    while f"{candidate}_{suffix}" in used_ids:
        suffix += 1
    unique = f"{candidate}_{suffix}"
    used_ids.add(unique)
    return unique


def _iter_skill_categories(skills: Skills) -> list[tuple[str, list[str]]]:
    categories: list[tuple[str, list[str]]] = []
    for field_name in type(skills).model_fields:
        values = getattr(skills, field_name)
        if isinstance(values, list):
            categories.append((field_name, values))
    for extra_name, extra_values in (skills.model_extra or {}).items():
        if isinstance(extra_values, list):
            categories.append((extra_name, extra_values))
    return categories


def _compile_term_pattern(term: str) -> re.Pattern[str] | None:
    parts = term.strip().split()
    if not parts:
        return None
    escaped = r"\s+".join(re.escape(part) for part in parts)
    return re.compile(f"{_LEFT_BOUNDARY}{escaped}{_RIGHT_BOUNDARY}", re.IGNORECASE)


def _skill_matches_texts(skill: SkillEntry, texts: list[str | None]) -> bool:
    terms = [skill.name, *skill.synonyms]
    patterns = [pattern for term in terms if (pattern := _compile_term_pattern(term)) is not None]
    if not patterns:
        return False
    for text in texts:
        if not text:
            continue
        for pattern in patterns:
            if pattern.search(text):
                return True
    return False


class SourceItem(_StrictModel):
    """Entrada indexada de cualquier entidad con ID dentro del perfil."""

    id: str
    kind: SourceKind
    text: str
    parent_id: str | None = None

    @property
    def summary(self) -> str:
        return self.text


class NormalizedProfile(_StrictModel):
    """Perfil normalizado a v2 junto con su índice por ID y helpers de consulta."""

    profile: Profile
    id_index: dict[str, SourceItem] = Field(default_factory=dict)

    def get(self, item_id: str) -> SourceItem | None:
        return self.id_index.get(item_id)

    def items_by_kind(self, kind: str) -> list[SourceItem]:
        return [item for item in self.id_index.values() if item.kind == kind]

    def evidence_for_skill(self, skill_id: str) -> list[SourceItem]:
        for skill in self.profile.skill_entries:
            if skill.id == skill_id:
                return [
                    self.id_index[eid]
                    for eid in skill.evidence_ids
                    if eid in self.id_index
                ]
        return []

    def find_skills(self, query: str) -> list[SkillEntry]:
        q = _normalize_name(query)
        if not q:
            return []
        exact: list[SkillEntry] = []
        partial: list[SkillEntry] = []
        for skill in self.profile.skill_entries:
            candidates = [skill.name, *skill.synonyms]
            if skill.concept:
                candidates.append(skill.concept)
            norm_candidates = [_normalize_name(c) for c in candidates if c.strip()]
            if q in norm_candidates:
                exact.append(skill)
                continue
            if any(q in c for c in norm_candidates) or q in _normalize_name(skill.category):
                partial.append(skill)
        return [*exact, *partial]


def _collect_existing_ids(profile: Profile) -> set[str]:
    used: set[str] = set()
    for exp in profile.experience:
        if cid := _clean_id(exp.id):
            used.add(cid)
        for resp in exp.responsibilities:
            if cid := _clean_id(resp.id):
                used.add(cid)
        for ach in exp.achievements:
            if cid := _clean_id(ach.id):
                used.add(cid)
    for collection in (
        profile.projects,
        profile.skill_entries,
        profile.education,
        profile.certifications,
        profile.languages,
        profile.references,
    ):
        for item in collection:
            if cid := _clean_id(item.id):
                used.add(cid)
    return used


def normalize_profile(profile: Profile) -> NormalizedProfile:
    """Normaliza un perfil v1 o v2 a schema_version=2 sin mutar la entrada."""
    used_ids = _collect_existing_ids(profile)
    id_index: dict[str, SourceItem] = {}

    normalized_experience: list[Experience] = []
    for exp in profile.experience:
        exp_id = _clean_id(exp.id) or _make_deterministic_id(
            "exp",
            (exp.company, exp.title, exp.start, exp.end or "", exp.location or ""),
            used_ids,
        )
        exp_summary = f"{exp.title} @ {exp.company} ({exp.start} - {exp.end or 'present'})"
        id_index[exp_id] = SourceItem(id=exp_id, kind="experience", text=exp_summary)

        normalized_resps: list[Responsibility] = []
        for resp in exp.responsibilities:
            resp_id = _clean_id(resp.id) or _make_deterministic_id(
                "resp", (exp_id, resp.text, tuple(resp.tags)), used_ids
            )
            normalized_resps.append(
                Responsibility(id=resp_id, text=resp.text, tags=list(resp.tags))
            )
            id_index[resp_id] = SourceItem(
                id=resp_id, kind="responsibility", text=resp.text, parent_id=exp_id
            )

        normalized_achs: list[Achievement] = []
        for ach in exp.achievements:
            ach_id = _clean_id(ach.id) or _make_deterministic_id(
                "ach",
                (exp_id, ach.text, tuple(ach.tags), tuple(ach.metrics or ())),
                used_ids,
            )
            normalized_achs.append(
                Achievement(
                    id=ach_id,
                    text=ach.text,
                    tags=list(ach.tags),
                    metrics=list(ach.metrics) if ach.metrics is not None else None,
                )
            )
            id_index[ach_id] = SourceItem(
                id=ach_id, kind="achievement", text=ach.text, parent_id=exp_id
            )

        normalized_experience.append(
            exp.model_copy(
                update={
                    "id": exp_id,
                    "achievements": normalized_achs,
                    "responsibilities": normalized_resps,
                },
                deep=True,
            )
        )

    normalized_projects: list[Project] = []
    for proj in profile.projects:
        proj_id = _clean_id(proj.id) or _make_deterministic_id(
            "proj", (proj.name, proj.description, proj.link or ""), used_ids
        )
        proj_summary = f"{proj.name}: {proj.description}" if proj.description else proj.name
        normalized_projects.append(proj.model_copy(update={"id": proj_id}, deep=True))
        id_index[proj_id] = SourceItem(id=proj_id, kind="project", text=proj_summary)

    normalized_education: list[Education] = []
    for edu in profile.education:
        edu_id = _clean_id(edu.id) or _make_deterministic_id(
            "edu", (edu.institution, edu.degree, edu.dates or ""), used_ids
        )
        edu_summary = f"{edu.degree} - {edu.institution}"
        normalized_education.append(edu.model_copy(update={"id": edu_id}, deep=True))
        id_index[edu_id] = SourceItem(id=edu_id, kind="education", text=edu_summary)

    normalized_certs: list[Certification] = []
    for cert in profile.certifications:
        cert_id = _clean_id(cert.id) or _make_deterministic_id(
            "cert", (cert.name, cert.issuer or "", cert.date or ""), used_ids
        )
        cert_summary = f"{cert.name} ({cert.issuer})" if cert.issuer else cert.name
        normalized_certs.append(cert.model_copy(update={"id": cert_id}, deep=True))
        id_index[cert_id] = SourceItem(
            id=cert_id, kind="certification", text=cert_summary
        )

    normalized_langs: list[Language] = []
    for lang in profile.languages:
        lang_id = _clean_id(lang.id) or _make_deterministic_id(
            "lang", (lang.name, lang.level), used_ids
        )
        normalized_langs.append(lang.model_copy(update={"id": lang_id}, deep=True))
        id_index[lang_id] = SourceItem(
            id=lang_id, kind="language", text=f"{lang.name} ({lang.level})"
        )

    normalized_refs: list[Reference] = []
    for ref in profile.references:
        ref_id = _clean_id(ref.id) or _make_deterministic_id(
            "ref", (ref.name, ref.role or "", ref.company or ""), used_ids
        )
        ref_summary = f"{ref.name} - {ref.role}" if ref.role else ref.name
        normalized_refs.append(ref.model_copy(update={"id": ref_id}, deep=True))
        id_index[ref_id] = SourceItem(id=ref_id, kind="reference", text=ref_summary)

    normalized_skills: list[SkillEntry] = []
    known_skill_names: set[str] = set()

    for entry in profile.skill_entries:
        skill_id = _clean_id(entry.id) or _make_deterministic_id(
            "skill",
            (_normalize_name(entry.name), _normalize_name(entry.category)),
            used_ids,
        )
        normalized_entry = entry.model_copy(update={"id": skill_id}, deep=True)
        normalized_skills.append(normalized_entry)
        id_index[skill_id] = SourceItem(id=skill_id, kind="skill", text=entry.name)
        known_skill_names.add(_normalize_name(entry.name))
        for syn in entry.synonyms:
            if syn.strip():
                known_skill_names.add(_normalize_name(syn))

    for category, items in _iter_skill_categories(profile.skills):
        for raw_name in items:
            clean_name = raw_name.strip()
            if not clean_name:
                continue
            norm_name = _normalize_name(clean_name)
            if norm_name in known_skill_names:
                continue
            known_skill_names.add(norm_name)
            skill_id = _make_deterministic_id(
                "skill", (norm_name, _normalize_name(category)), used_ids
            )
            entry = SkillEntry(
                id=skill_id,
                name=clean_name,
                category=category,
                proficiency="unspecified",
            )
            normalized_skills.append(entry)
            id_index[skill_id] = SourceItem(id=skill_id, kind="skill", text=clean_name)

    normalized_profile = Profile(
        schema_version=2,
        default_schema=profile.default_schema,
        personal=profile.personal.model_copy(deep=True),
        summary_base=profile.summary_base,
        experience=normalized_experience,
        projects=normalized_projects,
        skills=profile.skills.model_copy(deep=True),
        skill_entries=normalized_skills,
        education=normalized_education,
        certifications=normalized_certs,
        languages=normalized_langs,
        references=normalized_refs,
    )
    return NormalizedProfile(profile=normalized_profile, id_index=id_index)


def _infer_evidence_ids(skill: SkillEntry, profile: Profile) -> list[str]:
    matched: list[str] = []
    seen: set[str] = set()

    def _add(item_id: str | None) -> None:
        if item_id and item_id not in seen:
            seen.add(item_id)
            matched.append(item_id)

    for exp in profile.experience:
        if _skill_matches_texts(skill, [exp.title, exp.title_en]):
            _add(exp.id)
        for ach in exp.achievements:
            if _skill_matches_texts(skill, [ach.text, *ach.tags]):
                _add(ach.id)
        for resp in exp.responsibilities:
            if _skill_matches_texts(skill, [resp.text, *resp.tags]):
                _add(resp.id)

    for proj in profile.projects:
        if _skill_matches_texts(
            skill,
            [
                proj.name,
                proj.name_en,
                proj.description,
                *proj.technologies,
                *proj.highlights,
            ],
        ):
            _add(proj.id)

    for cert in profile.certifications:
        if _skill_matches_texts(
            skill, [cert.name, cert.name_en, cert.issuer, cert.issuer_en]
        ):
            _add(cert.id)

    return matched


def upgrade_profile_to_v2(profile: Profile) -> Profile:
    """Normaliza un perfil a v2 e infiere evidence_ids y proficiency para skill_entries."""
    normalized = normalize_profile(profile).profile
    upgraded_skills: list[SkillEntry] = []

    for skill in normalized.skill_entries:
        inferred_ids = _infer_evidence_ids(skill, normalized)
        merged_ids: list[str] = []
        seen: set[str] = set()
        for eid in [*skill.evidence_ids, *inferred_ids]:
            if eid and eid not in seen:
                seen.add(eid)
                merged_ids.append(eid)

        proficiency = skill.proficiency
        if inferred_ids and proficiency == "unspecified":
            proficiency = "proven"

        upgraded_skills.append(
            skill.model_copy(
                update={
                    "evidence_ids": merged_ids,
                    "proficiency": proficiency,
                },
                deep=True,
            )
        )

    return normalized.model_copy(update={"skill_entries": upgraded_skills}, deep=True)
