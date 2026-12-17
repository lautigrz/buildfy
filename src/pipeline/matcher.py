"""Etapa 2 del pipeline: emparejamiento híbrido perfil-puesto y puntaje de ajuste."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import unicodedata
from collections.abc import Mapping
from typing import Literal

from pydantic import Field, field_validator, model_validator

from src.pipeline.base import StageError, StageResult, run_structured_stage
from src.pipeline.cache import StageCache
from src.pipeline.job_analyzer import JobAnalysis, JobRequirement
from src.pipeline.models import (
    StageMetrics,
    StageModelConfig,
    _StrictModel,
    resolve_stage_model,
)
from src.profile_normalizer import (
    NormalizedProfile,
    SourceItem,
    normalize_profile,
    upgrade_profile_to_v2,
)
from src.providers import (
    DEFAULT_MODELS,
    LLMProvider,
    ProviderError,
    create_provider,
    resolve_provider,
)
from src.schema import Profile

MATCHER_STAGE = "profile_matching"
MATCHER_SCHEMA_VERSION = "1.0"
MATCHER_TOOL_NAME = "submit_profile_match"

MatchStatus = Literal[
    "direct",
    "partial",
    "equivalent",
    "related_non_equivalent",
    "missing",
]
FitVerdict = Literal["alto", "medio", "bajo"]

STATUS_WEIGHTS: dict[MatchStatus, float] = {
    "direct": 1.0,
    "equivalent": 0.9,
    "partial": 0.5,
    "related_non_equivalent": 0.15,
    "missing": 0.0,
}

_NON_CLAIMABLE_STATUSES: frozenset[MatchStatus] = frozenset(
    {"related_non_equivalent", "missing"}
)

_MUST_HAVE_BUCKET_WEIGHT = 0.70
_NICE_TO_HAVE_BUCKET_WEIGHT = 0.20
_KEYWORD_BUCKET_WEIGHT = 0.10

_LEFT_BOUNDARY = r"(?:^|(?<=[\s(\[{,;/:\"'\u2014\u2013]))"
_RIGHT_BOUNDARY = (
    r"(?:$|(?=[\s)\]},;:/\"'!?\u2014\u2013\u2026])|(?=\.(?:\s|$|[,;:)\]}!?])))"
)

MATCHER_SYSTEM_PROMPT = """Sos un evaluador estricto de compatibilidad entre un perfil profesional y los requisitos de un puesto laboral.

Tu única tarea es clasificar los requisitos aún no resueltos del puesto comparándolos contra el índice normalizado del perfil.

Reglas estrictas:
- Nunca inventes capacidades, tecnologías, experiencia, títulos ni certificaciones que no aparezcan en el perfil.
- Citá ÚNICAMENTE IDs existentes del índice del perfil entregado en `matched_source_ids`. Si ningún ID respalda el requisito, devolvé `[]`.
- Distinguí cuidadosamente cada `status`:
  - `"direct"`: el perfil demuestra directamente el requisito con experiencia, proyecto, certificación, educación, idioma o skill comprobada (`proven`).
  - `"equivalent"`: el perfil cuenta con un equivalente funcional real en el mismo dominio que habilita cubrir el requisito (por ejemplo, herramienta o marco equivalente con evidencia real).
  - `"partial"`: cobertura incompleta, nivel básico o conocimiento sin evidencia práctica suficiente.
  - `"related_non_equivalent"`: el perfil posee algo del mismo ecosistema general pero NO equivalente al requisito (por ejemplo, AWS cuando piden GCP, MySQL cuando piden Snowflake, Docker cuando piden Kubernetes). No habilita reclamar el requisito faltante.
  - `"missing"`: no existe respaldo ni relación suficiente en el perfil.
- En el campo `rationale`, redactá una explicación breve y legible para humanos usando los nombres de tecnologías, proyectos o experiencias del perfil. NUNCA incluyas IDs internos (`skill_*`, `proj_*`, `ach_*`, `resp_*`, `exp_*`, `edu_*`, `cert_*`, `lang_*`, `ref_*`, `req_*`); los IDs deben ir únicamente en `matched_source_ids` y `requirement_id`.
- Devolvé `resolutions` usando exactamente el `requirement_id` de cada requisito pendiente.
- Si `unresolved_keywords` contiene términos sin match literal (muy común cuando el perfil y la oferta están en idiomas distintos, p. ej. español ↔ inglés), devolvé en `keyword_resolutions` solo las keywords que sí tienen respaldo real en el perfil:
  - `"equivalent"`: traducción directa o sinónimo equivalente real en cualquier rubro (por ejemplo, `"APIs REST"` ↔ `"REST APIs"`, `"pagos"` / `"pasarela de pagos"` ↔ `"payments"`, `"atención al cliente"` ↔ `"customer support"`), siempre citando al menos un `evidence_id` real del perfil.
  - `"semantic"`: relación contextual real demostrada en el perfil con `evidence_ids` válidos.
  - `"missing"`: sin evidencia suficiente en el perfil (o directamente omitila de `keyword_resolutions`).
  - Nunca inventes `evidence_ids` ni reclames tecnologías distintas (ej. Docker ≠ Kubernetes, MySQL ≠ Snowflake)."""


def _fold_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", _fold_accents(value).strip().casefold())


def _dedupe_strs(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in values:
        cleaned = raw.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def _dedupe_casefold(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for raw in values:
        cleaned = raw.strip()
        norm = _normalize_text(cleaned)
        if cleaned and norm and norm not in seen:
            seen.add(norm)
            result.append(cleaned)
    return result


_INTERNAL_ID_RE = re.compile(
    r"\b(?:skill|proj|ach|resp|exp|edu|cert|lang|ref|req)_[A-Za-z0-9_-]+\b"
)


def _truncate_label(text: str, max_len: int = 55) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def _resolve_source_labels(
    source_ids: list[str],
    normalized: NormalizedProfile,
) -> list[str]:
    labels: list[str] = []
    for sid in source_ids:
        item = normalized.id_index.get(sid)
        if item is None:
            continue
        label = _truncate_label(item.text)
        if label:
            labels.append(label)
    return _dedupe_casefold(labels)


def _format_evidence_summary(
    source_ids: list[str],
    normalized: NormalizedProfile,
    *,
    max_examples: int = 3,
) -> str:
    labels = _resolve_source_labels(source_ids, normalized)
    if not labels:
        return "evidencia del perfil"
    if len(labels) == 1:
        return labels[0]
    examples = ", ".join(labels[:max_examples])
    return f"{len(source_ids)} evidencias del perfil (ej. {examples})"


def _sanitize_rationale(
    rationale: str,
    normalized: NormalizedProfile,
    *,
    req_by_id: Mapping[str, JobRequirement] | None = None,
) -> str:
    cleaned = rationale.strip()
    if not cleaned:
        return cleaned

    def _replace_id(match: re.Match[str]) -> str:
        token = match.group(0)
        item = normalized.id_index.get(token)
        if item is not None:
            return _truncate_label(item.text)
        if req_by_id is not None and token in req_by_id:
            return _truncate_label(req_by_id[token].text)
        if token.startswith("req_"):
            return "el requisito"
        return "el perfil"

    sanitized = _INTERNAL_ID_RE.sub(_replace_id, cleaned)
    sanitized = re.sub(r"\s{2,}", " ", sanitized).strip()
    sanitized = re.sub(r"\s+([,.;:])", r"\1", sanitized)
    return sanitized


def _compile_term_pattern(term: str) -> re.Pattern[str] | None:
    parts = _fold_accents(term).strip().split()
    if not parts:
        return None
    escaped = r"\s+".join(re.escape(part) for part in parts)
    return re.compile(f"{_LEFT_BOUNDARY}{escaped}{_RIGHT_BOUNDARY}", re.IGNORECASE)


def _term_in_text(pattern: re.Pattern[str] | None, text: str | None) -> bool:
    if pattern is None or not text:
        return False
    return bool(pattern.search(_fold_accents(text)))


def _term_matches_candidate(
    term: str,
    pattern: re.Pattern[str] | None,
    candidate: str | None,
    *,
    allow_concept_separators: bool = False,
) -> bool:
    if not candidate:
        return False
    norm_term = _normalize_text(term)
    norm_candidate = _normalize_text(candidate)
    if not norm_term or not norm_candidate:
        return False
    if norm_term == norm_candidate:
        return True
    if _term_in_text(pattern, candidate):
        return True
    if allow_concept_separators:
        spaced_term = re.sub(r"[-_]+", " ", norm_term)
        spaced_cand = re.sub(r"[-_]+", " ", norm_candidate)
        if spaced_term == spaced_cand:
            return True
        spaced_pattern = _compile_term_pattern(spaced_term)
        if _term_in_text(spaced_pattern, spaced_cand):
            return True
    return False


class RequirementMatch(_StrictModel):
    """Resultado de emparejamiento de un requisito individual del puesto."""

    requirement_id: str
    requirement_text: str
    priority: Literal["must_have", "nice_to_have"]
    status: MatchStatus
    matched_source_ids: list[str] = Field(default_factory=list)
    matched_terms: list[str] = Field(default_factory=list)
    rationale: str = ""
    resolved_by: Literal["deterministic", "llm"] = "deterministic"
    allows_skill_claim: bool = True

    @field_validator("requirement_id", "requirement_text")
    @classmethod
    def _require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío.")
        return cleaned

    @field_validator("matched_source_ids", "matched_terms")
    @classmethod
    def _clean_string_lists(cls, value: list[str]) -> list[str]:
        return _dedupe_strs(value)

    @field_validator("rationale")
    @classmethod
    def _clean_rationale(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def _enforce_claim_policy(self) -> RequirementMatch:
        if self.status in _NON_CLAIMABLE_STATUSES:
            if "allows_skill_claim" in self.model_fields_set and self.allows_skill_claim:
                raise ValueError(
                    "allows_skill_claim no puede ser True cuando "
                    f"status='{self.status}'."
                )
            self.allows_skill_claim = False
        return self


class SelectionPlan(_StrictModel):
    """IDs del perfil priorizados por relevancia para redactar el CV."""

    experience_ids: list[str] = Field(default_factory=list)
    responsibility_ids: list[str] = Field(default_factory=list)
    achievement_ids: list[str] = Field(default_factory=list)
    project_ids: list[str] = Field(default_factory=list)
    certification_ids: list[str] = Field(default_factory=list)
    skill_ids: list[str] = Field(default_factory=list)


class ScoreBreakdown(_StrictModel):
    """Desglose numérico del puntaje de ajuste perfil-puesto."""

    must_have_ratio: float
    nice_to_have_ratio: float
    keyword_coverage_ratio: float
    direct_count: int = 0
    equivalent_count: int = 0
    partial_count: int = 0
    related_non_equivalent_count: int = 0
    missing_count: int = 0


KeywordCategory = Literal["exact", "equivalent", "semantic", "missing"]


class KeywordMatchDetail(_StrictModel):
    """Detalle de clasificación de una keyword del puesto con sus evidencias."""

    keyword: str
    category: KeywordCategory
    evidence_ids: list[str] = Field(default_factory=list)
    matched_terms: list[str] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("keyword")
    @classmethod
    def _require_keyword(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("keyword no puede estar vacío.")
        return cleaned

    @field_validator("evidence_ids", "matched_terms")
    @classmethod
    def _clean_detail_lists(cls, value: list[str]) -> list[str]:
        return _dedupe_strs(value)

    @field_validator("rationale")
    @classmethod
    def _clean_detail_rationale(cls, value: str) -> str:
        return value.strip()


class KeywordAnalysis(_StrictModel):
    """Clasificación estricta de keywords del puesto en 4 categorías."""

    exact: list[str] = Field(default_factory=list)
    equivalent: list[str] = Field(default_factory=list)
    semantic: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    details: list[KeywordMatchDetail] = Field(default_factory=list)

    @field_validator("exact", "equivalent", "semantic", "missing")
    @classmethod
    def _clean_category_lists(cls, value: list[str]) -> list[str]:
        return _dedupe_casefold(value)

    @model_validator(mode="after")
    def _validate_disjoint_categories(self) -> KeywordAnalysis:
        seen: dict[str, KeywordCategory] = {}
        categories: tuple[tuple[KeywordCategory, list[str]], ...] = (
            ("exact", self.exact),
            ("equivalent", self.equivalent),
            ("semantic", self.semantic),
            ("missing", self.missing),
        )
        for category, items in categories:
            for item in items:
                norm = _normalize_text(item)
                if not norm:
                    continue
                if norm in seen:
                    raise ValueError(
                        f"La keyword '{item}' no puede estar en más de una "
                        f"categoría ('{seen[norm]}' y '{category}')."
                    )
                seen[norm] = category
        return self

    def category_for(self, keyword: str) -> KeywordCategory | None:
        """Devuelve la categoría asignada a una keyword, si existe."""
        norm = _normalize_text(keyword)
        if not norm:
            return None
        for category, items in (
            ("exact", self.exact),
            ("equivalent", self.equivalent),
            ("semantic", self.semantic),
            ("missing", self.missing),
        ):
            if any(_normalize_text(item) == norm for item in items):
                return category
        return None

    def evidence_for(self, keyword: str) -> list[str]:
        """Devuelve los evidence_ids asociados a una keyword clasificada."""
        norm = _normalize_text(keyword)
        if not norm:
            return []
        for detail in self.details:
            if _normalize_text(detail.keyword) == norm:
                return list(detail.evidence_ids)
        return []


class MatchReport(_StrictModel):
    """Reporte completo de ajuste entre el perfil y el análisis del puesto."""

    profile_fit_score: int = Field(ge=0, le=100)
    fit_verdict: FitVerdict
    requirement_matches: list[RequirementMatch] = Field(default_factory=list)
    breakdown: ScoreBreakdown
    selection_plan: SelectionPlan
    missing_must_haves: list[str] = Field(default_factory=list)
    context_only_terms: list[str] = Field(default_factory=list)
    keyword_analysis: KeywordAnalysis = Field(default_factory=KeywordAnalysis)


class _LLMRequirementResolution(_StrictModel):
    requirement_id: str
    status: MatchStatus
    matched_source_ids: list[str] = Field(default_factory=list)
    matched_terms: list[str] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("requirement_id")
    @classmethod
    def _require_req_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("requirement_id no puede estar vacío.")
        return cleaned


class _LLMKeywordResolution(_StrictModel):
    keyword: str
    category: Literal["equivalent", "semantic", "missing"]
    evidence_ids: list[str] = Field(default_factory=list)
    matched_terms: list[str] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("keyword")
    @classmethod
    def _require_keyword(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("keyword no puede estar vacío.")
        return cleaned


class _SemanticMatchBatch(_StrictModel):
    resolutions: list[_LLMRequirementResolution] = Field(default_factory=list)
    keyword_resolutions: list[_LLMKeywordResolution] = Field(default_factory=list)


def _ensure_normalized(profile: Profile | NormalizedProfile) -> NormalizedProfile:
    if isinstance(profile, NormalizedProfile):
        return profile
    if profile.schema_version == 1:
        return normalize_profile(upgrade_profile_to_v2(profile))
    return normalize_profile(profile)


def _collect_direct_evidence_ids(
    term: str,
    pattern: re.Pattern[str] | None,
    normalized: NormalizedProfile,
) -> list[str]:
    matched_ids: list[str] = []
    profile = normalized.profile

    for exp in profile.experience:
        if exp.id and (
            _term_matches_candidate(term, pattern, exp.title)
            or _term_matches_candidate(term, pattern, exp.title_en)
        ):
            matched_ids.append(exp.id)
        for resp in exp.responsibilities:
            if resp.id and (
                _term_matches_candidate(term, pattern, resp.text)
                or any(_term_matches_candidate(term, pattern, tag) for tag in resp.tags)
            ):
                matched_ids.append(resp.id)
        for ach in exp.achievements:
            if ach.id and (
                _term_matches_candidate(term, pattern, ach.text)
                or any(_term_matches_candidate(term, pattern, tag) for tag in ach.tags)
            ):
                matched_ids.append(ach.id)

    for proj in profile.projects:
        if proj.id and (
            _term_matches_candidate(term, pattern, proj.name)
            or _term_matches_candidate(term, pattern, proj.name_en)
            or _term_matches_candidate(term, pattern, proj.description)
            or any(
                _term_matches_candidate(term, pattern, tech)
                for tech in proj.technologies
            )
            or any(
                _term_matches_candidate(term, pattern, hl) for hl in proj.highlights
            )
        ):
            matched_ids.append(proj.id)

    for edu in profile.education:
        if edu.id and (
            _term_matches_candidate(term, pattern, edu.degree)
            or _term_matches_candidate(term, pattern, edu.degree_en)
            or _term_matches_candidate(term, pattern, edu.institution)
            or _term_matches_candidate(term, pattern, edu.institution_en)
            or _term_matches_candidate(term, pattern, edu.details)
        ):
            matched_ids.append(edu.id)

    for cert in profile.certifications:
        if cert.id and (
            _term_matches_candidate(term, pattern, cert.name)
            or _term_matches_candidate(term, pattern, cert.name_en)
            or _term_matches_candidate(term, pattern, cert.issuer)
            or _term_matches_candidate(term, pattern, cert.issuer_en)
        ):
            matched_ids.append(cert.id)

    for lang in profile.languages:
        if lang.id and (
            _term_matches_candidate(term, pattern, lang.name)
            or _term_matches_candidate(term, pattern, lang.name_en)
            or _term_matches_candidate(term, pattern, f"{lang.name} {lang.level}")
            or (
                lang.name_en
                and lang.level_en
                and _term_matches_candidate(
                    term, pattern, f"{lang.name_en} {lang.level_en}"
                )
            )
        ):
            matched_ids.append(lang.id)

    return _dedupe_strs(
        [sid for sid in matched_ids if sid in normalized.id_index]
    )


def _match_single_term(
    term: str,
    normalized: NormalizedProfile,
) -> tuple[MatchStatus | None, list[str]]:
    pattern = _compile_term_pattern(term)
    direct_evidence = _collect_direct_evidence_ids(term, pattern, normalized)

    exact_skill_matches = []
    equiv_skill_matches = []

    for skill in normalized.profile.skill_entries:
        if _term_matches_candidate(term, pattern, skill.name):
            exact_skill_matches.append(skill)
            continue
        if any(
            _term_matches_candidate(term, pattern, syn) for syn in skill.synonyms
        ) or _term_matches_candidate(
            term, pattern, skill.concept, allow_concept_separators=True
        ):
            equiv_skill_matches.append(skill)

    source_ids: list[str] = []
    for skill in (*exact_skill_matches, *equiv_skill_matches):
        if skill.id and skill.id in normalized.id_index:
            source_ids.append(skill.id)
        for eid in skill.evidence_ids:
            if eid in normalized.id_index:
                source_ids.append(eid)
    source_ids.extend(direct_evidence)
    deduped_ids = _dedupe_strs(source_ids)

    if direct_evidence:
        return "direct", deduped_ids

    if exact_skill_matches:
        has_proven_or_evidence = any(
            skill.proficiency == "proven"
            or any(eid in normalized.id_index for eid in skill.evidence_ids)
            for skill in exact_skill_matches
        )
        if has_proven_or_evidence:
            return "direct", deduped_ids
        return "partial", deduped_ids

    if equiv_skill_matches:
        has_proven_or_evidence = any(
            skill.proficiency == "proven"
            or any(eid in normalized.id_index for eid in skill.evidence_ids)
            for skill in equiv_skill_matches
        )
        if has_proven_or_evidence:
            return "equivalent", deduped_ids
        return "partial", deduped_ids

    return None, []


def _extract_requirement_terms(
    req: JobRequirement,
    job: JobAnalysis,
    normalized: NormalizedProfile,
) -> list[str]:
    if req.canonical_terms:
        return _dedupe_casefold(req.canonical_terms)

    fallback_pool = _dedupe_casefold(
        [
            *job.tools_and_technologies,
            *job.technical_knowledge,
            *job.ats_keywords,
            *job.soft_skills,
        ]
    )
    extracted: list[str] = []
    for candidate in fallback_pool:
        if _term_in_text(_compile_term_pattern(candidate), req.text):
            extracted.append(candidate)
    if extracted:
        return _dedupe_casefold(extracted)

    # Respaldo puntual para educación/idiomas cuando canonical_terms viene vacío.
    for edu in normalized.profile.education:
        for candidate in (edu.degree, edu.degree_en):
            if candidate and len(candidate.strip()) >= 3:
                if _term_in_text(_compile_term_pattern(candidate), req.text):
                    extracted.append(candidate.strip())
    for lang in normalized.profile.languages:
        for candidate in (lang.name, lang.name_en):
            if candidate and len(candidate.strip()) >= 2:
                if _term_in_text(_compile_term_pattern(candidate), req.text):
                    extracted.append(candidate.strip())

    return _dedupe_casefold(extracted)


def deterministic_prematch(
    job: JobAnalysis,
    normalized: NormalizedProfile,
) -> tuple[list[RequirementMatch], list[JobRequirement]]:
    """Empareja determinísticamente requisitos de `JobAnalysis` contra `NormalizedProfile`."""
    matched: list[RequirementMatch] = []
    unresolved: list[JobRequirement] = []

    for req in job.requirements:
        target_terms = _extract_requirement_terms(req, job, normalized)
        if not target_terms:
            unresolved.append(req)
            continue

        term_statuses: list[MatchStatus] = []
        matched_terms: list[str] = []
        matched_ids: list[str] = []

        for term in target_terms:
            status, ids = _match_single_term(term, normalized)
            if status is not None:
                term_statuses.append(status)
                matched_terms.append(term)
                matched_ids.extend(ids)

        if not term_statuses:
            unresolved.append(req)
            continue

        partial_coverage = len(matched_terms) < len(target_terms)
        if partial_coverage or "partial" in term_statuses:
            overall_status: MatchStatus = "partial"
        elif "equivalent" in term_statuses:
            overall_status = "equivalent"
        else:
            overall_status = "direct"

        deduped_terms = _dedupe_casefold(matched_terms)
        deduped_ids = _dedupe_strs(matched_ids)

        if overall_status == "direct":
            evidence_summary = _format_evidence_summary(deduped_ids, normalized)
            rationale = (
                f"Coincidencia directa con {', '.join(deduped_terms)} "
                f"respaldada por {evidence_summary}."
            )
        elif overall_status == "equivalent":
            evidence_summary = _format_evidence_summary(deduped_ids, normalized)
            rationale = (
                f"Coincidencia equivalente (sinónimo o concepto) para "
                f"{', '.join(deduped_terms)} respaldada por {evidence_summary}."
            )
        elif partial_coverage:
            rationale = (
                f"Cobertura parcial ({len(deduped_terms)} de {len(target_terms)} "
                f"términos cubiertos: {', '.join(deduped_terms)})."
            )
        else:
            rationale = (
                f"Coincidencia parcial para {', '.join(deduped_terms)}: "
                "skill básica o sin evidencia práctica asociada."
            )

        matched.append(
            RequirementMatch(
                requirement_id=req.id,
                requirement_text=req.text,
                priority=req.priority,
                status=overall_status,
                matched_source_ids=deduped_ids,
                matched_terms=deduped_terms,
                rationale=rationale,
                resolved_by="deterministic",
                allows_skill_claim=True,
            )
        )

    return matched, unresolved


def _format_profile_index_for_prompt(normalized: NormalizedProfile) -> dict[str, object]:
    profile = normalized.profile
    index_items = [
        {
            "id": item.id,
            "kind": item.kind,
            "text": item.text,
            "parent_id": item.parent_id,
        }
        for item in normalized.id_index.values()
    ]
    skills = [
        {
            "id": skill.id,
            "name": skill.name,
            "category": skill.category,
            "concept": skill.concept,
            "synonyms": skill.synonyms,
            "proficiency": skill.proficiency,
            "evidence_ids": skill.evidence_ids,
        }
        for skill in profile.skill_entries
    ]
    return {
        "summary_base": profile.summary_base,
        "index": index_items,
        "skills": skills,
    }


_ES_MARKERS = frozenset(
    {
        "de",
        "en",
        "con",
        "para",
        "por",
        "del",
        "las",
        "los",
        "una",
        "experiencia",
        "desarrollo",
        "sistemas",
        "proyectos",
        "clientes",
        "gestion",
    }
)
_EN_MARKERS = frozenset(
    {
        "the",
        "and",
        "with",
        "for",
        "from",
        "experience",
        "building",
        "systems",
        "projects",
        "services",
        "backend",
        "frontend",
        "customers",
        "management",
    }
)


def _detect_profile_lang(profile: Profile) -> Literal["es", "en"]:
    """Heurística liviana para detectar si el perfil está redactado en español o inglés."""
    chunks = [profile.summary_base]
    for exp in profile.experience[:3]:
        chunks.append(exp.title)
        chunks.extend(item.text for item in exp.achievements[:2])
        chunks.extend(item.text for item in exp.responsibilities[:2])
    for proj in profile.projects[:3]:
        chunks.append(proj.description)
        chunks.extend(proj.highlights[:2])
    tokens = re.findall(r"[a-z]+", _normalize_text(" ".join(chunks)))
    es_hits = sum(1 for tok in tokens if tok in _ES_MARKERS)
    en_hits = sum(1 for tok in tokens if tok in _EN_MARKERS)
    return "en" if en_hits > es_hits else "es"


def _build_matcher_user_prompt(
    job: JobAnalysis,
    unresolved: list[JobRequirement],
    normalized: NormalizedProfile,
    unresolved_keywords: list[str] | None = None,
) -> str:
    payload: dict[str, object] = {
        "job": {
            "role_title": job.role_title,
            "work_area": job.work_area,
            "seniority": job.seniority,
            "detected_lang": job.detected_lang,
            "experience_required": job.experience_required,
            "education_required": job.education_required,
        },
        "unresolved_requirements": [req.model_dump(mode="json") for req in unresolved],
        "profile_index": _format_profile_index_for_prompt(normalized),
    }
    if unresolved_keywords:
        payload["unresolved_keywords"] = list(unresolved_keywords)
    return (
        "Evaluá los requisitos pendientes en `unresolved_requirements` "
        "(y, si existe, las keywords sin match literal en `unresolved_keywords`, "
        "incluyendo traducciones directas ES↔EN) contra el `profile_index` entregado "
        f"y devolvé el resultado estructurado usando la herramienta `{MATCHER_TOOL_NAME}`.\n\n"
        "<matcher_input>\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n"
        "</matcher_input>"
    )


def _sanitize_llm_keyword_resolutions(
    unresolved_keywords: list[str],
    batch: _SemanticMatchBatch,
    normalized: NormalizedProfile,
) -> dict[str, KeywordMatchDetail]:
    allowed_by_key = {_normalize_text(kw): kw for kw in unresolved_keywords}
    resolved: dict[str, KeywordMatchDetail] = {}
    for res in batch.keyword_resolutions:
        key = _normalize_text(res.keyword)
        canonical_kw = allowed_by_key.get(key)
        if canonical_kw is None or key in resolved:
            continue
        if res.category == "missing":
            continue
        valid_ids = _dedupe_strs(
            [sid for sid in res.evidence_ids if sid in normalized.id_index]
        )
        if not valid_ids:
            continue
        fallback = (
            "Equivalencia o traducción respaldada por evidencia del perfil."
            if res.category == "equivalent"
            else "Relación semántica respaldada por evidencia del perfil."
        )
        rationale = _sanitize_rationale(res.rationale, normalized) or fallback
        resolved[key] = KeywordMatchDetail(
            keyword=canonical_kw,
            category=res.category,
            evidence_ids=valid_ids,
            matched_terms=_dedupe_casefold(res.matched_terms) or [canonical_kw],
            rationale=rationale,
        )
    return resolved


def _sanitize_llm_resolutions(
    unresolved: list[JobRequirement],
    batch: _SemanticMatchBatch,
    normalized: NormalizedProfile,
) -> list[RequirementMatch]:
    by_id: dict[str, _LLMRequirementResolution] = {}
    for res in batch.resolutions:
        if res.requirement_id not in by_id:
            by_id[res.requirement_id] = res

    resolved_matches: list[RequirementMatch] = []
    for req in unresolved:
        res = by_id.get(req.id)
        if res is None:
            resolved_matches.append(
                RequirementMatch(
                    requirement_id=req.id,
                    requirement_text=req.text,
                    priority=req.priority,
                    status="missing",
                    matched_source_ids=[],
                    matched_terms=[],
                    rationale="No resuelto explícitamente en la evaluación semántica.",
                    resolved_by="llm",
                    allows_skill_claim=False,
                )
            )
            continue

        valid_ids = _dedupe_strs(
            [sid for sid in res.matched_source_ids if sid in normalized.id_index]
        )
        if res.status == "missing":
            valid_ids = []

        req_by_id = {req.id: req for req in unresolved}
        allows_claim = res.status not in _NON_CLAIMABLE_STATUSES
        resolved_matches.append(
            RequirementMatch(
                requirement_id=req.id,
                requirement_text=req.text,
                priority=req.priority,
                status=res.status,
                matched_source_ids=valid_ids,
                matched_terms=_dedupe_casefold(res.matched_terms),
                rationale=_sanitize_rationale(
                    res.rationale, normalized, req_by_id=req_by_id
                ),
                resolved_by="llm",
                allows_skill_claim=allows_claim,
            )
        )

    return resolved_matches


def _keyword_covered(
    keyword: str,
    normalized: NormalizedProfile,
    claimable_terms_norm: set[str],
) -> bool:
    norm_kw = _normalize_text(keyword)
    if norm_kw in claimable_terms_norm:
        return True
    status, _ = _match_single_term(keyword, normalized)
    return status is not None


def _compute_context_only_terms(
    matches: list[RequirementMatch],
    req_by_id: Mapping[str, JobRequirement],
    normalized: NormalizedProfile,
) -> list[str]:
    terms: list[str] = []
    for match in matches:
        if match.status != "related_non_equivalent":
            continue
        if match.matched_terms:
            terms.extend(match.matched_terms)
            continue
        skill_texts = [
            item.text
            for sid in match.matched_source_ids
            if (item := normalized.get(sid)) is not None and item.kind == "skill"
        ]
        if skill_texts:
            terms.extend(skill_texts)
            continue
        req = req_by_id.get(match.requirement_id)
        if req is not None and req.canonical_terms:
            terms.extend(req.canonical_terms)
            continue
        terms.append(match.requirement_text)
    return _dedupe_casefold(terms)


def compute_profile_fit_score(
    job: JobAnalysis,
    requirement_matches: list[RequirementMatch],
    normalized: NormalizedProfile,
) -> tuple[int, FitVerdict, ScoreBreakdown, list[str], list[str]]:
    """Calcula de forma determinística `profile_fit_score`, veredicto, desglose y brechas."""
    must_haves = [m for m in requirement_matches if m.priority == "must_have"]
    nice_to_haves = [m for m in requirement_matches if m.priority == "nice_to_have"]

    must_have_ratio = (
        sum(STATUS_WEIGHTS[m.status] for m in must_haves) / len(must_haves)
        if must_haves
        else 0.0
    )
    nice_to_have_ratio = (
        sum(STATUS_WEIGHTS[m.status] for m in nice_to_haves) / len(nice_to_haves)
        if nice_to_haves
        else 0.0
    )

    claimable_terms_norm = {
        _normalize_text(term)
        for match in requirement_matches
        if match.allows_skill_claim
        for term in match.matched_terms
        if term.strip()
    }
    unique_keywords = _dedupe_casefold(job.ats_keywords)
    if unique_keywords:
        covered_count = sum(
            1
            for kw in unique_keywords
            if _keyword_covered(kw, normalized, claimable_terms_norm)
        )
        keyword_coverage_ratio = covered_count / len(unique_keywords)
    else:
        keyword_coverage_ratio = 0.0

    active_buckets: list[tuple[float, float]] = []
    if must_haves:
        active_buckets.append((_MUST_HAVE_BUCKET_WEIGHT, must_have_ratio))
    if nice_to_haves:
        active_buckets.append((_NICE_TO_HAVE_BUCKET_WEIGHT, nice_to_have_ratio))
    if unique_keywords:
        active_buckets.append((_KEYWORD_BUCKET_WEIGHT, keyword_coverage_ratio))

    if active_buckets:
        total_weight = sum(weight for weight, _ in active_buckets)
        weighted_score = (
            sum(weight * ratio for weight, ratio in active_buckets) / total_weight
        )
    else:
        weighted_score = 0.0

    score = max(0, min(100, round(weighted_score * 100)))
    verdict: FitVerdict
    if score >= 72:
        verdict = "alto"
    elif score >= 45:
        verdict = "medio"
    else:
        verdict = "bajo"

    counts: dict[MatchStatus, int] = {
        "direct": 0,
        "equivalent": 0,
        "partial": 0,
        "related_non_equivalent": 0,
        "missing": 0,
    }
    for match in requirement_matches:
        counts[match.status] += 1

    breakdown = ScoreBreakdown(
        must_have_ratio=round(must_have_ratio, 4),
        nice_to_have_ratio=round(nice_to_have_ratio, 4),
        keyword_coverage_ratio=round(keyword_coverage_ratio, 4),
        direct_count=counts["direct"],
        equivalent_count=counts["equivalent"],
        partial_count=counts["partial"],
        related_non_equivalent_count=counts["related_non_equivalent"],
        missing_count=counts["missing"],
    )

    missing_must_haves = _dedupe_strs(
        [
            match.requirement_text
            for match in must_haves
            if match.status in _NON_CLAIMABLE_STATUSES
        ]
    )
    req_by_id = {req.id: req for req in job.requirements}
    context_only_terms = _compute_context_only_terms(
        requirement_matches, req_by_id, normalized
    )

    return score, verdict, breakdown, missing_must_haves, context_only_terms


def build_selection_plan(
    job: JobAnalysis,
    requirement_matches: list[RequirementMatch],
    normalized: NormalizedProfile,
) -> SelectionPlan:
    """Construye un `SelectionPlan` ordenando los IDs del perfil por relevancia."""
    scores: dict[str, float] = {}

    def _add_score(item_id: str | None, delta: float) -> None:
        if item_id and item_id in normalized.id_index and delta > 0.0:
            scores[item_id] = scores.get(item_id, 0.0) + delta

    for match in requirement_matches:
        priority_weight = 4.0 if match.priority == "must_have" else 1.0
        base_score = priority_weight * STATUS_WEIGHTS[match.status]
        if base_score <= 0.0:
            continue

        for sid in match.matched_source_ids:
            item = normalized.get(sid)
            if item is None:
                continue
            _add_score(sid, base_score)
            if item.parent_id:
                _add_score(item.parent_id, base_score)
            if item.kind == "skill" and match.allows_skill_claim:
                for ev in normalized.evidence_for_skill(sid):
                    if ev.id not in match.matched_source_ids:
                        _add_score(ev.id, base_score * 0.5)
                        if ev.parent_id:
                            _add_score(ev.parent_id, base_score * 0.5)

    for kw in _dedupe_casefold(job.ats_keywords):
        status, kw_ids = _match_single_term(kw, normalized)
        if status is None:
            continue
        kw_score = 0.25 * STATUS_WEIGHTS[status]
        for sid in kw_ids:
            item = normalized.get(sid)
            if item is None:
                continue
            _add_score(sid, kw_score)
            if item.parent_id:
                _add_score(item.parent_id, kw_score)

    def _ordered_ids(kind: str) -> list[str]:
        items: list[SourceItem] = normalized.items_by_kind(kind)
        ranked = sorted(
            enumerate(items),
            key=lambda pair: (-scores.get(pair[1].id, 0.0), pair[0]),
        )
        return [item.id for _, item in ranked]

    return SelectionPlan(
        experience_ids=_ordered_ids("experience"),
        responsibility_ids=_ordered_ids("responsibility"),
        achievement_ids=_ordered_ids("achievement"),
        project_ids=_ordered_ids("project"),
        certification_ids=_ordered_ids("certification"),
        skill_ids=_ordered_ids("skill"),
    )


def _extract_job_keywords(job: JobAnalysis) -> list[str]:
    if job.ats_keywords:
        return _dedupe_casefold(job.ats_keywords)
    canonical = _dedupe_casefold(
        [term for req in job.requirements for term in req.canonical_terms]
    )
    if canonical:
        return canonical
    return _dedupe_casefold(
        [*job.tools_and_technologies, *job.technical_knowledge, *job.soft_skills]
    )


def _keyword_matches_requirement(
    keyword: str,
    pattern: re.Pattern[str] | None,
    match: RequirementMatch,
    req: JobRequirement | None,
    *,
    allow_req_text: bool = True,
) -> bool:
    if any(
        _term_matches_candidate(keyword, pattern, term, allow_concept_separators=True)
        for term in match.matched_terms
    ):
        return True
    if req is not None:
        if any(
            _term_matches_candidate(
                keyword, pattern, term, allow_concept_separators=True
            )
            for term in req.canonical_terms
        ):
            return True
        if allow_req_text and not req.canonical_terms and _term_in_text(pattern, req.text):
            return True
    if allow_req_text and req is None and _term_in_text(pattern, match.requirement_text):
        return True
    return False


def _classify_single_keyword(
    keyword: str,
    normalized: NormalizedProfile,
    requirement_matches: list[RequirementMatch],
    req_by_id: Mapping[str, JobRequirement],
) -> KeywordMatchDetail:
    pattern = _compile_term_pattern(keyword)
    direct_evidence = _collect_direct_evidence_ids(keyword, pattern, normalized)
    in_summary_base = _term_in_text(pattern, normalized.profile.summary_base)
    exact_skills = [
        skill
        for skill in normalized.profile.skill_entries
        if _term_matches_candidate(keyword, pattern, skill.name)
    ]

    if direct_evidence or in_summary_base or exact_skills:
        ev_ids: list[str] = list(direct_evidence)
        for skill in exact_skills:
            if skill.id and skill.id in normalized.id_index:
                ev_ids.append(skill.id)
            for eid in skill.evidence_ids:
                if eid in normalized.id_index:
                    ev_ids.append(eid)
        return KeywordMatchDetail(
            keyword=keyword,
            category="exact",
            evidence_ids=_dedupe_strs(ev_ids),
            matched_terms=[keyword],
            rationale="Coincidencia directa en el perfil de origen.",
        )

    equiv_skills = [
        skill
        for skill in normalized.profile.skill_entries
        if any(_term_matches_candidate(keyword, pattern, syn) for syn in skill.synonyms)
        or _term_matches_candidate(
            keyword, pattern, skill.concept, allow_concept_separators=True
        )
    ]
    backed_equiv_skills = [
        skill
        for skill in equiv_skills
        if any(eid in normalized.id_index for eid in skill.evidence_ids)
    ]
    if backed_equiv_skills:
        ev_ids = []
        matched_terms: list[str] = []
        for skill in backed_equiv_skills:
            if skill.id and skill.id in normalized.id_index:
                ev_ids.append(skill.id)
            for eid in skill.evidence_ids:
                if eid in normalized.id_index:
                    ev_ids.append(eid)
            matched_terms.append(skill.name)
        return KeywordMatchDetail(
            keyword=keyword,
            category="equivalent",
            evidence_ids=_dedupe_strs(ev_ids),
            matched_terms=_dedupe_casefold(matched_terms),
            rationale=(
                "Equivalente mediante sinónimo o concepto respaldado por "
                f"{_format_evidence_summary(_dedupe_strs(ev_ids), normalized)}."
            ),
        )

    for match in requirement_matches:
        if match.status not in ("direct", "equivalent") or not match.allows_skill_claim:
            continue
        valid_ids = [sid for sid in match.matched_source_ids if sid in normalized.id_index]
        if not valid_ids:
            continue
        req = req_by_id.get(match.requirement_id)
        if _keyword_matches_requirement(keyword, pattern, match, req):
            deduped_valid_ids = _dedupe_strs(valid_ids)
            evidence_summary = _format_evidence_summary(deduped_valid_ids, normalized)
            if req is not None and req.text.strip():
                req_label = _truncate_label(req.text, 60)
                equiv_rationale = (
                    f"Equivalencia funcional con el requisito «{req_label}» "
                    f"respaldada por {evidence_summary}."
                )
            else:
                equiv_rationale = (
                    f"Equivalencia funcional respaldada por {evidence_summary}."
                )
            return KeywordMatchDetail(
                keyword=keyword,
                category="equivalent",
                evidence_ids=deduped_valid_ids,
                matched_terms=_dedupe_casefold(match.matched_terms),
                rationale=equiv_rationale,
            )

    for match in requirement_matches:
        req = req_by_id.get(match.requirement_id)
        valid_ids = [sid for sid in match.matched_source_ids if sid in normalized.id_index]
        if match.status == "related_non_equivalent":
            if _keyword_matches_requirement(keyword, pattern, match, req):
                return KeywordMatchDetail(
                    keyword=keyword,
                    category="semantic",
                    evidence_ids=_dedupe_strs(valid_ids),
                    matched_terms=_dedupe_casefold(match.matched_terms),
                    rationale="Relación contextual sin equivalencia directa; usar solo como contexto.",
                )
        elif match.status == "partial" and valid_ids:
            is_single_or_matched_term = (
                req is None
                or len(req.canonical_terms) <= 1
                or any(
                    _term_matches_candidate(
                        keyword, pattern, term, allow_concept_separators=True
                    )
                    for term in match.matched_terms
                )
            )
            if is_single_or_matched_term and _keyword_matches_requirement(
                keyword, pattern, match, req
            ):
                return KeywordMatchDetail(
                    keyword=keyword,
                    category="semantic",
                    evidence_ids=_dedupe_strs(valid_ids),
                    matched_terms=_dedupe_casefold(match.matched_terms),
                    rationale="Cobertura parcial o contextual sin equivalencia directa.",
                )

    if equiv_skills:
        skill_ids = [
            skill.id
            for skill in equiv_skills
            if skill.id and skill.id in normalized.id_index
        ]
        return KeywordMatchDetail(
            keyword=keyword,
            category="semantic",
            evidence_ids=_dedupe_strs(skill_ids),
            matched_terms=_dedupe_casefold([skill.name for skill in equiv_skills]),
            rationale="Sinónimo o concepto sin evidence_ids prácticos; solo contexto.",
        )

    return KeywordMatchDetail(
        keyword=keyword,
        category="missing",
        evidence_ids=[],
        matched_terms=[],
        rationale="Sin evidencia en el perfil; bloqueada en el CV generado.",
    )


def classify_keywords(
    job: JobAnalysis,
    requirement_matches: list[RequirementMatch],
    profile: Profile | NormalizedProfile,
    *,
    llm_keyword_resolutions: Mapping[str, KeywordMatchDetail] | None = None,
) -> KeywordAnalysis:
    """Clasifica las keywords de `JobAnalysis` en 4 categorías estrictas."""
    normalized = _ensure_normalized(profile)
    keywords = _extract_job_keywords(job)
    req_by_id = {req.id: req for req in job.requirements}

    buckets: dict[KeywordCategory, list[str]] = {
        "exact": [],
        "equivalent": [],
        "semantic": [],
        "missing": [],
    }
    details: list[KeywordMatchDetail] = []

    for keyword in keywords:
        detail = _classify_single_keyword(
            keyword, normalized, requirement_matches, req_by_id
        )
        if detail.category == "missing" and llm_keyword_resolutions:
            llm_detail = llm_keyword_resolutions.get(_normalize_text(keyword))
            if llm_detail is not None and llm_detail.evidence_ids:
                detail = llm_detail
        buckets[detail.category].append(detail.keyword)
        details.append(detail)

    return KeywordAnalysis(
        exact=buckets["exact"],
        equivalent=buckets["equivalent"],
        semantic=buckets["semantic"],
        missing=buckets["missing"],
        details=details,
    )


def _sha256_json(payload: object) -> str:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def match_profile_to_job(
    job: JobAnalysis,
    profile: Profile | NormalizedProfile,
    *,
    client: LLMProvider | None = None,
    provider: str | None = None,
    model: str | None = None,
    stage_overrides: Mapping[str, StageModelConfig] | None = None,
    cache: StageCache | None = None,
    use_cache: bool = True,
    use_llm: bool = True,
    max_attempts: int = 2,
) -> StageResult[MatchReport]:
    """Ejecuta la Etapa 2 (ProfileMatcher) con pre-match determinístico y resolución LLM."""
    started = time.perf_counter()
    normalized = _ensure_normalized(profile)

    stage_provider, stage_model = resolve_stage_model(
        MATCHER_STAGE,
        default_provider=provider,
        default_model=model,
        overrides=stage_overrides,
    )

    active_cache = cache if use_cache else None
    cache_key: str | None = None
    if active_cache is not None:
        job_hash = _sha256_json(job.model_dump(mode="json"))
        profile_hash = _sha256_json(normalized.profile.model_dump(mode="json"))
        cache_key = StageCache.make_key(
            MATCHER_STAGE,
            MATCHER_SCHEMA_VERSION,
            {
                "job_hash": job_hash,
                "profile_hash": profile_hash,
                "use_llm": use_llm,
                "keyword_llm": True,
            },
        )
        cached_report = active_cache.get(MATCHER_STAGE, cache_key, MatchReport)
        if cached_report is not None:
            if (
                not cached_report.keyword_analysis.details
                and _extract_job_keywords(job)
                and not (
                    cached_report.keyword_analysis.exact
                    or cached_report.keyword_analysis.equivalent
                    or cached_report.keyword_analysis.semantic
                    or cached_report.keyword_analysis.missing
                )
            ):
                cached_report = cached_report.model_copy(
                    update={
                        "keyword_analysis": classify_keywords(
                            job, cached_report.requirement_matches, normalized
                        )
                    }
                )
            elapsed_ms = int(round((time.perf_counter() - started) * 1000))
            return StageResult(
                data=cached_report,
                metrics=StageMetrics(
                    stage=MATCHER_STAGE,
                    provider=stage_provider or getattr(client, "name", None),
                    model=stage_model,
                    elapsed_ms=elapsed_ms,
                    cached=True,
                    attempts=0,
                ),
            )

    deterministic_matches, unresolved = deterministic_prematch(job, normalized)
    pre_keyword_analysis = classify_keywords(job, deterministic_matches, normalized)
    unresolved_keywords = list(pre_keyword_analysis.missing)
    is_cross_lang = _detect_profile_lang(normalized.profile) != job.detected_lang

    llm_matches: list[RequirementMatch] = []
    llm_keyword_resolutions: dict[str, KeywordMatchDetail] = {}
    attempts = 0
    metric_provider: str | None = stage_provider or getattr(client, "name", None)
    metric_model: str | None = stage_model

    should_call_llm = use_llm and (
        bool(unresolved) or (is_cross_lang and bool(unresolved_keywords))
    )

    if should_call_llm:
        active_client: LLMProvider
        if client is None:
            try:
                provider_name, model_name = resolve_provider(stage_provider, stage_model)
                active_client = create_provider(provider_name)
            except ProviderError as exc:
                raise StageError(str(exc)) from exc
        else:
            active_client = client
            provider_name = (
                stage_provider or getattr(client, "name", None) or "custom"
            )
            model_name = (
                stage_model
                or os.environ.get("CV_MODEL")
                or DEFAULT_MODELS.get(provider_name, "test-model")
            )

        llm_result = run_structured_stage(
            MATCHER_STAGE,
            schema=_SemanticMatchBatch,
            system_prompt=MATCHER_SYSTEM_PROMPT,
            user_prompt=_build_matcher_user_prompt(
                job,
                unresolved,
                normalized,
                unresolved_keywords=unresolved_keywords,
            ),
            client=active_client,
            model=model_name,
            tool_name=MATCHER_TOOL_NAME,
            tool_description=(
                "Envía la clasificación semántica de requisitos y keywords pendientes contra el perfil."
            ),
            cache=None,
            cache_key=None,
            max_attempts=max_attempts,
        )
        llm_matches = _sanitize_llm_resolutions(
            unresolved, llm_result.data, normalized
        )
        llm_keyword_resolutions = _sanitize_llm_keyword_resolutions(
            unresolved_keywords, llm_result.data, normalized
        )
        attempts = llm_result.metrics.attempts
        metric_provider = llm_result.metrics.provider
        metric_model = llm_result.metrics.model
    elif unresolved:
        llm_matches = [
            RequirementMatch(
                requirement_id=req.id,
                requirement_text=req.text,
                priority=req.priority,
                status="missing",
                matched_source_ids=[],
                matched_terms=[],
                rationale="Sin coincidencia determinística en el perfil.",
                resolved_by="deterministic",
                allows_skill_claim=False,
            )
            for req in unresolved
        ]

    by_req_id = {
        match.requirement_id: match
        for match in (*deterministic_matches, *llm_matches)
    }
    ordered_matches = [by_req_id[req.id] for req in job.requirements]

    (
        score,
        verdict,
        breakdown,
        missing_must_haves,
        context_only_terms,
    ) = compute_profile_fit_score(job, ordered_matches, normalized)
    selection_plan = build_selection_plan(job, ordered_matches, normalized)
    keyword_analysis = classify_keywords(
        job,
        ordered_matches,
        normalized,
        llm_keyword_resolutions=llm_keyword_resolutions,
    )

    report = MatchReport(
        profile_fit_score=score,
        fit_verdict=verdict,
        requirement_matches=ordered_matches,
        breakdown=breakdown,
        selection_plan=selection_plan,
        missing_must_haves=missing_must_haves,
        context_only_terms=context_only_terms,
        keyword_analysis=keyword_analysis,
    )

    if active_cache is not None and cache_key is not None:
        active_cache.set(MATCHER_STAGE, cache_key, report)

    elapsed_ms = int(round((time.perf_counter() - started) * 1000))
    return StageResult(
        data=report,
        metrics=StageMetrics(
            stage=MATCHER_STAGE,
            provider=metric_provider or "deterministic",
            model=metric_model or "deterministic",
            elapsed_ms=elapsed_ms,
            cached=False,
            attempts=attempts,
        ),
    )
