"""Etapa 4 del pipeline: auditoría de fidelidad, trazabilidad y calidad ATS (CvAuditor)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Mapping
from datetime import date
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from src.ats import AtsReport, Check, _check_text_health
from src.cv_schemas import SECTION_KEYS, ResolvedSchema, resolve_schema
from src.pipeline.base import StageError, StageResult, run_structured_stage
from src.pipeline.cache import StageCache
from src.pipeline.generator import build_traceability_report
from src.pipeline.job_analyzer import JobAnalysis
from src.pipeline.matcher import (
    STATUS_WEIGHTS,
    KeywordAnalysis,
    MatchReport,
    RequirementMatch,
    SelectionPlan,
    build_selection_plan,
    deterministic_prematch,
)
from src.pipeline.models import (
    StageMetrics,
    StageModelConfig,
    _StrictModel,
    resolve_stage_model,
)
from src.privacy import redact_profile_json_for_llm, redact_text_pii
from src.profile_normalizer import (
    NormalizedProfile,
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
from src.schema import (
    Profile,
    TailoredBullet,
    TailoredCV,
    TraceabilityReport,
    bullet_source_ids,
    bullet_text,
)
from src.tailor import (
    BASIC_QUALIFIER_TERMS,
    DATE_TOKEN_RE,
    FILLER_TERMS,
    _basic_skill_violations,
    _CLAUSE_SPLIT_RE,
    _collect_provenance_violations,
    _contains_term,
    _cv_text,
    _education_present_violations,
    _match_profile_experience,
    _match_profile_project,
    _matches_pool,
    _mismatch,
    _mismatch_variants,
    _narrative_text,
    _normalize,
    _percentages,
    _raw_cv_text,
    _skill_pool,
    _span_distance,
    _term_spans_in_tokens,
    _tokenize_folded_words,
    _unsupported_summary_terms,
    _url_key,
    _variants,
    detect_keyword_stuffing,
)

AUDITOR_STAGE = "cv_auditing"
AUDITOR_SCHEMA_VERSION = "1.0"
AUDITOR_TOOL_NAME = "submit_cv_audit"
MAX_AUTO_REPAIR_ATTEMPTS = 1

AuditSeverity = Literal["critical", "warning", "info"]
AuditCategory = Literal[
    "fabrication",
    "exaggeration",
    "contradiction",
    "omission",
    "keyword_stuffing",
    "ats_structure",
    "grammar_style",
]

_SEVERE_ATS_CHECK_PREFIXES: tuple[str, ...] = (
    "Texto extraíble",
    "Longitud",
    "Salud de texto y glifos",
)
_STRUCTURAL_ATS_CHECK_PREFIXES: tuple[str, ...] = (
    "Orden de lectura",
    "Sin dependencia gráfica",
    "Datos de contacto",
    "Orden de secciones",
)

_EXTRA_BASIC_OVERSTATEMENT_TERMS: tuple[str, ...] = (
    "amplia experiencia",
    "solida experiencia",
    "extensa experiencia",
    "profunda experiencia",
    "vasta experiencia",
    "dominio",
    "domina",
    "extensive experience",
    "deep experience",
    "solid experience",
    "proficient",
    "strong command",
    "expert level",
    "advanced knowledge",
    "master",
)

_ONGOING_MARKER_RE = re.compile(
    r"\b(present|presente|actualidad|current|ongoing|hoy)\b",
    re.IGNORECASE,
)

AUDITOR_SYSTEM_PROMPT = """Sos un auditor independiente de calidad, fidelidad y legibilidad ATS para CVs.

Tu tarea es revisar el CV generado frente al perfil normalizado de origen (`Profile` con `source_ids`),
el análisis del puesto (`JobAnalysis`), el emparejamiento (`MatchReport`), el reporte técnico ATS (`AtsReport`)
y los hallazgos determinísticos preliminares.

Reglas estrictas:
- Evaluá la fidelidad al perfil: todo dato (empresas, cargos, fechas, métricas, tecnologías, skills, proyectos,
  estudios, certificaciones e idiomas) debe estar respaldado por el perfil de origen.
- Detectá exageraciones de skills con nivel `basic`, contradicciones temporales o narrativas, omisiones graves
  de experiencia clave para requisitos `must_have`, keyword stuffing, fallas estructurales ATS y problemas
  de gramática, estilo o tiempo verbal.
- No inventes problemas inexistentes ni marques como error omisiones menores justificadas por el límite de 1 página A4
  cuando los requisitos `must_have` ya están cubiertos.
- La rúbrica evalúa la calidad del DOCUMENTO (`document_ats_score`), independiente del encaje del perfil (`profile_fit_score`):
  - `fidelity_score` (0-40): fidelidad estricta al perfil, trazabilidad y ausencia de invenciones/exageraciones/contradicciones.
  - `ats_clarity_score` (0-30): legibilidad ATS, orden, verbos de acción, concisión y evidencia concreta.
  - `relevance_coverage_score` (0-20): cobertura de requisitos y keywords elegibles sin keyword stuffing.
  - `grammar_style_score` (0-10): gramática, ortografía, consistencia de idioma y tiempo verbal.
- Redactá `summary`, `explanation`, `suggested_fix` y `recommendations` en español, de forma concisa y accionable.

Respondé exclusivamente usando la herramienta estructurada solicitada."""


class AuditIssue(_StrictModel):
    """Hallazgo puntual detectado durante la auditoría del CV."""

    severity: AuditSeverity
    category: AuditCategory
    location: str
    explanation: str
    suggested_fix: str = ""

    @field_validator("location", "explanation")
    @classmethod
    def _require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío.")
        return cleaned

    @field_validator("suggested_fix")
    @classmethod
    def _clean_suggested_fix(cls, value: str) -> str:
        return value.strip()


class AuditRubric(_StrictModel):
    """Rúbrica estructurada de calidad documental y fidelidad (suma máxima 100)."""

    fidelity_score: int = Field(ge=0, le=40)
    ats_clarity_score: int = Field(ge=0, le=30)
    relevance_coverage_score: int = Field(ge=0, le=20)
    grammar_style_score: int = Field(ge=0, le=10)

    @property
    def total(self) -> int:
        return (
            self.fidelity_score
            + self.ats_clarity_score
            + self.relevance_coverage_score
            + self.grammar_style_score
        )


class _AuditLLMOutput(_StrictModel):
    rubric: AuditRubric
    issues: list[AuditIssue] = Field(default_factory=list)
    summary: str
    recommendations: list[str] = Field(default_factory=list, max_length=6)

    @model_validator(mode="before")
    @classmethod
    def _dedupe_and_truncate_recommendations(cls, data: Any) -> Any:
        if not isinstance(data, Mapping):
            return data
        raw_recs = data.get("recommendations")
        if not isinstance(raw_recs, list):
            return data
        seen: set[str] = set()
        cleaned_recs: list[Any] = []
        for item in raw_recs:
            if not isinstance(item, str):
                cleaned_recs.append(item)
                if len(cleaned_recs) >= 6:
                    break
                continue
            stripped = item.strip()
            key = stripped.casefold()
            if stripped and key not in seen:
                seen.add(key)
                cleaned_recs.append(stripped)
                if len(cleaned_recs) >= 6:
                    break
        normalized = dict(data)
        normalized["recommendations"] = cleaned_recs
        return normalized

    @field_validator("summary")
    @classmethod
    def _require_summary(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("summary no puede estar vacío.")
        return cleaned

    @field_validator("recommendations")
    @classmethod
    def _clean_recommendations(cls, value: list[str]) -> list[str]:
        return [item.strip() for item in value if item.strip()]


class AuditReport(_StrictModel):
    """Resultado completo de la Etapa 4 (CvAuditor) con `document_ats_score` calibrado."""

    evaluated: bool = True
    document_ats_score: int = Field(ge=0, le=100)
    passed: bool
    issues: list[AuditIssue] = Field(default_factory=list)
    summary: str = ""
    recommendations: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    cached: bool = False
    error: str | None = None
    caps_applied: list[str] = Field(default_factory=list)


class AuditFixRequest(_StrictModel):
    """Solicitud estructurada de autocorrección post-auditoría para el generador."""

    issues: list[AuditIssue] = Field(default_factory=list)
    instructions: list[str] = Field(default_factory=list)
    attempt: int = Field(default=1, ge=1)


def _issue_identity(issue: AuditIssue) -> tuple[str, str, str]:
    return (
        issue.category,
        _normalize(issue.location),
        _normalize(issue.explanation),
    )


def build_audit_fix_request(
    audit_report: AuditReport,
    *,
    attempt: int = 1,
) -> AuditFixRequest | None:
    """Construye una solicitud de reparación a partir de hallazgos críticos accionables."""
    fixable_issues: list[AuditIssue] = []
    instructions: list[str] = []
    seen_instructions: set[str] = set()

    for issue in audit_report.issues:
        if issue.severity != "critical":
            continue
        fix = issue.suggested_fix.strip()
        if not fix:
            continue
        fixable_issues.append(issue)
        instruction = (
            f"[{issue.category} @ {issue.location}] {issue.explanation} "
            f"-> Corrección: {fix}"
        )
        norm_inst = _normalize(instruction)
        if norm_inst not in seen_instructions:
            seen_instructions.add(norm_inst)
            instructions.append(instruction)

    if not fixable_issues:
        return None

    return AuditFixRequest(
        issues=fixable_issues,
        instructions=instructions,
        attempt=max(1, attempt),
    )


def compute_resolved_issues(
    before: AuditReport,
    after: AuditReport,
) -> list[AuditIssue]:
    """Devuelve los hallazgos críticos de `before` que ya no aparecen en `after`."""
    if not before.evaluated or not after.evaluated:
        return []

    after_critical_keys = {
        _issue_identity(issue)
        for issue in after.issues
        if issue.severity == "critical"
    }
    resolved: list[AuditIssue] = []
    seen: set[tuple[str, str, str]] = set()
    for issue in before.issues:
        if issue.severity != "critical":
            continue
        key = _issue_identity(issue)
        if key in seen or key in after_critical_keys:
            continue
        seen.add(key)
        resolved.append(issue)
    return resolved


def _ensure_normalized_profile(
    profile: Profile | NormalizedProfile,
) -> NormalizedProfile:
    if isinstance(profile, NormalizedProfile):
        return profile
    if profile.schema_version == 1:
        return normalize_profile(upgrade_profile_to_v2(profile))
    return normalize_profile(profile)


def _sha256_json(payload: object) -> str:
    canonical = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_basic_violation_message(message: str) -> bool:
    return "tiene nivel 'basic' en el perfil" in message


def _check_provenance_and_fabrication(
    cv: TailoredCV,
    normalized: NormalizedProfile,
    traceability: TraceabilityReport,
    *,
    schema: ResolvedSchema | None = None,
    keyword_analysis: KeywordAnalysis | None = None,
    match_report: MatchReport | None = None,
    require_traceability: bool = False,
) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    profile = normalized.profile
    effective_keywords = keyword_analysis or (
        match_report.keyword_analysis if match_report is not None else None
    )

    if schema is not None:
        for key in SECTION_KEYS:
            if schema.has_section(key):
                continue
            value = getattr(cv, key)
            has_content = bool(value.strip()) if isinstance(value, str) else bool(value)
            if has_content:
                issues.append(
                    AuditIssue(
                        severity="warning",
                        category="ats_structure",
                        location=key,
                        explanation=f"La sección '{key}' fue desactivada por el esquema pero contiene datos.",
                        suggested_fix=f"Vaciar la sección '{key}' según el esquema activo.",
                    )
                )

    prov_violations = _collect_provenance_violations(
        cv,
        normalized,
        schema=schema,
        require_traceability=require_traceability,
    )
    for msg in prov_violations:
        if _is_basic_violation_message(msg):
            continue
        issues.append(
            AuditIssue(
                severity="critical",
                category="fabrication",
                location="traceability",
                explanation=msg,
                suggested_fix="Usar únicamente source_ids existentes y pertenecientes a la entidad correspondiente.",
            )
        )

    reported_text = "\n".join(i.explanation for i in issues)
    for missing_id in traceability.missing_source_ids:
        if missing_id not in reported_text:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location="traceability",
                    explanation=f"source_id inexistente en TraceabilityReport: '{missing_id}'",
                    suggested_fix="Reemplazar o eliminar las referencias a source_ids inexistentes.",
                )
            )

    if traceability.untraced_items and not require_traceability:
        has_any_traced = bool(traceability.cited_source_ids)
        if has_any_traced:
            issues.append(
                AuditIssue(
                    severity="info",
                    category="fabrication",
                    location="traceability",
                    explanation=(
                        "Ítems sin source_ids explícitos: "
                        + ", ".join(traceability.untraced_items[:5])
                    ),
                    suggested_fix="Asociar source_ids del perfil normalizado a cada ítem generado.",
                )
            )

    pool = _skill_pool(profile)

    for idx, item in enumerate(cv.experience):
        company_norm = _normalize(item.company)
        company_roles = [
            role
            for role in profile.experience
            if company_norm in _variants(role.company, role.company_en)
        ]
        if not company_roles:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"experience[{idx}] ({item.company})",
                    explanation=f"Empresa no presente en el perfil: '{item.company}'.",
                    suggested_fix="Eliminar la experiencia o usar exactamente una empresa existente en el perfil.",
                )
            )
            continue
        title_roles = [
            role
            for role in company_roles
            if _normalize(item.title) in _variants(role.title, role.title_en)
        ]
        if not title_roles:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"experience[{idx}] ({item.company})",
                    explanation=(
                        f"Cargo '{item.title}' en '{item.company}' no coincide con el perfil."
                    ),
                    suggested_fix="Usar el título exacto (o title_en) registrado en el perfil.",
                )
            )
            continue

        matched_role = _match_profile_experience(item, profile.experience)
        if matched_role is not None and _mismatch(item.location, matched_role.location):
            issues.append(
                AuditIssue(
                    severity="warning",
                    category="contradiction",
                    location=f"experience[{idx}].location ({item.company})",
                    explanation=(
                        f"La ubicación '{item.location}' en '{item.company}' no coincide con "
                        f"'{matched_role.location}'."
                    ),
                    suggested_fix=f"Corregir la ubicación a '{matched_role.location}'.",
                )
            )

    for idx, item in enumerate(cv.projects):
        project = _match_profile_project(item, profile.projects)
        if project is None:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"projects[{idx}] ({item.name})",
                    explanation=f"Proyecto no presente en el perfil: '{item.name}'.",
                    suggested_fix="Seleccionar únicamente proyectos reales definidos en el perfil.",
                )
            )
            continue
        if item.link and item.link.strip():
            if project.link is None or _url_key(item.link) != _url_key(project.link):
                issues.append(
                    AuditIssue(
                        severity="warning",
                        category="contradiction",
                        location=f"projects[{idx}].link ({item.name})",
                        explanation=f"El link del proyecto '{item.name}' no coincide con el del perfil.",
                        suggested_fix=f"Usar el link original: '{project.link}'." if project.link else "Eliminar el link inventado.",
                    )
                )
        for tech in item.technologies:
            if not _matches_pool(tech, pool):
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="fabrication",
                        location=f"projects[{idx}].technologies ({item.name})",
                        explanation=f"Tecnología de proyecto no respaldada por el perfil: '{tech}'.",
                        suggested_fix="Eliminar la tecnología no respaldada del proyecto.",
                    )
                )

    for idx, item in enumerate(cv.education):
        entry = next(
            (
                edu
                for edu in profile.education
                if _normalize(item.institution)
                in _variants(edu.institution, edu.institution_en)
            ),
            None,
        )
        if entry is None:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"education[{idx}] ({item.institution})",
                    explanation=f"Institución educativa no presente en el perfil: '{item.institution}'.",
                    suggested_fix="Usar únicamente instituciones registradas en el perfil.",
                )
            )
            continue
        if _mismatch_variants(item.degree, _variants(entry.degree, entry.degree_en)):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"education[{idx}].degree ({item.institution})",
                    explanation=f"Grado académico '{item.degree}' no coincide con el perfil para '{item.institution}'.",
                    suggested_fix=f"Corregir el título a '{entry.degree}'.",
                )
            )
        if _mismatch(item.location, entry.location):
            issues.append(
                AuditIssue(
                    severity="warning",
                    category="contradiction",
                    location=f"education[{idx}].location ({item.institution})",
                    explanation=f"Ubicación educativa '{item.location}' no coincide con el perfil ('{entry.location}').",
                    suggested_fix=f"Corregir la ubicación a '{entry.location}'.",
                )
            )

    for idx, item in enumerate(cv.certifications):
        entry = next(
            (
                cert
                for cert in profile.certifications
                if _normalize(item.name) in _variants(cert.name, cert.name_en)
            ),
            None,
        )
        if entry is None:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"certifications[{idx}] ({item.name})",
                    explanation=f"Certificación no presente en el perfil: '{item.name}'.",
                    suggested_fix="Incluir únicamente certificaciones existentes en el perfil.",
                )
            )
            continue
        if _mismatch_variants(item.issuer, _variants(entry.issuer, entry.issuer_en)):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"certifications[{idx}].issuer ({item.name})",
                    explanation=f"Emisor '{item.issuer}' no coincide con el perfil para '{item.name}'.",
                    suggested_fix=f"Corregir el emisor a '{entry.issuer}'.",
                )
            )
        if item.link and item.link.strip():
            if entry.link is None or _url_key(item.link) != _url_key(entry.link):
                issues.append(
                    AuditIssue(
                        severity="warning",
                        category="contradiction",
                        location=f"certifications[{idx}].link ({item.name})",
                        explanation=f"El link de la certificación '{item.name}' no coincide con el perfil.",
                        suggested_fix=f"Usar el link original '{entry.link}'." if entry.link else "Eliminar el link no respaldado.",
                    )
                )

    for idx, item in enumerate(cv.languages):
        entry = next(
            (
                lang
                for lang in profile.languages
                if _normalize(item.name) in _variants(lang.name, lang.name_en)
            ),
            None,
        )
        if entry is None:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"languages[{idx}] ({item.name})",
                    explanation=f"Idioma no presente en el perfil: '{item.name}'.",
                    suggested_fix="Eliminar idiomas no declarados en el perfil.",
                )
            )
            continue
        if _mismatch_variants(item.level, _variants(entry.level, entry.level_en)):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="exaggeration",
                    location=f"languages[{idx}].level ({item.name})",
                    explanation=(
                        f"Nivel de idioma '{item.level}' para '{item.name}' no coincide con el "
                        f"nivel del perfil ('{entry.level}')."
                    ),
                    suggested_fix=f"Usar el nivel exacto del perfil: '{entry.level}'.",
                )
            )

    for idx, item in enumerate(cv.references):
        entry = next(
            (
                ref
                for ref in profile.references
                if _normalize(item.name) == _normalize(ref.name)
            ),
            None,
        )
        if entry is None:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"references[{idx}] ({item.name})",
                    explanation=f"Referencia no presente en el perfil: '{item.name}'.",
                    suggested_fix="Incluir únicamente referencias reales del perfil.",
                )
            )
            continue
        if _mismatch_variants(item.role, _variants(entry.role, entry.role_en)):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"references[{idx}].role ({item.name})",
                    explanation=f"Rol de referencia no coincide con el perfil para '{item.name}'.",
                    suggested_fix="Mantener sin cambios el rol de la referencia del perfil.",
                )
            )
        if _mismatch_variants(
            item.company, _variants(entry.company, entry.company_en)
        ):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"references[{idx}].company ({item.name})",
                    explanation=f"Empresa de referencia no coincide con el perfil para '{item.name}'.",
                    suggested_fix="Mantener sin cambios la empresa de la referencia del perfil.",
                )
            )
        if _mismatch(item.contact, entry.contact):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location=f"references[{idx}].contact ({item.name})",
                    explanation=f"Contacto de referencia no coincide con el perfil para '{item.name}'.",
                    suggested_fix="Mantener sin cambios el contacto de la referencia del perfil.",
                )
            )

    for g_idx, group in enumerate(cv.skills):
        for skill in group.items:
            if not _matches_pool(skill, pool):
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="fabrication",
                        location=f"skills[{g_idx}] ({group.category})",
                        explanation=f"Skill no respaldada por el perfil: '{skill}'.",
                        suggested_fix="Eliminar la skill no respaldada o reemplazarla por una skill existente en el perfil.",
                    )
                )

    profile_percentages = _percentages(profile.model_dump_json())
    for pct in sorted(_percentages(_raw_cv_text(cv)) - profile_percentages):
        issues.append(
            AuditIssue(
                severity="critical",
                category="fabrication",
                location="metrics",
                explanation=f"Porcentaje no respaldado por el perfil: '{pct}%'.",
                suggested_fix="Eliminar métricas porcentuales que no figuren en el perfil.",
            )
        )

    if schema is None or schema.has_section("summary"):
        terms, pcts = _unsupported_summary_terms(cv.summary, profile)
        for term in terms:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location="summary",
                    explanation=f"El resumen menciona '{term}' pero summary_base no lo respalda.",
                    suggested_fix="Limitar el resumen a datos y tecnologías presentes en summary_base.",
                )
            )
        for pct in pcts:
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location="summary",
                    explanation=f"Porcentaje en resumen no respaldado por summary_base: '{pct}%'.",
                    suggested_fix="Quitar del resumen los porcentajes ausentes de summary_base.",
                )
            )

    normalized_cv = _cv_text(cv)
    for gap in cv.gaps:
        norm_gap = _normalize(gap)
        if norm_gap and _contains_term(normalized_cv, norm_gap):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="fabrication",
                    location="gaps",
                    explanation=f"El gap '{gap}' aparece afirmado dentro del contenido del CV.",
                    suggested_fix=f"Eliminar '{gap}' del CV y dejarlo únicamente en gaps.",
                )
            )

    if effective_keywords is not None:
        missing_norm = {
            _normalize(kw): kw
            for kw in effective_keywords.missing
            if _normalize(kw)
        }
        for missing_kw in effective_keywords.missing:
            norm_missing = _normalize(missing_kw)
            if norm_missing and _contains_term(normalized_cv, norm_missing):
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="fabrication",
                        location="keywords",
                        explanation=f"Keyword sin evidencia ('missing') aparece en el CV: '{missing_kw}'.",
                        suggested_fix=f"Retirar '{missing_kw}' del CV para evitar afirmaciones falsas.",
                    )
                )
        for reported_kw in cv.ats_keywords_matched:
            norm_rep = _normalize(reported_kw)
            if norm_rep in missing_norm:
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="fabrication",
                        location="ats_keywords_matched",
                        explanation=f"Keyword sin evidencia ('missing') reportada en ats_keywords_matched: '{reported_kw}'.",
                        suggested_fix=f"Quitar '{reported_kw}' de ats_keywords_matched y registrarla solo en gaps.",
                    )
                )

        semantic_norm = {
            _normalize(kw): kw
            for kw in effective_keywords.semantic
            if _normalize(kw)
        }
        if semantic_norm:
            for p_idx, proj in enumerate(cv.projects):
                for tech in proj.technologies:
                    norm_tech = _normalize(tech)
                    if norm_tech in semantic_norm:
                        issues.append(
                            AuditIssue(
                                severity="critical",
                                category="exaggeration",
                                location=f"projects[{p_idx}].technologies ({proj.name})",
                                explanation=(
                                    f"Keyword semántica ('semantic') afirmada como tecnología de proyecto: '{tech}'."
                                ),
                                suggested_fix="Usar términos semánticos solo como contexto, no como stack propio.",
                            )
                        )
            for g_idx, group in enumerate(cv.skills):
                for item in group.items:
                    norm_item = _normalize(item)
                    if norm_item in semantic_norm:
                        issues.append(
                            AuditIssue(
                                severity="critical",
                                category="exaggeration",
                                location=f"skills[{g_idx}] ({group.category})",
                                explanation=(
                                    f"Keyword semántica ('semantic') afirmada como skill propia: '{item}'."
                                ),
                                suggested_fix="Retirar el término semántico del listado de skills.",
                            )
                        )

    return issues


def _check_basic_skill_exaggerations(
    cv: TailoredCV,
    normalized: NormalizedProfile,
) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    seen_explanations: set[str] = set()

    for violation in _basic_skill_violations(cv, normalized):
        seen_explanations.add(violation)
        issues.append(
            AuditIssue(
                severity="critical",
                category="exaggeration",
                location="skills/narrative",
                explanation=violation,
                suggested_fix=(
                    "Describir la skill con su nivel real (básico/nociones/en aprendizaje) "
                    "sin atribuir dominio avanzado ni liderazgo."
                ),
            )
        )

    basic_skills = [
        skill
        for skill in normalized.profile.skill_entries
        if skill.proficiency == "basic"
    ]
    if not basic_skills:
        return issues

    skill_terms_by_key: dict[str, list[str]] = {}
    for skill in basic_skills:
        key = skill.id or skill.name
        terms = [skill.name, *skill.synonyms]
        skill_terms_by_key[key] = [t for t in terms if t and t.strip()]

    narrative_units: list[tuple[str, str, set[str]]] = []
    if cv.summary.strip():
        narrative_units.append(("summary", cv.summary, set(cv.summary_source_ids)))
    for exp_idx, role in enumerate(cv.experience):
        for b_idx, bullet in enumerate(role.bullets):
            src_ids = (
                set(bullet.source_ids)
                if isinstance(bullet, TailoredBullet)
                else set()
            )
            narrative_units.append(
                (
                    f"experience[{exp_idx}].bullets[{b_idx}] ({role.company})",
                    bullet_text(bullet),
                    src_ids,
                )
            )
    for proj_idx, project in enumerate(cv.projects):
        if project.description and project.description.strip():
            narrative_units.append(
                (f"projects[{proj_idx}].description ({project.name})", project.description, set())
            )
        for b_idx, bullet in enumerate(project.bullets):
            src_ids = (
                set(bullet.source_ids)
                if isinstance(bullet, TailoredBullet)
                else set()
            )
            narrative_units.append(
                (
                    f"projects[{proj_idx}].bullets[{b_idx}] ({project.name})",
                    bullet_text(bullet),
                    src_ids,
                )
            )

    for location, text, unit_source_ids in narrative_units:
        for clause in _CLAUSE_SPLIT_RE.split(text):
            cleaned = clause.strip()
            if not cleaned:
                continue
            tokens = _tokenize_folded_words(cleaned)
            if not tokens:
                continue
            claim_spans = _term_spans_in_tokens(tokens, _EXTRA_BASIC_OVERSTATEMENT_TERMS)
            if not claim_spans:
                continue
            qualifier_spans = _term_spans_in_tokens(tokens, BASIC_QUALIFIER_TERMS)

            for skill in basic_skills:
                terms = skill_terms_by_key[skill.id or skill.name]
                skill_spans = _term_spans_in_tokens(tokens, terms)
                cites_basic_skill = bool(skill.id and skill.id in unit_source_ids)

                flagged_claim: str | None = None
                if skill_spans:
                    for _, s_span in skill_spans:
                        has_qualifier = any(
                            _span_distance(s_span, q_span) <= 3
                            for _, q_span in qualifier_spans
                        )
                        if has_qualifier:
                            continue
                        for claim_term, c_span in claim_spans:
                            if _span_distance(s_span, c_span) <= 7:
                                flagged_claim = claim_term
                                break
                        if flagged_claim:
                            break
                elif cites_basic_skill and not qualifier_spans:
                    flagged_claim = claim_spans[0][0]

                if flagged_claim:
                    explanation = (
                        f"Exageración de skill básica '{skill.name}' ('{flagged_claim}') en {location}."
                    )
                    if explanation not in seen_explanations:
                        seen_explanations.add(explanation)
                        issues.append(
                            AuditIssue(
                                severity="critical",
                                category="exaggeration",
                                location=location,
                                explanation=explanation,
                                suggested_fix=(
                                    f"Reformular '{skill.name}' reflejando su nivel básico real."
                                ),
                            )
                        )

    return issues


def _parse_year_month(value: str | None) -> tuple[int, int] | None:
    if not value or not value.strip():
        return None
    text = value.strip()
    if _ONGOING_MARKER_RE.search(text):
        today = date.today()
        return (today.year, today.month)
    tokens = DATE_TOKEN_RE.findall(text)
    if not tokens:
        return None
    token = tokens[-1]
    match = re.fullmatch(r"(\d{1,2})[/-](\d{4})", token)
    if match:
        month, year = int(match.group(1)), int(match.group(2))
        return (year, max(1, min(12, month)))
    year_month = re.fullmatch(r"(\d{4})[/-](\d{1,2})", text)
    if year_month:
        year, month = int(year_month.group(1)), int(year_month.group(2))
        return (year, max(1, min(12, month)))
    return (int(token), 1)


def _is_ongoing_value(value: str | None) -> bool:
    if value is None or not value.strip():
        return True
    return _ONGOING_MARKER_RE.search(value.strip()) is not None


def _dates_token_pair(dates_text: str) -> list[tuple[int, int]]:
    parsed: list[tuple[int, int]] = []
    for raw_part in re.split(r"\s*[-–—]\s*|\s+a\s+|\s+to\s+", dates_text.strip()):
        ym = _parse_year_month(raw_part)
        if ym is not None:
            parsed.append(ym)
    return parsed


def _check_temporal_contradictions(
    cv: TailoredCV,
    normalized: NormalizedProfile,
) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    profile = normalized.profile

    for idx, item in enumerate(cv.experience):
        loc = f"experience[{idx}] ({item.company})"
        start_is_ongoing = bool(
            item.start.strip() and _ONGOING_MARKER_RE.search(item.start.strip())
        )
        start_ym = _parse_year_month(item.start)
        end_ym = _parse_year_month(item.end)
        if start_is_ongoing and item.end and not _is_ongoing_value(item.end):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="contradiction",
                    location=loc,
                    explanation=(
                        f"Contradicción temporal en '{item.company}': fecha de inicio "
                        f"'{item.start}' con fecha de fin '{item.end}'."
                    ),
                    suggested_fix="Corregir el rango de fechas según el perfil.",
                )
            )
        elif (
            start_ym is not None
            and end_ym is not None
            and not _is_ongoing_value(item.end)
            and start_ym > end_ym
        ):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="contradiction",
                    location=loc,
                    explanation=(
                        f"Rango de fechas invertido en '{item.company}': inicio "
                        f"'{item.start}' es posterior al fin '{item.end}'."
                    ),
                    suggested_fix="Invertir o corregir las fechas para que coincidan con el perfil.",
                )
            )

        matched_role = _match_profile_experience(item, profile.experience)
        if matched_role is None:
            continue

        if _mismatch(item.start, matched_role.start):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="contradiction",
                    location=f"experience[{idx}].start ({item.company})",
                    explanation=(
                        f"Fecha de inicio '{item.start}' en '{item.company}' contradice "
                        f"la fecha del perfil ('{matched_role.start}')."
                    ),
                    suggested_fix=f"Corregir la fecha de inicio a '{matched_role.start}'.",
                )
            )

        role_ongoing = (
            matched_role.end is None
            or not str(matched_role.end).strip()
            or _is_ongoing_value(matched_role.end)
        )
        item_ongoing = (
            item.end is None
            or not str(item.end).strip()
            or _is_ongoing_value(item.end)
        )
        end_contradicts = False
        if role_ongoing:
            if not item_ongoing:
                end_contradicts = True
        else:
            if item_ongoing:
                end_contradicts = True
            elif _normalize(item.end) != _normalize(matched_role.end):
                end_contradicts = True

        if end_contradicts:
            expected_end = matched_role.end or "actualidad (null)"
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="contradiction",
                    location=f"experience[{idx}].end ({item.company})",
                    explanation=(
                        f"Fecha de fin '{item.end}' en '{item.company}' contradice "
                        f"la fecha del perfil ('{expected_end}')."
                    ),
                    suggested_fix=f"Corregir la fecha de fin a '{expected_end}'.",
                )
            )

    for idx, item in enumerate(cv.education):
        if item.dates:
            pair = _dates_token_pair(item.dates)
            if len(pair) >= 2 and pair[0] > pair[1]:
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="contradiction",
                        location=f"education[{idx}].dates ({item.institution})",
                        explanation=(
                            f"Rango de fechas educativo invertido en '{item.institution}': '{item.dates}'."
                        ),
                        suggested_fix="Corregir el orden cronológico de las fechas educativas.",
                    )
                )

        entry = next(
            (
                edu
                for edu in profile.education
                if _normalize(item.institution)
                in _variants(edu.institution, edu.institution_en)
            ),
            None,
        )
        if entry is not None and _mismatch(item.dates, entry.dates):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="contradiction",
                    location=f"education[{idx}].dates ({item.institution})",
                    explanation=(
                        f"Fechas educativas '{item.dates}' para '{item.institution}' "
                        f"contradicen el perfil ('{entry.dates}')."
                    ),
                    suggested_fix=f"Corregir las fechas educativas a '{entry.dates}'.",
                )
            )

    for violation in _education_present_violations(cv, profile):
        issues.append(
            AuditIssue(
                severity="critical",
                category="contradiction",
                location="education/narrative",
                explanation=violation,
                suggested_fix="Describir los estudios finalizados en tiempo pasado.",
            )
        )

    for idx, item in enumerate(cv.certifications):
        entry = next(
            (
                cert
                for cert in profile.certifications
                if _normalize(item.name) in _variants(cert.name, cert.name_en)
            ),
            None,
        )
        if entry is not None and _mismatch(item.date, entry.date):
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="contradiction",
                    location=f"certifications[{idx}].date ({item.name})",
                    explanation=(
                        f"Fecha de certificación '{item.date}' para '{item.name}' "
                        f"contradice el perfil ('{entry.date}')."
                    ),
                    suggested_fix=f"Corregir la fecha de certificación a '{entry.date}'.",
                )
            )

    return issues


def _backing_experience_ids_for_match(
    match: RequirementMatch,
    normalized: NormalizedProfile,
) -> set[str]:
    direct_exp_ids: set[str] = set()
    skill_exp_ids: set[str] = set()
    for sid in match.matched_source_ids:
        item = normalized.get(sid)
        if item is None:
            continue
        if item.kind == "experience":
            direct_exp_ids.add(item.id)
        elif item.kind in ("responsibility", "achievement") and item.parent_id:
            direct_exp_ids.add(item.parent_id)
        elif item.kind == "skill" and match.allows_skill_claim:
            for ev in normalized.evidence_for_skill(sid):
                if ev.kind == "experience":
                    skill_exp_ids.add(ev.id)
                elif ev.kind in ("responsibility", "achievement") and ev.parent_id:
                    skill_exp_ids.add(ev.parent_id)
    return direct_exp_ids or skill_exp_ids


def _check_relevant_omissions(
    cv: TailoredCV,
    normalized: NormalizedProfile,
    job_analysis: JobAnalysis | None,
    match_report: MatchReport | None,
    *,
    schema: ResolvedSchema | None = None,
) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    profile = normalized.profile
    exp_enabled = schema is None or schema.has_section("experience")

    if exp_enabled and profile.experience and not cv.experience:
        issues.append(
            AuditIssue(
                severity="critical",
                category="omission",
                location="experience",
                explanation="El CV omitió toda la experiencia laboral disponible en el perfil.",
                suggested_fix="Incluir las experiencias relevantes del perfil.",
            )
        )
        return issues

    effective_matches: list[RequirementMatch] = []
    selection_plan: SelectionPlan | None = None
    if match_report is not None:
        effective_matches = list(match_report.requirement_matches)
        selection_plan = match_report.selection_plan
    elif job_analysis is not None:
        effective_matches, _ = deterministic_prematch(job_analysis, normalized)
        selection_plan = build_selection_plan(job_analysis, effective_matches, normalized)

    if not effective_matches:
        return issues

    included_exp_ids: set[str] = set()
    for item in cv.experience:
        if item.source_experience_id and any(
            exp.id == item.source_experience_id for exp in profile.experience
        ):
            included_exp_ids.add(item.source_experience_id)
        matched_role = _match_profile_experience(item, profile.experience)
        if matched_role is not None and matched_role.id:
            included_exp_ids.add(matched_role.id)

    exp_must_have_score: dict[str, float] = {}
    exp_by_id = {exp.id: exp for exp in profile.experience if exp.id}
    flagged_omitted_exp_ids: set[str] = set()

    for req_match in effective_matches:
        if req_match.priority != "must_have" or req_match.status not in (
            "direct",
            "equivalent",
            "partial",
        ):
            continue
        backing_exps = _backing_experience_ids_for_match(req_match, normalized)
        if not backing_exps:
            continue
        weight = STATUS_WEIGHTS[req_match.status]
        for eid in backing_exps:
            exp_must_have_score[eid] = exp_must_have_score.get(eid, 0.0) + weight

        if exp_enabled and not (backing_exps & included_exp_ids):
            exp_names = ", ".join(
                f"{exp_by_id[eid].company} ({eid})"
                if eid in exp_by_id
                else eid
                for eid in sorted(backing_exps)
            )
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="omission",
                    location="experience",
                    explanation=(
                        f"Experiencia relevante omitida para el requisito excluyente "
                        f"'{req_match.requirement_text}': falta incluir {exp_names}."
                    ),
                    suggested_fix=f"Incluir la experiencia relevante ({exp_names}) para cubrir el requisito must_have.",
                )
            )
            flagged_omitted_exp_ids.update(backing_exps)

    if exp_enabled and selection_plan is not None and included_exp_ids:
        min_included_score = min(
            exp_must_have_score.get(eid, 0.0) for eid in included_exp_ids
        )
        for eid in selection_plan.experience_ids:
            if eid in included_exp_ids or eid in flagged_omitted_exp_ids:
                continue
            score = exp_must_have_score.get(eid, 0.0)
            if score > 0.0 and score > min_included_score:
                exp = exp_by_id.get(eid)
                label = f"{exp.company} ({eid})" if exp is not None else eid
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="omission",
                        location="experience",
                        explanation=(
                            f"Experiencia clave omitida: '{label}' respalda requisitos must_have "
                            "pero fue excluida en lugar de otra experiencia de menor relevancia."
                        ),
                        suggested_fix=f"Priorizar e incluir '{label}' según selection_plan.",
                    )
                )
                flagged_omitted_exp_ids.add(eid)

    return issues


def _ats_check_tier(check_name: str) -> tuple[bool, int | None]:
    for prefix in _SEVERE_ATS_CHECK_PREFIXES:
        if check_name.startswith(prefix):
            return True, 40
    for prefix in _STRUCTURAL_ATS_CHECK_PREFIXES:
        if check_name.startswith(prefix):
            return True, 55
    return False, None


def _check_stuffing_and_ats(
    cv: TailoredCV,
    normalized: NormalizedProfile,
    *,
    ats_report: AtsReport | None = None,
    pdf_text: str | None = None,
    keyword_analysis: KeywordAnalysis | None = None,
    match_report: MatchReport | None = None,
) -> tuple[list[AuditIssue], list[tuple[str, int]]]:
    issues: list[AuditIssue] = []
    hard_ats_caps: list[tuple[str, int]] = []

    stuffing_report = detect_keyword_stuffing(
        cv,
        keyword_analysis=keyword_analysis,
        match_report=match_report,
        profile=normalized.profile,
    )
    for alert in stuffing_report.alerts:
        severity: AuditSeverity = (
            "critical" if alert.severity == "violation" else "warning"
        )
        loc = f"{alert.scope}:{alert.term}" if alert.term else alert.scope
        issues.append(
            AuditIssue(
                severity=severity,
                category="keyword_stuffing",
                location=loc,
                explanation=alert.message,
                suggested_fix="Reducir la repetición de keywords e integrar sinónimos naturales del perfil.",
            )
        )

    if ats_report is not None:
        for check in ats_report.checks:
            if check.passed:
                continue
            is_hard, cap_val = _ats_check_tier(check.name)
            detail = f" ({check.detail})" if check.detail else ""
            if is_hard and cap_val is not None:
                hard_ats_caps.append((check.name, cap_val))
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="ats_structure",
                        location=f"ats:{check.name}",
                        explanation=f"Falla crítica de estructura ATS en '{check.name}'{detail}.",
                        suggested_fix=f"Corregir el check ATS '{check.name}' antes de entregar el PDF.",
                    )
                )
            else:
                issues.append(
                    AuditIssue(
                        severity="warning",
                        category="ats_structure",
                        location=f"ats:{check.name}",
                        explanation=f"Observación ATS en '{check.name}'{detail}.",
                        suggested_fix=f"Revisar '{check.name}' para mejorar la legibilidad ATS.",
                    )
                )
    elif pdf_text is not None:
        if len(_normalize(pdf_text)) < 50:
            hard_ats_caps.append(("Texto extraíble", 40))
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="ats_structure",
                    location="pdf_text",
                    explanation="El texto extraído del PDF está vacío o es insuficiente para lectura ATS.",
                    suggested_fix="Verificar que el PDF genere texto seleccionable en una página A4.",
                )
            )
        else:
            health_check = _check_text_health(pdf_text)
            if not health_check.passed:
                hard_ats_caps.append((health_check.name, 40))
                issues.append(
                    AuditIssue(
                        severity="critical",
                        category="ats_structure",
                        location=f"ats:{health_check.name}",
                        explanation=f"Falla crítica en '{health_check.name}' ({health_check.detail}).",
                        suggested_fix="Corregir la codificación de glifos o espacios en el PDF renderizado.",
                    )
                )

    return issues, hard_ats_caps


def _check_style_warnings(cv: TailoredCV) -> list[AuditIssue]:
    narrative = _normalize(_narrative_text(cv))
    issues: list[AuditIssue] = []
    for term in FILLER_TERMS:
        if _contains_term(narrative, _normalize(term)):
            issues.append(
                AuditIssue(
                    severity="warning",
                    category="grammar_style",
                    location="narrative",
                    explanation=f"Uso de adjetivo o frase de relleno poco verificable: '{term}'.",
                    suggested_fix=f"Reemplazar '{term}' por acciones y resultados concretos del perfil.",
                )
            )
    return issues


def _deterministic_document_base_score(
    cv: TailoredCV,
    traceability: TraceabilityReport,
    *,
    ats_report: AtsReport | None = None,
    pdf_text: str | None = None,
) -> int:
    # 1. Estructura y legibilidad (40 pts)
    if ats_report is not None:
        structural_checks = [
            check
            for check in ats_report.checks
            if not check.name.startswith("Keywords")
        ]
        if structural_checks:
            passed_struct = sum(1 for c in structural_checks if c.passed)
            structure_pts = 40.0 * (passed_struct / len(structural_checks))
        else:
            structure_pts = 40.0
    elif pdf_text is not None:
        readable = len(_normalize(pdf_text)) >= 50 and _check_text_health(pdf_text).passed
        structure_pts = 40.0 if readable else 10.0
    else:
        has_core = bool(cv.summary.strip() and (cv.experience or cv.projects) and cv.skills)
        structure_pts = 40.0 if has_core else 25.0

    # 2. Cobertura de keywords dentro del propio documento (25 pts)
    if ats_report is not None and (
        ats_report.matched_keywords or ats_report.missing_keywords
    ):
        total_kw = len(ats_report.matched_keywords) + len(ats_report.missing_keywords)
        keyword_pts = 25.0 * (len(ats_report.matched_keywords) / total_kw)
    elif cv.ats_keywords_matched:
        norm_cv = _cv_text(cv)
        present = sum(
            1
            for kw in cv.ats_keywords_matched
            if _contains_term(norm_cv, _normalize(kw))
        )
        keyword_pts = 25.0 * (present / len(cv.ats_keywords_matched))
    else:
        keyword_pts = 15.0

    # 3. Hechos concretos y trazabilidad (20 pts)
    bullets = [
        *[bullet for role in cv.experience for bullet in role.bullet_texts],
        *[bullet for project in cv.projects for bullet in project.bullet_texts],
    ]
    if bullets:
        quantified = sum(1 for b in bullets if re.search(r"\d", b))
        facts_pts = 10.0 * (quantified / len(bullets))
        # Si ningún bullet tiene métricas, igual valoramos bullets con verbos concretos
        if quantified == 0:
            facts_pts = 6.0
    else:
        facts_pts = 0.0

    if traceability.cited_source_ids and traceability.total_entries:
        traced_entries = traceability.total_entries - len(traceability.untraced_items)
        trace_ratio = max(0.0, traced_entries / traceability.total_entries)
        if traceability.missing_source_ids:
            trace_ratio = max(0.0, trace_ratio - 0.5)
        trace_pts = 10.0 * trace_ratio
    else:
        trace_pts = 10.0 if not traceability.missing_source_ids else 0.0

    # 4. Base de fidelidad y claridad (15 pts)
    fidelity_pts = 15.0

    total = round(structure_pts + keyword_pts + facts_pts + trace_pts + fidelity_pts)
    return max(0, min(100, total))


def calibrate_document_ats_score(
    issues: list[AuditIssue],
    *,
    base_score: int,
    hard_ats_caps: list[tuple[str, int]] | None = None,
) -> tuple[int, bool, list[str]]:
    """Calibra `document_ats_score` (0-100), `passed` y `caps_applied` de forma determinística."""
    score = float(max(0, min(100, base_score)))

    warning_count = sum(1 for issue in issues if issue.severity == "warning")
    info_count = sum(1 for issue in issues if issue.severity == "info")
    score -= min(25, warning_count * 5)
    score -= min(5, info_count * 1)

    caps_applied: list[str] = []
    seen_caps: set[str] = set()

    def _apply_cap(label: str, cap_value: int) -> None:
        nonlocal score
        score = min(score, float(cap_value))
        if label not in seen_caps:
            seen_caps.add(label)
            caps_applied.append(label)

    for check_name, cap_value in hard_ats_caps or []:
        _apply_cap(f"ats_hard_failure:{check_name} (max {cap_value})", cap_value)

    category_caps: dict[AuditCategory, tuple[str, int]] = {
        "fabrication": ("critical_fabrication (max 40)", 40),
        "contradiction": ("critical_contradiction (max 40)", 40),
        "exaggeration": ("critical_exaggeration (max 45)", 45),
        "omission": ("critical_omission (max 55)", 55),
        "keyword_stuffing": ("critical_keyword_stuffing (max 55)", 55),
        "grammar_style": ("critical_grammar_style (max 50)", 50),
    }

    critical_issues = [issue for issue in issues if issue.severity == "critical"]
    for issue in critical_issues:
        if issue.category == "ats_structure":
            if not hard_ats_caps:
                _apply_cap("critical_ats_structure (max 45)", 45)
            continue
        cap_entry = category_caps.get(issue.category)
        if cap_entry is not None:
            _apply_cap(cap_entry[0], cap_entry[1])

    if len(critical_issues) >= 2:
        _apply_cap("multiple_critical_issues (max 30)", 30)

    final_score = max(0, min(100, round(score)))
    passed = not critical_issues and not bool(hard_ats_caps)
    return final_score, passed, caps_applied


def _merge_issues(
    deterministic_issues: list[AuditIssue],
    llm_issues: list[AuditIssue],
) -> list[AuditIssue]:
    merged: list[AuditIssue] = []
    seen: set[tuple[str, str, str, str]] = set()
    for issue in (*deterministic_issues, *llm_issues):
        key = (
            issue.severity,
            issue.category,
            _normalize(issue.location),
            _normalize(issue.explanation),
        )
        if key not in seen:
            seen.add(key)
            merged.append(issue)
    return merged


def _build_deterministic_summary_and_recs(
    score: int,
    passed: bool,
    issues: list[AuditIssue],
) -> tuple[str, list[str]]:
    critical_count = sum(1 for i in issues if i.severity == "critical")
    warning_count = sum(1 for i in issues if i.severity == "warning")
    if passed and warning_count == 0:
        summary = (
            f"Auditoría aprobada ({score}/100): el CV respeta la fidelidad al perfil, "
            "la trazabilidad y la estructura ATS sin hallazgos críticos."
        )
        recs = [
            "Mantener la correspondencia exacta entre los bullets generados y los source_ids del perfil."
        ]
    elif passed:
        summary = (
            f"Auditoría aprobada con observaciones ({score}/100): sin fallas críticas, "
            f"con {warning_count} advertencia(s) de calidad o ATS."
        )
        recs = [i.suggested_fix for i in issues if i.suggested_fix][:4]
    else:
        summary = (
            f"Auditoría rechazada ({score}/100): se detectaron {critical_count} hallazgo(s) "
            f"crítico(s) y {warning_count} advertencia(s) que comprometen la fidelidad o legibilidad ATS."
        )
        recs = [
            i.suggested_fix
            for i in issues
            if i.severity == "critical" and i.suggested_fix
        ][:4]
        if not recs:
            recs = [i.suggested_fix for i in issues if i.suggested_fix][:4]
    return summary, recs


def build_auditor_user_prompt(
    cv: TailoredCV,
    normalized: NormalizedProfile,
    traceability: TraceabilityReport,
    *,
    job_analysis: JobAnalysis | None = None,
    match_report: MatchReport | None = None,
    ats_report: AtsReport | None = None,
    pdf_text: str | None = None,
    job_description: str | None = None,
    schema: ResolvedSchema | None = None,
    deterministic_issues: list[AuditIssue] | None = None,
) -> str:
    """Construye el prompt estructurado de usuario para la Etapa 4 (CvAuditor)."""
    active_schema = schema or resolve_schema(
        job_analysis.recommended_schema if job_analysis is not None else "it"
    )
    ats_lines: list[str] = []
    if ats_report is not None:
        ats_lines.append(f"ats_report.passed: {ats_report.passed}")
        ats_lines.append(f"ats_report.score: {ats_report.score}")
        for check in ats_report.checks:
            mark = "OK" if check.passed else "FALLA"
            detail = f" ({check.detail})" if check.detail else ""
            ats_lines.append(f"- [{mark}] {check.name}{detail}")
        if ats_report.missing_keywords:
            ats_lines.append(
                "missing_keywords: " + ", ".join(ats_report.missing_keywords)
            )
    else:
        ats_lines.append("Sin AtsReport previo.")

    det_payload = [
        issue.model_dump(mode="json") for issue in (deterministic_issues or [])
    ]

    sections: list[str] = [
        "Auditá el siguiente CV generado contra el perfil normalizado, los requisitos del puesto y los chequeos ATS.",
        f"<esquema>\nid: {active_schema.id}\nnombre: {active_schema.name}\nsecciones: {', '.join(active_schema.sections)}\n</esquema>",
        f"<perfil_normalizado>\n{redact_profile_json_for_llm(normalized.profile)}\n</perfil_normalizado>",
        f"<cv_generado>\n{cv.model_dump_json(indent=2)}\n</cv_generado>",
        f"<trazabilidad>\n{traceability.model_dump_json(indent=2)}\n</trazabilidad>",
    ]
    if job_analysis is not None:
        sections.append(
            f"<job_analysis>\n{job_analysis.model_dump_json(indent=2)}\n</job_analysis>"
        )
    elif job_description and job_description.strip():
        sections.append(
            f"<descripcion_puesto>\n{job_description.strip()}\n</descripcion_puesto>"
        )
    if match_report is not None:
        sections.append(
            f"<match_report>\n{match_report.model_dump_json(indent=2)}\n</match_report>"
        )
    sections.append("<chequeos_ats>\n" + "\n".join(ats_lines) + "\n</chequeos_ats>")
    if pdf_text and pdf_text.strip():
        redacted_pdf = redact_text_pii(pdf_text.strip(), normalized.profile.personal)
        sections.append(
            f"<texto_pdf_extraido>\n{redacted_pdf}\n</texto_pdf_extraido>"
        )
    sections.append(
        "<hallazgos_deterministicos>\n"
        + json.dumps(det_payload, ensure_ascii=False, indent=2)
        + "\n</hallazgos_deterministicos>"
    )
    sections.append(
        f"Devolvé únicamente la evaluación estructurada usando la herramienta `{AUDITOR_TOOL_NAME}`."
    )
    return "\n\n".join(sections)


class CvAuditor:
    """Auditor híbrido (determinístico + LLM) de fidelidad, trazabilidad y calidad ATS."""

    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        client: LLMProvider | None = None,
        stage_overrides: Mapping[str, StageModelConfig] | None = None,
        cache: StageCache | None = None,
        use_cache: bool = True,
        use_llm: bool = True,
        max_attempts: int = 2,
        require_traceability: bool = False,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts debe ser al menos 1.")
        self.provider = provider
        self.model = model
        self.client = client
        self.stage_overrides = stage_overrides
        self.cache = cache
        self.use_cache = use_cache
        self.use_llm = use_llm
        self.max_attempts = max_attempts
        self.require_traceability = require_traceability

    def audit(
        self,
        cv: TailoredCV,
        profile: Profile | NormalizedProfile,
        job_analysis: JobAnalysis | None = None,
        *,
        match_report: MatchReport | None = None,
        traceability: TraceabilityReport | None = None,
        ats_report: AtsReport | None = None,
        pdf_text: str | None = None,
        job_description: str | None = None,
        schema: ResolvedSchema | None = None,
        client: LLMProvider | None = None,
        provider: str | None = None,
        model: str | None = None,
        stage_overrides: Mapping[str, StageModelConfig] | None = None,
        cache: StageCache | None = None,
        use_cache: bool | None = None,
        use_llm: bool | None = None,
        max_attempts: int | None = None,
        require_traceability: bool | None = None,
    ) -> StageResult[AuditReport]:
        """Ejecuta los chequeos determinísticos y la evaluación LLM calibrada."""
        started = time.perf_counter()
        normalized = _ensure_normalized_profile(profile)
        effective_traceability = traceability or build_traceability_report(cv, normalized)
        active_schema = schema or resolve_schema(
            job_analysis.recommended_schema
            if job_analysis is not None
            else (normalized.profile.default_schema or "it")
        )
        effective_keywords = (
            match_report.keyword_analysis if match_report is not None else None
        )
        effective_require_traceability = (
            self.require_traceability
            if require_traceability is None
            else require_traceability
        )

        det_issues: list[AuditIssue] = []
        det_issues.extend(
            _check_provenance_and_fabrication(
                cv,
                normalized,
                effective_traceability,
                schema=active_schema,
                keyword_analysis=effective_keywords,
                match_report=match_report,
                require_traceability=effective_require_traceability,
            )
        )
        det_issues.extend(_check_basic_skill_exaggerations(cv, normalized))
        det_issues.extend(_check_temporal_contradictions(cv, normalized))
        det_issues.extend(
            _check_relevant_omissions(
                cv,
                normalized,
                job_analysis,
                match_report,
                schema=active_schema,
            )
        )
        stuffing_ats_issues, hard_ats_caps = _check_stuffing_and_ats(
            cv,
            normalized,
            ats_report=ats_report,
            pdf_text=pdf_text,
            keyword_analysis=effective_keywords,
            match_report=match_report,
        )
        det_issues.extend(stuffing_ats_issues)
        det_issues.extend(_check_style_warnings(cv))
        det_issues = _merge_issues(det_issues, [])

        det_base = _deterministic_document_base_score(
            cv,
            effective_traceability,
            ats_report=ats_report,
            pdf_text=pdf_text,
        )

        effective_use_llm = self.use_llm if use_llm is None else use_llm
        effective_attempts = (
            self.max_attempts if max_attempts is None else max_attempts
        )
        if effective_attempts < 1:
            raise ValueError("max_attempts debe ser al menos 1.")

        active_overrides = (
            stage_overrides if stage_overrides is not None else self.stage_overrides
        )
        stage_provider, stage_model = resolve_stage_model(
            AUDITOR_STAGE,
            default_provider=provider if provider is not None else self.provider,
            default_model=model if model is not None else self.model,
            overrides=active_overrides,
        )

        effective_use_cache = self.use_cache if use_cache is None else use_cache
        effective_cache = cache if cache is not None else self.cache
        active_cache = effective_cache if effective_use_cache else None

        llm_output: _AuditLLMOutput | None = None
        llm_error: str | None = None
        used_cached = False
        attempts = 0
        metric_provider: str = stage_provider or "deterministic"
        metric_model: str = stage_model or "deterministic"

        if effective_use_llm:
            effective_client = client if client is not None else self.client
            active_client: LLMProvider | None = None
            if effective_client is None:
                try:
                    provider_name, model_name = resolve_provider(
                        stage_provider, stage_model
                    )
                    active_client = create_provider(provider_name)
                except ProviderError as exc:
                    llm_error = str(exc)
                    provider_name = "deterministic"
                    model_name = "deterministic"
            else:
                active_client = effective_client
                provider_name = (
                    stage_provider
                    or getattr(effective_client, "name", None)
                    or "custom"
                )
                model_name = (
                    stage_model
                    or os.environ.get("CV_MODEL")
                    or DEFAULT_MODELS.get(provider_name, "test-model")
                )

            metric_provider = provider_name
            metric_model = model_name

            if active_client is not None:
                cache_key: str | None = None
                if active_cache is not None:
                    ats_snapshot = (
                        {
                            "checks": [
                                {
                                    "name": c.name,
                                    "passed": c.passed,
                                    "detail": c.detail,
                                }
                                for c in ats_report.checks
                            ],
                            "matched_keywords": ats_report.matched_keywords,
                            "missing_keywords": ats_report.missing_keywords,
                            "gaps": ats_report.gaps,
                        }
                        if ats_report is not None
                        else None
                    )
                    cache_key = StageCache.make_key(
                        AUDITOR_STAGE,
                        AUDITOR_SCHEMA_VERSION,
                        {
                            "cv_hash": _sha256_json(cv.model_dump(mode="json")),
                            "profile_hash": _sha256_json(
                                normalized.profile.model_dump(mode="json")
                            ),
                            "traceability_hash": _sha256_json(
                                effective_traceability.model_dump(mode="json")
                            ),
                            "job_analysis_hash": (
                                _sha256_json(job_analysis.model_dump(mode="json"))
                                if job_analysis is not None
                                else None
                            ),
                            "match_report_hash": (
                                _sha256_json(match_report.model_dump(mode="json"))
                                if match_report is not None
                                else None
                            ),
                            "ats_snapshot": ats_snapshot,
                            "pdf_text": pdf_text,
                            "job_description": job_description,
                            "schema": active_schema.id,
                            "provider": provider_name,
                            "model": model_name,
                        },
                    )

                user_prompt = build_auditor_user_prompt(
                    cv,
                    normalized,
                    effective_traceability,
                    job_analysis=job_analysis,
                    match_report=match_report,
                    ats_report=ats_report,
                    pdf_text=pdf_text,
                    job_description=job_description,
                    schema=active_schema,
                    deterministic_issues=det_issues,
                )
                try:
                    llm_result = run_structured_stage(
                        AUDITOR_STAGE,
                        schema=_AuditLLMOutput,
                        system_prompt=AUDITOR_SYSTEM_PROMPT,
                        user_prompt=user_prompt,
                        client=active_client,
                        model=model_name,
                        tool_name=AUDITOR_TOOL_NAME,
                        tool_description="Envía el reporte estructurado de auditoría del CV.",
                        cache=active_cache,
                        cache_key=cache_key,
                        max_attempts=effective_attempts,
                    )
                except StageError as exc:
                    llm_error = str(exc)
                else:
                    llm_output = llm_result.data
                    used_cached = llm_result.metrics.cached
                    attempts = llm_result.metrics.attempts
                    metric_provider = llm_result.metrics.provider or provider_name
                    metric_model = llm_result.metrics.model or model_name

        if llm_output is not None:
            all_issues = _merge_issues(det_issues, llm_output.issues)
            if ats_report is not None:
                raw_base = round(0.65 * llm_output.rubric.total + 0.35 * det_base)
            else:
                raw_base = round(0.80 * llm_output.rubric.total + 0.20 * det_base)
            score, passed, caps_applied = calibrate_document_ats_score(
                all_issues,
                base_score=raw_base,
                hard_ats_caps=hard_ats_caps,
            )
            summary = llm_output.summary
            recommendations = list(llm_output.recommendations)
        else:
            all_issues = det_issues
            score, passed, caps_applied = calibrate_document_ats_score(
                all_issues,
                base_score=det_base,
                hard_ats_caps=hard_ats_caps,
            )
            summary, recommendations = _build_deterministic_summary_and_recs(
                score, passed, all_issues
            )

        report = AuditReport(
            evaluated=True,
            document_ats_score=score,
            passed=passed,
            issues=all_issues,
            summary=summary,
            recommendations=recommendations,
            provider=metric_provider,
            model=metric_model,
            cached=used_cached,
            error=llm_error,
            caps_applied=caps_applied,
        )

        elapsed_ms = int(round((time.perf_counter() - started) * 1000))
        return StageResult(
            data=report,
            metrics=StageMetrics(
                stage=AUDITOR_STAGE,
                provider=metric_provider,
                model=metric_model,
                elapsed_ms=elapsed_ms,
                cached=used_cached,
                attempts=attempts,
            ),
        )


def audit_cv(
    cv: TailoredCV,
    profile: Profile | NormalizedProfile,
    job_analysis: JobAnalysis | None = None,
    *,
    match_report: MatchReport | None = None,
    traceability: TraceabilityReport | None = None,
    ats_report: AtsReport | None = None,
    pdf_text: str | None = None,
    job_description: str | None = None,
    schema: ResolvedSchema | None = None,
    client: LLMProvider | None = None,
    provider: str | None = None,
    model: str | None = None,
    stage_overrides: Mapping[str, StageModelConfig] | None = None,
    cache: StageCache | None = None,
    use_cache: bool = True,
    use_llm: bool = True,
    max_attempts: int = 2,
    require_traceability: bool = False,
) -> StageResult[AuditReport]:
    """Ejecuta la Etapa 4 (CvAuditor) devolviendo el AuditReport calibrado."""
    auditor = CvAuditor(
        provider=provider,
        model=model,
        client=client,
        stage_overrides=stage_overrides,
        cache=cache,
        use_cache=use_cache,
        use_llm=use_llm,
        max_attempts=max_attempts,
        require_traceability=require_traceability,
    )
    return auditor.audit(
        cv,
        profile,
        job_analysis,
        match_report=match_report,
        traceability=traceability,
        ats_report=ats_report,
        pdf_text=pdf_text,
        job_description=job_description,
        schema=schema,
    )


__all__ = [
    "AUDITOR_SCHEMA_VERSION",
    "AUDITOR_STAGE",
    "AUDITOR_SYSTEM_PROMPT",
    "AUDITOR_TOOL_NAME",
    "MAX_AUTO_REPAIR_ATTEMPTS",
    "AuditCategory",
    "AuditFixRequest",
    "AuditIssue",
    "AuditReport",
    "AuditRubric",
    "AuditSeverity",
    "CvAuditor",
    "audit_cv",
    "build_audit_fix_request",
    "build_auditor_user_prompt",
    "calibrate_document_ats_score",
    "compute_resolved_issues",
]
