"""Juez ATS independiente (legado / en proceso de deprecación).

.. deprecated::
    Este módulo se mantiene únicamente por compatibilidad retroactiva.
    Para nuevas integraciones del pipeline multi-etapa usá
    `src.pipeline.auditor.CvAuditor` (`audit_cv`), que combina auditoría de
    fidelidad por `source_ids`, trazabilidad y calibración de `document_ats_score`.
    Usá `judgment_to_audit_report()` para adaptar un `AtsJudgment` existente a
    `AuditReport`.
"""

from __future__ import annotations

from collections.abc import Mapping
import os
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from src.ats import AtsReport
from src.cv_schemas import ResolvedSchema, resolve_schema
from src.privacy import redact_text_pii
from src.providers import (
    DEFAULT_MODELS,
    LLMProvider,
    ProviderError,
    ProviderOutputError,
    create_provider,
    resolve_provider,
)
from src.schema import Personal


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)


class RequirementCheck(_StrictModel):
    requirement: str = Field(
        description="Requisito concreto extraído de la descripción del puesto."
    )
    status: Literal["met", "partial", "missing"] = Field(
        description="met = cumplido claramente en el PDF, partial = parcial o implícito, missing = ausente."
    )
    evidence: str | None = Field(
        default=None,
        description="Evidencia breve tomada del texto del PDF (o null si falta).",
    )


class JudgeRubric(_StrictModel):
    must_have_score: int = Field(
        ge=0,
        le=40,
        description="Cobertura de requisitos excluyentes (0 a 40).",
    )
    experience_score: int = Field(
        ge=0,
        le=25,
        description="Encaje de experiencia, tareas, seniority y años (0 a 25).",
    )
    skills_keywords_score: int = Field(
        ge=0,
        le=20,
        description="Cobertura real de keywords, herramientas y equivalencia semántica (0 a 20).",
    )
    clarity_fit_score: int = Field(
        ge=0,
        le=15,
        description="Claridad, relevancia, orden y adecuación al rubro/esquema (0 a 15).",
    )


class JudgeLLMOutput(_StrictModel):
    rubric: JudgeRubric
    must_have: list[RequirementCheck] = Field(
        default_factory=list,
        max_length=8,
        description="Hasta 8 requisitos excluyentes u obligatorios del puesto.",
    )
    nice_to_have: list[RequirementCheck] = Field(
        default_factory=list,
        max_length=6,
        description="Hasta 6 requisitos deseables o valorados del puesto.",
    )
    matched_keywords: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Keywords reales del aviso que aparecen (o tienen equivalente directo) en el PDF.",
    )
    missing_keywords: list[str] = Field(
        default_factory=list,
        max_length=15,
        description="Keywords importantes del aviso que faltan en el PDF.",
    )
    summary: str = Field(
        description="Veredicto breve y directo en español (1-2 frases) sobre la probabilidad de pasar el filtro."
    )
    recommendations: list[str] = Field(
        default_factory=list,
        max_length=4,
        description="Entre 2 y 4 recomendaciones concretas y accionables en español.",
    )

    @model_validator(mode="before")
    @classmethod
    def _dedupe_and_truncate_lists(cls, data: Any) -> Any:
        if not isinstance(data, Mapping):
            return data
        normalized = dict(data)

        def _clean_str_list(values: Any, limit: int) -> Any:
            if not isinstance(values, list):
                return values
            seen: set[str] = set()
            result: list[str] = []
            for item in values:
                if not isinstance(item, str):
                    result.append(item)
                    if len(result) >= limit:
                        break
                    continue
                cleaned = item.strip()
                key = cleaned.casefold()
                if cleaned and key not in seen:
                    seen.add(key)
                    result.append(cleaned)
                    if len(result) >= limit:
                        break
            return result

        def _clean_req_list(values: Any, limit: int) -> Any:
            if not isinstance(values, list):
                return values
            seen: set[str] = set()
            result: list[Any] = []
            for item in values:
                req_text: str | None = None
                if isinstance(item, Mapping):
                    raw_req = item.get("requirement")
                    if isinstance(raw_req, str):
                        req_text = raw_req.strip().casefold()
                elif isinstance(item, RequirementCheck):
                    req_text = item.requirement.strip().casefold()
                if req_text:
                    if req_text in seen:
                        continue
                    seen.add(req_text)
                result.append(item)
                if len(result) >= limit:
                    break
            return result

        for field_name, limit in (
            ("matched_keywords", 20),
            ("missing_keywords", 15),
            ("recommendations", 4),
        ):
            if field_name in normalized:
                normalized[field_name] = _clean_str_list(normalized[field_name], limit)

        for field_name, limit in (
            ("must_have", 8),
            ("nice_to_have", 6),
        ):
            if field_name in normalized:
                normalized[field_name] = _clean_req_list(normalized[field_name], limit)

        return normalized


class AtsJudgment(_StrictModel):
    evaluated: bool = False
    score: int | None = None
    verdict: Literal["alto", "medio", "bajo"] | None = None
    rubric: JudgeRubric | None = None
    must_have: list[RequirementCheck] = Field(default_factory=list)
    nice_to_have: list[RequirementCheck] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    summary: str | None = None
    recommendations: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    error: str | None = None


JUDGE_SYSTEM_PROMPT = """Sos un juez ATS y recruiter senior independiente, estricto y objetivo.

Tu trabajo es evaluar la probabilidad REAL de que un CV (dado por el texto
extraído de su PDF final) pase el filtro ATS y la primera revisión de un
recruiter para una descripción de puesto específica.

Reglas estrictas:
- Evaluá ÚNICAMENTE lo que figura en <texto_pdf_extraido>. No asumas experiencia,
  herramientas, licencias ni niveles que no estén escritos allí.
- Sé honesto y calibrado: no infles el puntaje. Un CV al que le faltan
  requisitos excluyentes NO puede tener puntaje alto.
- Distinguí requisitos excluyentes (`must_have`) de deseables (`nice_to_have`).
- Reconocé equivalencias semánticas reales del rubro (por ejemplo, "zorra
  manual" cubre "manejo de traspaleta/zorra"; "frenteo" cubre "exhibición en
  góndola"), pero NO regales requisitos de nivel o certificación (por ejemplo,
  si piden "Inglés avanzado / B2+" y el PDF dice "Inglés A1" o "técnico",
  marcalo como `missing` o `partial`, nunca `met`).
- Adaptá el criterio de `clarity_fit_score` al esquema:
  - Si el esquema es `general` (comercio, logística, atención al cliente,
    administración, primer empleo), valorá tareas operativas concretas,
    disponibilidad y claridad; NO penalices la ausencia de métricas porcentuales
    o proyectos de software.
  - Si el esquema es `it`, valorá stack pertinente, proyectos y resultados
    técnicos verificables.
- Escribí `summary`, `evidence` y `recommendations` en español, de forma concisa
  y accionable.

Rúbrica (suma máxima 100):
- `must_have_score` (0-40): cobertura de requisitos excluyentes.
- `experience_score` (0-25): alineación de experiencia, tareas, años y seniority.
- `skills_keywords_score` (0-20): keywords reales del aviso y herramientas.
- `clarity_fit_score` (0-15): claridad, foco y adecuación al esquema/rubro.

Respondé exclusivamente con el objeto JSON solicitado."""


def _hard_ats_failure(ats_report: AtsReport | None) -> bool:
    if ats_report is None:
        return False
    for check in ats_report.checks:
        if not check.passed and (
            check.name.startswith("Texto extraíble")
            or check.name.startswith("Longitud")
        ):
            return True
    return False


def calibrate_judgment(
    output: JudgeLLMOutput,
    ats_report: AtsReport | None = None,
) -> tuple[int, Literal["alto", "medio", "bajo"]]:
    """Calcula el puntaje calibrado 0-100 aplicando topes por excluyentes y ATS duro."""
    rubric = output.rubric
    score = (
        rubric.must_have_score
        + rubric.experience_score
        + rubric.skills_keywords_score
        + rubric.clarity_fit_score
    )

    missing_must = sum(1 for item in output.must_have if item.status == "missing")
    if missing_must >= 2:
        score = min(score, 45)
    elif missing_must == 1:
        score = min(score, 65)

    if _hard_ats_failure(ats_report):
        score = min(score, 40)

    score = max(0, min(100, int(score)))
    if score >= 75:
        verdict: Literal["alto", "medio", "bajo"] = "alto"
    elif score >= 50:
        verdict = "medio"
    else:
        verdict = "bajo"
    return score, verdict


def build_judge_prompt(
    pdf_text: str,
    job_description: str,
    *,
    ats_report: AtsReport | None = None,
    schema: ResolvedSchema | None = None,
) -> str:
    active_schema = schema or resolve_schema("it")
    checks_lines: list[str] = []
    if ats_report is not None:
        for check in ats_report.checks:
            status = "OK" if check.passed else "FALLA"
            detail = f" ({check.detail})" if check.detail else ""
            checks_lines.append(f"- [{status}] {check.name}{detail}")
    checks_block = (
        "\n".join(checks_lines)
        if checks_lines
        else "- Sin reporte técnico previo."
    )

    return f"""Evaluá este CV contra la descripción del puesto.

<esquema>
id: {active_schema.id}
nombre: {active_schema.name}
secciones_activas: {", ".join(active_schema.sections)}
</esquema>

<chequeos_tecnicos_ats>
{checks_block}
</chequeos_tecnicos_ats>

<descripcion_puesto>
{job_description.strip()}
</descripcion_puesto>

<texto_pdf_extraido>
{pdf_text.strip()}
</texto_pdf_extraido>

Devolvé únicamente el JSON con tu evaluación independiente."""


def judge_cv(
    pdf_text: str,
    job_description: str,
    *,
    ats_report: AtsReport | None = None,
    schema: ResolvedSchema | None = None,
    provider: str | None = None,
    model: str | None = None,
    client: LLMProvider | None = None,
    personal: Personal | None = None,
) -> AtsJudgment:
    """Evalúa el PDF con un juez LLM independiente (deprecado: preferir `audit_cv`)."""
    if not pdf_text.strip():
        return AtsJudgment(
            evaluated=False,
            error="No se pudo extraer texto del PDF para evaluar con el juez ATS.",
        )

    effective_provider = provider or os.environ.get("CV_JUDGE_PROVIDER")
    effective_model = model or os.environ.get("CV_JUDGE_MODEL")

    active_client: LLMProvider
    if client is None:
        try:
            provider_name, model_name = resolve_provider(
                effective_provider,
                effective_model,
            )
            active_client = create_provider(provider_name)
        except ProviderError as exc:
            return AtsJudgment(evaluated=False, error=str(exc))
    else:
        active_client = client
        provider_name = effective_provider or getattr(client, "name", "custom")
        model_name = (
            effective_model
            or os.environ.get("CV_MODEL")
            or DEFAULT_MODELS.get(provider_name, "test-model")
        )

    safe_pdf_text = (
        redact_text_pii(pdf_text, personal) if personal is not None else pdf_text
    )
    user_prompt = build_judge_prompt(
        safe_pdf_text,
        job_description,
        ats_report=ats_report,
        schema=schema,
    )

    try:
        raw = active_client.generate(
            system_prompt=JUDGE_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            model=model_name,
            schema=JudgeLLMOutput,
        )
        parsed = JudgeLLMOutput.model_validate(raw)
    except (ProviderError, ProviderOutputError, ValidationError, ValueError) as exc:
        return AtsJudgment(
            evaluated=False,
            provider=provider_name,
            model=model_name,
            error=f"No se pudo completar la evaluación del juez ATS: {exc}",
        )

    score, verdict = calibrate_judgment(parsed, ats_report)
    return AtsJudgment(
        evaluated=True,
        score=score,
        verdict=verdict,
        rubric=parsed.rubric,
        must_have=parsed.must_have,
        nice_to_have=parsed.nice_to_have,
        matched_keywords=parsed.matched_keywords,
        missing_keywords=parsed.missing_keywords,
        summary=parsed.summary.strip(),
        recommendations=[
            item.strip() for item in parsed.recommendations if item.strip()
        ],
        provider=provider_name,
        model=model_name,
    )


def judgment_to_audit_report(
    judgment: AtsJudgment,
    *,
    ats_report: AtsReport | None = None,
) -> "AuditReport":
    """Convierte un `AtsJudgment` legado en un `AuditReport` de Etapa 4 (compatibilidad)."""
    from src.pipeline.auditor import AuditIssue, AuditReport

    issues: list[AuditIssue] = []
    caps_applied: list[str] = []

    missing_must = 0
    for req in judgment.must_have:
        if req.status == "missing":
            missing_must += 1
            issues.append(
                AuditIssue(
                    severity="critical",
                    category="omission",
                    location="must_have",
                    explanation=f"Requisito excluyente faltante: {req.requirement}",
                    suggested_fix=(
                        "Incluir evidencia verificable del perfil si existe, o mantenerlo en gaps."
                    ),
                )
            )
        elif req.status == "partial":
            issues.append(
                AuditIssue(
                    severity="warning",
                    category="omission",
                    location="must_have",
                    explanation=f"Requisito excluyente cubierto parcialmente: {req.requirement}",
                    suggested_fix="Reforzar con evidencia concreta respaldada por el perfil si corresponde.",
                )
            )

    for req in judgment.nice_to_have:
        if req.status == "missing":
            issues.append(
                AuditIssue(
                    severity="info",
                    category="omission",
                    location="nice_to_have",
                    explanation=f"Requisito deseable ausente: {req.requirement}",
                    suggested_fix="Agregarlo únicamente si existe respaldo real en el perfil.",
                )
            )

    if missing_must >= 2:
        caps_applied.append("judge_missing_must_have_2+ (max 45)")
    elif missing_must == 1:
        caps_applied.append("judge_missing_must_have_1 (max 65)")

    hard_ats_failed = _hard_ats_failure(ats_report)
    if ats_report is not None:
        for check in ats_report.checks:
            if check.passed:
                continue
            detail = f" ({check.detail})" if check.detail else ""
            is_hard = (
                check.name.startswith("Texto extraíble")
                or check.name.startswith("Longitud")
            )
            issues.append(
                AuditIssue(
                    severity="critical" if is_hard else "warning",
                    category="ats_structure",
                    location=f"ats:{check.name}",
                    explanation=f"Check ATS fallido '{check.name}'{detail}.",
                    suggested_fix=f"Corregir '{check.name}' en el documento generado.",
                )
            )
    if hard_ats_failed:
        caps_applied.append("ats_hard_failure (max 40)")

    score = judgment.score if judgment.score is not None else 0
    score = max(0, min(100, int(score)))
    has_critical = any(issue.severity == "critical" for issue in issues)
    passed = bool(judgment.evaluated and not has_critical and not hard_ats_failed)

    return AuditReport(
        evaluated=judgment.evaluated,
        document_ats_score=score,
        passed=passed,
        issues=issues,
        summary=judgment.summary or (judgment.error or ""),
        recommendations=list(judgment.recommendations),
        provider=judgment.provider,
        model=judgment.model,
        cached=False,
        error=judgment.error,
        caps_applied=caps_applied,
    )
