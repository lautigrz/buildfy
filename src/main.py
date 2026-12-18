"""CLI: adapta el perfil a un puesto, renderiza el PDF y verifica el ATS."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.ats import AtsError, AtsReport, extract_text, verify_ats
from src.company import research_company
from src.cv_schemas import (
    DEFAULT_SCHEMA_ID,
    SCHEMA_IDS,
    SCHEMA_PRESETS,
    SECTION_UI_LABELS,
    ResolvedSchema,
    parse_sections_arg,
    resolve_schema,
)
from src.doctor import format_doctor_report, run_doctor
from src.env import load_dotenv_if_present
from src.feedback import build_feedback
from src.judge import AtsJudgment, judge_cv
from src.pipeline.auditor import (
    MAX_AUTO_REPAIR_ATTEMPTS,
    AuditFixRequest,
    AuditIssue,
    AuditReport,
    audit_cv,
    build_audit_fix_request,
    compute_resolved_issues,
)
from src.pipeline.base import StageError, StageResult
from src.pipeline.cache import StageCache
from src.pipeline.generator import (
    GeneratorError,
    build_traceability_report,
    generate_cv,
)
from src.pipeline.job_analyzer import JobAnalysis, analyze_job
from src.pipeline.matcher import MatchReport, match_profile_to_job
from src.profiles import ProfileStoreError, resolve_profile
from src.providers import DEFAULT_MODELS, PROVIDER_NAMES, ProviderError, resolve_provider
from src.render import RenderError, render_cv_single_page
from src.rerender import (
    RerenderError,
    collect_profile_warnings,
    new_warnings,
    parse_edited_cv,
)
from src.schema import CompanyBrief, Profile, TailoredCV, TraceabilityReport
from src.tailor import TailorError, filter_keywords_to_cv, tailor_cv
from src.templates import DEFAULT_TEMPLATE_ID, TEMPLATES, resolve_template

_DEFAULT_TAILOR_CV = tailor_cv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = PROJECT_ROOT / "templates" / "cv.typ"
TEMPLATE_IDS: tuple[str, ...] = tuple(entry.id for entry in TEMPLATES)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="buildfy",
        description="Genera un CV optimizado para ATS a partir de un perfil y un puesto.",
        epilog=(
            "Subcomando de migración: `python -m src.main profile-upgrade <archivo>` "
            "actualiza perfiles v1 a v2."
        ),
    )
    parser.add_argument(
        "--job",
        required=False,
        default=None,
        type=Path,
        help="Archivo .txt con la descripción del puesto.",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Verifica el estado del entorno, dependencias, proveedores y perfiles.",
    )
    parser.add_argument(
        "--out",
        required=False,
        default=None,
        type=Path,
        help="Ruta del PDF de salida (obligatorio salvo con --analyze-only).",
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Ejecuta únicamente análisis del puesto y compatibilidad sin generar PDF.",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help=(
            "Perfil JSON de origen: ruta o id (default: data/profile.json; si "
            "no existe, el primer perfil de data/profiles)."
        ),
    )
    parser.add_argument(
        "--template",
        type=str,
        default=None,
        help=(
            f"Plantilla Typst: ID ({', '.join(TEMPLATE_IDS)}) o ruta a un archivo .typ "
            f"(default: {DEFAULT_TEMPLATE_ID})."
        ),
    )
    parser.add_argument(
        "--lang",
        choices=("es", "en"),
        default=None,
        help="Fuerza el idioma del CV en lugar de detectarlo.",
    )
    parser.add_argument(
        "--schema",
        choices=SCHEMA_IDS,
        default=DEFAULT_SCHEMA_ID,
        help=(
            f"Esquema de CV a utilizar: {', '.join(SCHEMA_IDS)} "
            f"(default: {DEFAULT_SCHEMA_ID})."
        ),
    )
    parser.add_argument(
        "--sections",
        default=None,
        help=(
            "Lista separada por comas de secciones a incluir "
            "(ej: summary,experience,skills,education). Sobrescribe el preset."
        ),
    )
    parser.add_argument(
        "--tech-links",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Muestra u oculta links técnicos (GitHub/Portfolio) en el encabezado. "
            "Por defecto usa el valor del esquema."
        ),
    )
    parser.add_argument(
        "--company",
        default=None,
        help="Nombre de la empresa para personalizar el resumen.",
    )
    parser.add_argument(
        "--company-url",
        default=None,
        help="URL del sitio de la empresa para investigarla antes de generar.",
    )
    parser.add_argument(
        "--keep-json",
        action="store_true",
        help="Guarda el JSON intermedio junto al PDF.",
    )
    parser.add_argument(
        "--provider",
        choices=PROVIDER_NAMES,
        default=None,
        help=(
            "Proveedor del LLM: anthropic, gemini, openai, deepseek, "
            "openrouter u ollama. "
            "Default: variable CV_PROVIDER o autodetección."
        ),
    )
    parser.add_argument(
        "--model",
        default=None,
        help=(
            "Modelo del LLM. Default: variable CV_MODEL o el modelo por defecto "
            "del proveedor."
        ),
    )
    parser.add_argument(
        "--analysis-provider",
        choices=PROVIDER_NAMES,
        default=None,
        help=(
            "Proveedor del LLM para análisis del puesto y matching "
            "(default: CV_ANALYSIS_PROVIDER o --provider)."
        ),
    )
    parser.add_argument(
        "--analysis-model",
        default=None,
        help=(
            "Modelo del LLM para análisis del puesto y matching "
            "(default: CV_ANALYSIS_MODEL o --model)."
        ),
    )
    parser.add_argument(
        "--progress",
        action="store_true",
        help="Emite eventos de progreso en stderr para integraciones.",
    )
    parser.add_argument(
        "--result-json",
        type=Path,
        default=None,
        help="Escribe un JSON con el resultado, keywords, gaps y checks ATS.",
    )
    parser.add_argument(
        "--judge",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Evalúa el PDF final con la auditoría y el juez ATS independiente (LLM). "
            "Usá --no-judge para omitirlos."
        ),
    )
    parser.add_argument(
        "--audit",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Alias de --judge/--no-judge para activar u omitir la auditoría post-generación "
            "(--no-audit)."
        ),
    )
    parser.add_argument(
        "--auto-repair",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Ejecuta hasta 1 reintento automático de corrección si la auditoría detecta "
            "hallazgos críticos corregibles. Usá --no-auto-repair para omitirlo."
        ),
    )
    parser.add_argument(
        "--judge-provider",
        choices=PROVIDER_NAMES,
        default=None,
        help="Proveedor del LLM para el juez ATS (default: mismo que --provider o CV_JUDGE_PROVIDER).",
    )
    parser.add_argument(
        "--judge-model",
        default=None,
        help="Modelo del LLM para el juez ATS (default: mismo que --model o CV_JUDGE_MODEL).",
    )
    return parser


def _load_profile(path: Path) -> Profile:
    if not path.is_file():
        raise FileNotFoundError(f"No existe el perfil: {path}")
    content = path.read_text(encoding="utf-8")
    try:
        return Profile.model_validate_json(content)
    except ValidationError as exc:
        raise ValueError(f"El perfil no cumple el schema:\n{exc}") from exc


def _load_job(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"No existe la descripción del puesto: {path}")
    content = path.read_text(encoding="utf-8")
    if not content.strip():
        raise ValueError(f"La descripción del puesto está vacía: {path}")
    return content


def build_payload(
    profile: Profile,
    cv: TailoredCV,
    schema: ResolvedSchema | None = None,
) -> dict[str, Any]:
    """Datos que consume la plantilla: contacto del perfil + CV adaptado."""
    payload: dict[str, Any] = {
        "personal": profile.personal.model_dump(),
        **cv.model_dump(),
    }
    if schema is not None:
        payload["schema"] = schema.to_template_dict(cv.lang)
    return payload


def _save_json(data: dict[str, Any], out_path: Path) -> Path:
    json_path = out_path.with_suffix(".json")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return json_path


def _emit_progress(
    enabled: bool,
    stage: str,
    message: str,
    *,
    cached: bool | None = None,
    duration_ms: int | None = None,
    status: str | None = None,
) -> None:
    if not enabled:
        return
    data: dict[str, Any] = {"stage": stage, "message": message}
    if cached is not None:
        data["cached"] = cached
    if duration_ms is not None:
        data["duration_ms"] = duration_ms
    if status is not None:
        data["status"] = status
    payload = json.dumps(data, ensure_ascii=False)
    print(f"@@PROGRESS {payload}", file=sys.stderr, flush=True)


def _run_job_analysis(
    job_description: str,
    *,
    provider: str | None,
    model: str | None,
    progress: bool,
    cache: StageCache | None = None,
    fatal: bool = False,
) -> JobAnalysis | None:
    """Ejecuta la Etapa 1 (JobAnalyzer) y emite su progreso."""
    _emit_progress(
        progress,
        "analyzing_job",
        "Analizando requisitos y esquema del puesto",
        status="active",
    )
    active_cache = cache if cache is not None else StageCache()
    try:
        analysis_result = analyze_job(
            job_description,
            provider=provider,
            model=model,
            cache=active_cache,
        )
    except (StageError, ProviderError, ValidationError, ValueError):
        _emit_progress(
            progress,
            "analyzing_job",
            (
                "No se pudo analizar la descripción del puesto"
                if fatal
                else "No se pudo completar el análisis previo; continuando generación"
            ),
            status="error",
        )
        if fatal:
            raise
        return None

    if isinstance(analysis_result, JobAnalysis):
        job_analysis = analysis_result
        cached = False
        elapsed_ms: int | None = None
    else:
        job_analysis = analysis_result.data
        cached = analysis_result.metrics.cached
        elapsed_ms = analysis_result.metrics.elapsed_ms

    message = (
        f"Análisis del puesto en caché ({job_analysis.role_title})"
        if cached
        else f"Puesto analizado: {job_analysis.role_title}"
    )
    _emit_progress(
        progress,
        "analyzing_job",
        message,
        cached=cached,
        duration_ms=elapsed_ms,
        status="cached" if cached else "completed",
    )
    return job_analysis


def _run_profile_match(
    job_analysis: JobAnalysis,
    profile: Profile,
    *,
    provider: str | None,
    model: str | None,
    progress: bool,
    cache: StageCache | None = None,
    fatal: bool = False,
) -> MatchReport | None:
    """Ejecuta la Etapa 2 (ProfileMatcher) y emite su progreso."""
    _emit_progress(
        progress,
        "matching",
        "Evaluando compatibilidad entre el perfil y el puesto",
        status="active",
    )
    active_cache = cache if cache is not None else StageCache()
    try:
        match_result = match_profile_to_job(
            job_analysis,
            profile,
            provider=provider,
            model=model,
            cache=active_cache,
        )
    except (StageError, ProviderError, ValidationError, ValueError):
        _emit_progress(
            progress,
            "matching",
            (
                "No se pudo evaluar la compatibilidad con el puesto"
                if fatal
                else "No se pudo evaluar el encaje previo; continuando generación"
            ),
            status="error",
        )
        if fatal:
            raise
        return None

    if isinstance(match_result, MatchReport):
        match_report = match_result
        cached = False
        elapsed_ms: int | None = None
    else:
        match_report = match_result.data
        cached = match_result.metrics.cached
        elapsed_ms = match_result.metrics.elapsed_ms

    message = (
        f"Compatibilidad en caché ({match_report.profile_fit_score}/100 · {match_report.fit_verdict})"
        if cached
        else f"Compatibilidad evaluada: {match_report.profile_fit_score}/100 ({match_report.fit_verdict})"
    )
    _emit_progress(
        progress,
        "matching",
        message,
        cached=cached,
        duration_ms=elapsed_ms,
        status="cached" if cached else "completed",
    )
    return match_report


def _build_schema_suggestion(
    job_analysis: JobAnalysis,
    profile: Profile,
) -> dict[str, Any]:
    """Sugiere el esquema y las secciones más adecuadas según el puesto y perfil."""
    preset = SCHEMA_PRESETS[job_analysis.recommended_schema]
    has_skills = bool(
        profile.skill_entries
        or any(
            getattr(profile.skills, attr, None)
            for attr in ("languages", "frameworks", "cloud", "databases", "tools")
        )
    )
    has_content = {
        "summary": bool(profile.summary_base.strip()),
        "experience": bool(profile.experience),
        "projects": bool(profile.projects),
        "skills": has_skills,
        "education": bool(profile.education),
        "certifications": bool(profile.certifications),
        "languages": bool(profile.languages),
        "references": bool(profile.references),
    }
    suggested_sections = [
        sec for sec in preset.default_sections if has_content.get(sec, True)
    ] or list(preset.default_sections)
    area_or_lang = job_analysis.work_area.strip() or job_analysis.recommended_schema.upper()
    return {
        "schema_id": preset.id,
        "schema_name": preset.name,
        "sections": suggested_sections,
        "include_tech_links": preset.include_tech_links,
        "include_availability": preset.include_availability,
        "reason": f"Esquema '{preset.name}' recomendado para '{job_analysis.role_title}' ({area_or_lang}).",
    }


def _write_analyze_result(
    path: Path,
    profile: Profile,
    job_analysis: JobAnalysis,
    match_report: MatchReport,
    schema_suggestion: dict[str, Any],
) -> None:
    result = {
        "mode": "analyze_only",
        "candidate_name": profile.personal.name,
        "lang": job_analysis.detected_lang,
        "job_analysis": job_analysis.model_dump(mode="json"),
        "match_report": match_report.model_dump(mode="json"),
        "schema_suggestion": schema_suggestion,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _print_analyze_result(
    profile: Profile,
    job_analysis: JobAnalysis,
    match_report: MatchReport,
    schema_suggestion: dict[str, Any],
) -> None:
    status_labels = {
        "direct": "DIRECTO",
        "equivalent": "EQUIVALENTE",
        "partial": "PARCIAL",
        "related_non_equivalent": "RELACIONADO (NO EQUIV.)",
        "missing": "FALTANTE",
    }
    print(f"Pre-análisis para: {profile.personal.name}")
    print(
        f"Puesto: {job_analysis.role_title} · {job_analysis.work_area} "
        f"({job_analysis.seniority}, idioma {job_analysis.detected_lang.upper()})"
    )
    print(
        f"Compatibilidad: {match_report.profile_fit_score}/100 "
        f"(veredicto: {match_report.fit_verdict.upper()})"
    )
    bd = match_report.breakdown
    print(
        "Desglose: "
        f"excluyentes {round(bd.must_have_ratio * 100)}% · "
        f"deseables {round(bd.nice_to_have_ratio * 100)}% · "
        f"keywords {round(bd.keyword_coverage_ratio * 100)}%"
    )
    print()
    print(f"Requisitos ({len(match_report.requirement_matches)}):")
    for req in match_report.requirement_matches:
        tag = status_labels.get(req.status, req.status.upper())
        prio = "Excluyente" if req.priority == "must_have" else "Deseable"
        print(f"  [{tag}] ({prio}) {req.requirement_text}")

    ka = match_report.keyword_analysis
    print()
    print("Keywords:")
    print(f"  Exactas ({len(ka.exact)}): {', '.join(ka.exact) or '-'}")
    print(f"  Equivalentes ({len(ka.equivalent)}): {', '.join(ka.equivalent) or '-'}")
    print(f"  Semánticas ({len(ka.semantic)}): {', '.join(ka.semantic) or '-'}")
    print(f"  Faltantes ({len(ka.missing)}): {', '.join(ka.missing) or '-'}")

    section_labels = [
        SECTION_UI_LABELS.get(sec, sec) for sec in schema_suggestion["sections"]
    ]
    print()
    print(
        f"Esquema sugerido: {schema_suggestion['schema_name']} "
        f"[{', '.join(section_labels)}]"
    )


def _build_traceability(
    cv: TailoredCV,
    profile: Profile,
) -> TraceabilityReport | None:
    """Construye el TraceabilityReport de forma segura sin romper mocks existentes."""
    try:
        return build_traceability_report(cv, profile)
    except (ValidationError, ValueError, TypeError, AttributeError):
        return None


def _safe_extract_text(pdf_path: Path) -> str | None:
    try:
        return extract_text(pdf_path)
    except (AtsError, OSError):
        return None


def _format_tailor_error(
    exc: TailorError | GeneratorError,
    *,
    provider: str | None = None,
    model: str | None = None,
) -> str:
    try:
        resolved_provider, resolved_model = resolve_provider(provider, model)
    except Exception:
        resolved_provider = provider
        resolved_model = model or (
            DEFAULT_MODELS.get(resolved_provider) if resolved_provider else None
        )
    if resolved_provider and resolved_model:
        model_label = f"{resolved_provider}/{resolved_model}"
    elif resolved_model or resolved_provider:
        model_label = resolved_model or resolved_provider or "seleccionado"
    else:
        model_label = "seleccionado"
    return (
        f"El modelo seleccionado ({model_label}) no cumplió las reglas de contenido "
        "y veracidad tras reintentar la generación.\n"
        "Sugerencia: volvé a intentar la generación o probá con otro modelo.\n\n"
        f"Detalle técnico: {exc}"
    )


def _generate_render_and_verify(
    *,
    job_description: str,
    profile: Profile,
    out_path: Path,
    template_path: Path,
    schema: ResolvedSchema,
    company: CompanyBrief | None,
    tailor_kwargs: dict[str, Any],
    keep_json: bool,
    progress: bool,
    fix_request: AuditFixRequest | None = None,
    job_analysis: JobAnalysis | None = None,
    match_report: MatchReport | None = None,
    cache: StageCache | None = None,
) -> tuple[TailoredCV, Path | None, dict[str, Any], TraceabilityReport | None, AtsReport]:
    is_repair = fix_request is not None
    _emit_progress(
        progress,
        "llm",
        (
            "Regenerando el CV para corregir hallazgos de auditoría"
            if is_repair
            else "Generando el CV con el modelo configurado"
        ),
        status="active",
        cached=False if is_repair else None,
    )
    use_generator = (
        tailor_cv is _DEFAULT_TAILOR_CV
        and job_analysis is not None
        and match_report is not None
    )
    if use_generator:
        assert job_analysis is not None and match_report is not None
        gen_result = generate_cv(
            job_analysis,
            match_report,
            profile,
            job_description=job_description,
            lang=tailor_kwargs.get("lang"),
            company=company,
            schema=schema,
            fix_request=fix_request,
            provider=tailor_kwargs.get("provider"),
            model=tailor_kwargs.get("model"),
            cache=cache,
        )
        cv = gen_result.data.cv
    else:
        call_kwargs = (
            {**tailor_kwargs, "fix_request": fix_request}
            if is_repair
            else tailor_kwargs
        )
        cv = tailor_cv(job_description, profile, **call_kwargs)
    payload = build_payload(profile, cv, schema=schema)

    _emit_progress(
        progress,
        "rendering",
        (
            "Recomponiendo el PDF en una página con Typst"
            if is_repair
            else "Componiendo el PDF en una página con Typst"
        ),
        status="active",
        cached=False if is_repair else None,
    )
    fit = render_cv_single_page(payload, out_path, template_path)
    rendered_cv = TailoredCV.model_validate(
        {
            key: value
            for key, value in fit.data.items()
            if key not in {"personal", "layout", "schema"}
        },
        context={"enabled_sections": set(schema.sections)},
    )
    filter_keywords_to_cv(rendered_cv)
    fit.data["ats_keywords_matched"] = rendered_cv.ats_keywords_matched
    json_path = _save_json(fit.data, out_path) if keep_json else None
    feedback = build_feedback(
        profile,
        rendered_cv,
        job_description,
        company=company,
        schema=schema,
    )
    traceability = _build_traceability(rendered_cv, profile)

    _emit_progress(
        progress,
        "ats",
        (
            "Re-verificando texto, secciones y keywords"
            if is_repair
            else "Verificando texto, secciones y keywords"
        ),
        status="active",
        cached=False if is_repair else None,
    )
    report = verify_ats(
        out_path,
        profile.personal,
        rendered_cv,
        profile=profile,
        job_description=job_description,
        schema=schema,
    )
    return rendered_cv, json_path, feedback, traceability, report


def _run_audit_step(
    rendered_cv: TailoredCV,
    profile: Profile,
    *,
    job_analysis: JobAnalysis | None,
    match_report: MatchReport | None,
    traceability: TraceabilityReport | None,
    report: AtsReport,
    out_path: Path,
    job_description: str,
    schema: ResolvedSchema,
    provider: str | None,
    model: str | None,
    cache: StageCache,
    pdf_text: str | None = None,
) -> tuple[AuditReport, bool, int | None]:
    audit_result = audit_cv(
        rendered_cv,
        profile,
        job_analysis,
        match_report=match_report,
        traceability=traceability,
        ats_report=report,
        pdf_text=pdf_text if pdf_text is not None else _safe_extract_text(out_path),
        job_description=job_description,
        schema=schema,
        provider=provider,
        model=model,
        cache=cache,
    )
    if isinstance(audit_result, StageResult):
        return (
            audit_result.data,
            audit_result.metrics.cached,
            audit_result.metrics.elapsed_ms,
        )
    return audit_result, bool(getattr(audit_result, "cached", False)), None


def _write_result(
    path: Path,
    out_path: Path,
    json_path: Path | None,
    profile: Profile,
    cv: TailoredCV,
    report: AtsReport,
    feedback: dict[str, Any],
    company: CompanyBrief | None,
    schema: ResolvedSchema | None = None,
    judgment: AtsJudgment | None = None,
    job_analysis: JobAnalysis | None = None,
    match_report: MatchReport | None = None,
    traceability: TraceabilityReport | None = None,
    audit_report: AuditReport | None = None,
    auto_repaired: bool = False,
    auto_repair_attempts: int = 0,
    resolved_issues: Sequence[AuditIssue] = (),
    manual_edit: dict[str, Any] | None = None,
    template_id: str | None = None,
) -> None:
    primary_score = (
        judgment.score
        if judgment is not None and judgment.evaluated and judgment.score is not None
        else report.score
    )
    resolved_traceability = (
        traceability if traceability is not None else _build_traceability(cv, profile)
    )
    result = {
        "pdf_path": str(out_path.resolve()),
        "json_path": str(json_path.resolve()) if json_path is not None else None,
        "candidate_name": profile.personal.name,
        "lang": cv.lang,
        "template": template_id,
        "cv": cv.model_dump(mode="json"),
        "manual_edit": manual_edit,
        "schema": schema.to_result_dict() if schema is not None else None,
        "company": company.model_dump() if company is not None else None,
        "job_analysis": (
            job_analysis.model_dump(mode="json") if job_analysis is not None else None
        ),
        "match_report": (
            match_report.model_dump(mode="json") if match_report is not None else None
        ),
        "traceability": (
            resolved_traceability.model_dump(mode="json")
            if resolved_traceability is not None
            else None
        ),
        "audit": (
            audit_report.model_dump(mode="json")
            if audit_report is not None
            else None
        ),
        "auto_repaired": auto_repaired,
        "auto_repair_attempts": auto_repair_attempts,
        "resolved_issues": [
            issue.model_dump(mode="json") for issue in resolved_issues
        ],
        "keywords": report.matched_keywords,
        "missing_keywords": report.missing_keywords,
        "gaps": cv.gaps,
        "feedback": feedback,
        "ats_passed": report.passed,
        "ats_score": primary_score,
        "technical_score": report.score,
        "judge": judgment.model_dump() if judgment is not None else None,
        "score_components": [
            {
                "name": component.name,
                "weight": component.weight,
                "ratio": round(component.ratio, 4),
                "points": round(component.points, 1),
                "detail": component.detail,
            }
            for component in report.components
        ],
        "checks": [
            {"name": check.name, "passed": check.passed, "detail": check.detail}
            for check in report.checks
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _print_result(
    out_path: Path,
    cv: TailoredCV,
    report: AtsReport,
    json_path: Path | None,
    judgment: AtsJudgment | None = None,
    audit_report: AuditReport | None = None,
    auto_repaired: bool = False,
    auto_repair_attempts: int = 0,
    resolved_issues: Sequence[AuditIssue] = (),
) -> None:
    print(f"PDF generado: {out_path.resolve()}")
    if json_path is not None:
        print(f"JSON intermedio: {json_path.resolve()}")

    keywords = ", ".join(report.matched_keywords) if report.matched_keywords else "-"
    print(f"Keywords cubiertas ({len(report.matched_keywords)}): {keywords}")

    if cv.gaps:
        print(f"Gaps detectados ({len(cv.gaps)}):")
        for gap in cv.gaps:
            print(f"  - {gap}")
    else:
        print("Gaps detectados: ninguno")

    print()
    print(report.summary())
    if audit_report is not None and audit_report.evaluated:
        status_label = "APROBADA" if audit_report.passed else "CON HALLAZGOS"
        print(
            f"Auditoría de calidad CV: {audit_report.document_ats_score}/100 ({status_label})"
        )
        if auto_repair_attempts > 0:
            if auto_repaired:
                print(
                    f"Autocorrección post-auditoría: {len(resolved_issues)} hallazgo(s) "
                    f"crítico(s) resuelto(s) en {auto_repair_attempts} reintento."
                )
            else:
                print(
                    "Autocorrección post-auditoría: se ejecutó 1 reintento, pero "
                    "persisten hallazgos críticos."
                )
    if judgment is not None:
        print()
        if judgment.evaluated and judgment.score is not None:
            print(
                f"Juez ATS independiente: {judgment.score}/100 "
                f"(probabilidad: {judgment.verdict})"
            )
            if judgment.summary:
                print(f"  Veredicto: {judgment.summary}")
            if judgment.recommendations:
                print("  Recomendaciones:")
                for rec in judgment.recommendations:
                    print(f"    - {rec}")
        elif judgment.error:
            print(f"Juez ATS independiente: no disponible ({judgment.error})")


def _execute_doctor(result_json: Path | None = None) -> int:
    report = run_doctor()
    if result_json is not None:
        result_json.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(report, ensure_ascii=False, indent=2)
        result_json.write_text(payload, encoding="utf-8")
        print(payload)
    else:
        print(format_doctor_report(report))
    return 0 if report["ok"] else 1


def _run_doctor_command(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="buildfy doctor",
        description="Verifica el estado del entorno, dependencias, proveedores y perfiles.",
    )
    parser.add_argument(
        "--result-json",
        type=Path,
        default=None,
        help="Ruta para guardar el reporte JSON del diagnóstico.",
    )
    args = parser.parse_args(list(argv))
    return _execute_doctor(args.result_json)


def _build_rerender_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="buildfy rerender",
        description="Recompila un CV editado manualmente en PDF sin volver a llamar al LLM.",
    )
    parser.add_argument(
        "--cv",
        required=True,
        type=Path,
        help="Archivo JSON con el TailoredCV editado.",
    )
    parser.add_argument(
        "--job",
        required=True,
        type=Path,
        help="Archivo .txt con la descripción del puesto.",
    )
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="Ruta del PDF de salida.",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help=(
            "Perfil JSON de origen: ruta o id (default: data/profile.json; si "
            "no existe, el primer perfil de data/profiles)."
        ),
    )
    parser.add_argument(
        "--template",
        type=str,
        default=None,
        help=(
            f"Plantilla Typst: ID ({', '.join(TEMPLATE_IDS)}) o ruta a un archivo .typ "
            f"(default: {DEFAULT_TEMPLATE_ID})."
        ),
    )
    parser.add_argument(
        "--schema",
        choices=SCHEMA_IDS,
        default=DEFAULT_SCHEMA_ID,
        help=(
            f"Esquema de CV a utilizar: {', '.join(SCHEMA_IDS)} "
            f"(default: {DEFAULT_SCHEMA_ID})."
        ),
    )
    parser.add_argument(
        "--sections",
        default=None,
        help=(
            "Lista separada por comas de secciones a incluir "
            "(ej: summary,experience,skills,education). Sobrescribe el preset."
        ),
    )
    parser.add_argument(
        "--tech-links",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "Muestra u oculta links técnicos (GitHub/Portfolio) en el encabezado. "
            "Por defecto usa el valor del esquema."
        ),
    )
    parser.add_argument(
        "--company-json",
        type=Path,
        default=None,
        help="Archivo JSON opcional con el resumen investigado de la empresa.",
    )
    parser.add_argument(
        "--base-result",
        type=Path,
        default=None,
        help="Archivo JSON del resultado original para preservar análisis y baseline de avisos.",
    )
    parser.add_argument(
        "--keep-json",
        action="store_true",
        help="Guarda el JSON intermedio junto al PDF.",
    )
    parser.add_argument(
        "--progress",
        action="store_true",
        help="Emite eventos de progreso en stderr para integraciones.",
    )
    parser.add_argument(
        "--result-json",
        type=Path,
        default=None,
        help="Escribe un JSON con el resultado, keywords, gaps y checks ATS.",
    )
    return parser


def _load_optional_json(path: Path | None) -> Any:
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return None


def _run_rerender_command(argv: Sequence[str]) -> int:
    parser = _build_rerender_parser()
    args = parser.parse_args(list(argv))

    try:
        _emit_progress(args.progress, "loading", "Leyendo el CV editado")
        profile = _load_profile(resolve_profile(args.profile))
        job_description = _load_job(args.job)
        template_path, template_entry = resolve_template(args.template)
        schema = resolve_schema(
            args.schema,
            parse_sections_arg(args.sections),
            include_tech_links=args.tech_links,
        )

        if not args.cv.is_file():
            raise FileNotFoundError(f"No existe el archivo de CV editado: {args.cv}")
        edited = json.loads(args.cv.read_text(encoding="utf-8"))

        base = _load_optional_json(args.base_result)
        raw_company = _load_optional_json(args.company_json)
        company: CompanyBrief | None = None
        if raw_company is not None:
            try:
                company = CompanyBrief.model_validate(raw_company)
            except (ValidationError, ValueError, TypeError):
                company = None

        job_analysis: JobAnalysis | None = None
        match_report: MatchReport | None = None
        if isinstance(base, dict):
            if base.get("job_analysis") is not None:
                try:
                    job_analysis = JobAnalysis.model_validate(base["job_analysis"])
                except (ValidationError, ValueError, TypeError):
                    job_analysis = None
            if base.get("match_report") is not None:
                try:
                    match_report = MatchReport.model_validate(base["match_report"])
                except (ValidationError, ValueError, TypeError):
                    match_report = None

        cv = parse_edited_cv(edited, schema)
        warnings = collect_profile_warnings(
            cv,
            profile,
            job_description,
            schema=schema,
            match_report=match_report,
        )
        baseline: TailoredCV | None = None
        if isinstance(base, dict) and base.get("cv") is not None:
            try:
                baseline = parse_edited_cv(base["cv"], schema)
            except RerenderError:
                baseline = None
            if baseline is not None:
                warnings = new_warnings(
                    warnings,
                    collect_profile_warnings(
                        baseline,
                        profile,
                        job_description,
                        schema=schema,
                        match_report=match_report,
                    ),
                )

        _emit_progress(
            args.progress,
            "rendering",
            "Recompilando el PDF editado con Typst",
            status="active",
        )
        fit = render_cv_single_page(
            build_payload(profile, cv, schema=schema),
            args.out,
            template_path,
        )
        rendered_cv = TailoredCV.model_validate(
            {
                key: value
                for key, value in fit.data.items()
                if key not in {"personal", "layout", "schema"}
            },
            context={"enabled_sections": set(schema.sections)},
        )
        filter_keywords_to_cv(rendered_cv)
        fit.data["ats_keywords_matched"] = rendered_cv.ats_keywords_matched
        if not rendered_cv.ats_keywords_matched:
            kw_warning = (
                "Ninguna keyword del puesto sigue apareciendo textualmente en el CV editado."
            )
            if kw_warning not in warnings:
                warnings.append(kw_warning)

        json_path = _save_json(fit.data, args.out) if args.keep_json else None
        feedback = build_feedback(
            profile,
            rendered_cv,
            job_description,
            company=company,
            schema=schema,
        )
        traceability = _build_traceability(rendered_cv, profile)

        _emit_progress(
            args.progress,
            "ats",
            "Verificando el PDF editado",
            status="active",
        )
        report = verify_ats(
            args.out,
            profile.personal,
            rendered_cv,
            profile=profile,
            job_description=job_description,
            schema=schema,
        )

        trims = [
            adj for adj in fit.adjustments if not adj.startswith("compactar layout")
        ]
        content_unchanged = (
            baseline is not None
            and not trims
            and rendered_cv.model_dump(mode="json") == baseline.model_dump(mode="json")
        )
        preserved_audit: AuditReport | None = None
        preserved_judge: AtsJudgment | None = None
        if content_unchanged and isinstance(base, dict):
            if base.get("audit") is not None:
                try:
                    preserved_audit = AuditReport.model_validate(base["audit"])
                except (ValidationError, ValueError, TypeError):
                    preserved_audit = None
            if base.get("judge") is not None:
                try:
                    preserved_judge = AtsJudgment.model_validate(base["judge"])
                except (ValidationError, ValueError, TypeError):
                    preserved_judge = None
        manual_edit = {
            "edited": not content_unchanged,
            "warnings": warnings,
            "adjustments": fit.adjustments,
            "trimmed": bool(trims),
            "page_count": fit.page_count,
            "llm_called": False,
        }
    except (
        RerenderError,
        RenderError,
        AtsError,
        ProfileStoreError,
        FileNotFoundError,
        ValidationError,
        json.JSONDecodeError,
        OSError,
        ValueError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.result_json is not None:
        _write_result(
            args.result_json,
            args.out,
            json_path,
            profile,
            rendered_cv,
            report,
            feedback,
            company,
            schema=schema,
            judgment=preserved_judge,
            job_analysis=job_analysis,
            match_report=match_report,
            traceability=traceability,
            audit_report=preserved_audit,
            manual_edit=manual_edit,
            template_id=template_entry.id if template_entry is not None else None,
        )
    _emit_progress(args.progress, "done", "PDF editado recompilado y verificado")
    _print_result(args.out, rendered_cv, report, json_path)
    for w in warnings:
        print(f"Aviso: {w}")
    return 0 if report.passed else 1


def _build_jobs_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="buildfy jobs",
        description="Explora ofertas laborales de LATAM, Argentina y remotas vía APIs públicas.",
    )
    parser.add_argument(
        "--list-sources",
        action="store_true",
        help="Lista todas las fuentes registradas y su estado de configuración.",
    )
    parser.add_argument(
        "--query",
        default="",
        help="Palabras clave para filtrar ofertas (título, empresa, tecnologías).",
    )
    parser.add_argument(
        "--region",
        choices=("argentina", "latam", "remote_global", "all"),
        default="argentina",
        help="Filtro regional (default: argentina).",
    )
    parser.add_argument(
        "--modality",
        choices=("all", "remote", "hybrid", "onsite"),
        default="all",
        help="Modalidad de trabajo (default: all).",
    )
    parser.add_argument(
        "--sources",
        default=None,
        help="Lista separada por comas de IDs de fuentes a consultar.",
    )
    parser.add_argument(
        "--ats-board",
        action="append",
        default=[],
        help="Tablero ATS adicional con formato greenhouse:slug o lever:slug (repetible).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=40,
        help="Cantidad máxima de ofertas a devolver (1-200, default: 40).",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Ignora el caché TTL y fuerza una consulta nueva (respetando enfriamiento mínimo).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime la salida en formato JSON.",
    )
    return parser


def _run_jobs_command(argv: Sequence[str]) -> int:
    from src.job_sources import (
        JobSearchQuery,
        curated_boards_as_dicts,
        list_job_sources,
        search_jobs,
    )

    parser = _build_jobs_parser()
    args = parser.parse_args(list(argv))

    if args.list_sources:
        descriptors = list_job_sources()
        if args.json:
            payload = {
                "ok": True,
                "sources": [d.model_dump(mode="json") for d in descriptors],
                "curated_boards": curated_boards_as_dicts(),
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        print("Fuentes de ofertas disponibles:")
        for d in descriptors:
            status = "configurada" if d.configured else f"requiere {', '.join(d.required_env_vars)}"
            quality = "completa" if d.description_quality == "full" else "extracto"
            print(f"  - {d.id} ({d.name}): {status} · descripción {quality}")
        return 0

    selected_sources: list[str] | None = None
    if args.sources is not None:
        parsed_sources = [
            item.strip() for item in str(args.sources).split(",") if item.strip()
        ]
        selected_sources = parsed_sources or None

    try:
        query = JobSearchQuery(
            keywords=args.query,
            region=args.region,
            modality=args.modality,
            sources=selected_sources,
            ats_boards=list(args.ats_board or []),
            limit=args.limit,
            force_refresh=bool(args.force_refresh),
        )
    except ValidationError as exc:
        print(f"Error en parámetros de búsqueda: {exc}", file=sys.stderr)
        return 2

    response = search_jobs(query)
    if args.json:
        print(json.dumps(response.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return 0

    print(f"Ofertas encontradas: {len(response.jobs)} (total filtradas: {response.total})")
    for job in response.jobs:
        loc = f" · {job.location}" if job.location else ""
        print(f"  - [{job.source_name}] {job.title} — {job.company}{loc}")
        print(f"    {job.url}")
    for st in response.statuses:
        if not st.ok:
            print(f"Aviso [{st.source_name}]: {st.error}", file=sys.stderr)
        elif st.warning:
            print(f"Aviso [{st.source_name}]: {st.warning}", file=sys.stderr)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "profile-upgrade":
        from src.profile_upgrade import main as profile_upgrade_main

        return profile_upgrade_main(args_list[1:])

    if not os.environ.get("PYTEST_CURRENT_TEST"):
        load_dotenv_if_present(PROJECT_ROOT / ".env")

    if args_list and args_list[0] == "doctor":
        return _run_doctor_command(args_list[1:])

    if args_list and args_list[0] == "rerender":
        return _run_rerender_command(args_list[1:])

    if args_list and args_list[0] == "jobs":
        return _run_jobs_command(args_list[1:])

    parser = _build_parser()
    args = parser.parse_args(args_list)

    if args.doctor:
        return _execute_doctor(args.result_json)

    if args.job is None:
        parser.error("el argumento --job es obligatorio salvo cuando se usa --doctor.")

    try:
        if not args.analyze_only and args.out is None:
            raise ValueError(
                "El argumento --out es obligatorio salvo cuando se usa --analyze-only."
            )
        _emit_progress(args.progress, "loading", "Leyendo perfil y descripción")
        profile = _load_profile(resolve_profile(args.profile))
        job_description = _load_job(args.job)
        stage_cache = StageCache()
        has_analysis_override = bool(
            args.analysis_provider or os.environ.get("CV_ANALYSIS_PROVIDER")
        )
        analysis_provider = (
            args.analysis_provider
            or os.environ.get("CV_ANALYSIS_PROVIDER")
            or args.provider
        )
        analysis_model = (
            args.analysis_model
            or os.environ.get("CV_ANALYSIS_MODEL")
            or (args.model if not has_analysis_override else None)
        )
        job_analysis = _run_job_analysis(
            job_description,
            provider=analysis_provider,
            model=analysis_model,
            progress=args.progress,
            cache=stage_cache,
            fatal=args.analyze_only,
        )
        match_report = (
            _run_profile_match(
                job_analysis,
                profile,
                provider=analysis_provider,
                model=analysis_model,
                progress=args.progress,
                cache=stage_cache,
                fatal=args.analyze_only,
            )
            if job_analysis is not None
            else None
        )
        if args.analyze_only:
            assert job_analysis is not None and match_report is not None
            schema_suggestion = _build_schema_suggestion(job_analysis, profile)
            if args.result_json is not None:
                _write_analyze_result(
                    args.result_json,
                    profile,
                    job_analysis,
                    match_report,
                    schema_suggestion,
                )
            _emit_progress(
                args.progress,
                "done",
                "Análisis de compatibilidad completado",
            )
            _print_analyze_result(
                profile,
                job_analysis,
                match_report,
                schema_suggestion,
            )
            return 0

        assert args.out is not None
        template_path, template_entry = resolve_template(args.template)
        schema = resolve_schema(
            args.schema,
            parse_sections_arg(args.sections),
            include_tech_links=args.tech_links,
        )
        company: CompanyBrief | None = None
        if args.company or args.company_url:
            _emit_progress(
                args.progress,
                "company",
                "Investigando la empresa para personalizar el resumen",
            )
            company = research_company(
                args.company or "",
                args.company_url,
                provider=args.provider,
                model=args.model,
            )
        tailor_kwargs: dict[str, Any] = {
            "provider": args.provider,
            "model": args.model,
            "lang": args.lang,
        }
        if company is not None:
            tailor_kwargs["company"] = company
        if (
            args.schema != DEFAULT_SCHEMA_ID
            or args.sections is not None
            or args.tech_links is not None
        ):
            tailor_kwargs["schema"] = schema
        if match_report is not None:
            tailor_kwargs["match_report"] = match_report

        rendered_cv, json_path, feedback, traceability, report = (
            _generate_render_and_verify(
                job_description=job_description,
                profile=profile,
                out_path=args.out,
                template_path=template_path,
                schema=schema,
                company=company,
                tailor_kwargs=tailor_kwargs,
                keep_json=args.keep_json,
                progress=args.progress,
                job_analysis=job_analysis,
                match_report=match_report,
                cache=stage_cache,
            )
        )

        has_judge_override = bool(
            args.judge_provider or os.environ.get("CV_JUDGE_PROVIDER")
        )
        judge_provider = (
            args.judge_provider
            or os.environ.get("CV_JUDGE_PROVIDER")
            or args.provider
        )
        judge_model = (
            args.judge_model
            or os.environ.get("CV_JUDGE_MODEL")
            or (args.model if not has_judge_override else None)
        )
        effective_gen_provider = (
            (args.provider or os.environ.get("CV_PROVIDER") or "").strip().casefold()
        )
        if not effective_gen_provider:
            try:
                effective_gen_provider, _ = resolve_provider(args.provider, args.model)
            except ProviderError:
                effective_gen_provider = ""

        if args.judge is not None or args.audit is not None:
            audit_enabled = not (args.judge is False or args.audit is False)
        elif effective_gen_provider == "ollama" and not has_judge_override:
            audit_enabled = False
        else:
            audit_enabled = True

        audit_report: AuditReport | None = None
        judgment: AtsJudgment | None = None
        auto_repair_attempts = 0
        resolved_issues: list[AuditIssue] = []

        if audit_enabled:
            pdf_text = extract_text(args.out)
            _emit_progress(
                args.progress,
                "auditing",
                "Auditando fidelidad, trazabilidad y calidad ATS",
                status="active",
            )
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
                audit_future = executor.submit(
                    _run_audit_step,
                    rendered_cv,
                    profile,
                    job_analysis=job_analysis,
                    match_report=match_report,
                    traceability=traceability,
                    report=report,
                    out_path=args.out,
                    job_description=job_description,
                    schema=schema,
                    provider=judge_provider,
                    model=judge_model,
                    cache=stage_cache,
                    pdf_text=pdf_text,
                )
                judge_future = executor.submit(
                    judge_cv,
                    pdf_text,
                    job_description,
                    ats_report=report,
                    schema=schema,
                    provider=judge_provider,
                    model=judge_model,
                    personal=profile.personal,
                )
                audit_report, audit_cached, audit_elapsed_ms = audit_future.result()
                judgment = judge_future.result()
            initial_audit = audit_report
            fix_request = (
                build_audit_fix_request(audit_report, attempt=1)
                if args.auto_repair
                else None
            )
            while (
                fix_request is not None
                and auto_repair_attempts < MAX_AUTO_REPAIR_ATTEMPTS
            ):
                auto_repair_attempts += 1
                _emit_progress(
                    args.progress,
                    "auditing",
                    (
                        f"Autocorrigiendo {len(fix_request.issues)} hallazgo(s) crítico(s) "
                        f"(intento {auto_repair_attempts}/{MAX_AUTO_REPAIR_ATTEMPTS})"
                    ),
                    status="active",
                    cached=False,
                )
                rendered_cv, json_path, feedback, traceability, report = (
                    _generate_render_and_verify(
                        job_description=job_description,
                        profile=profile,
                        out_path=args.out,
                        template_path=template_path,
                        schema=schema,
                        company=company,
                        tailor_kwargs=tailor_kwargs,
                        keep_json=args.keep_json,
                        progress=args.progress,
                        fix_request=fix_request,
                        job_analysis=job_analysis,
                        match_report=match_report,
                        cache=stage_cache,
                    )
                )
                repaired_pdf_text = extract_text(args.out)
                _emit_progress(
                    args.progress,
                    "auditing",
                    "Re-auditando el CV corregido",
                    status="active",
                    cached=False,
                )
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
                    re_audit_future = executor.submit(
                        _run_audit_step,
                        rendered_cv,
                        profile,
                        job_analysis=job_analysis,
                        match_report=match_report,
                        traceability=traceability,
                        report=report,
                        out_path=args.out,
                        job_description=job_description,
                        schema=schema,
                        provider=judge_provider,
                        model=judge_model,
                        cache=stage_cache,
                        pdf_text=repaired_pdf_text,
                    )
                    re_judge_future = executor.submit(
                        judge_cv,
                        repaired_pdf_text,
                        job_description,
                        ats_report=report,
                        schema=schema,
                        provider=judge_provider,
                        model=judge_model,
                        personal=profile.personal,
                    )
                    audit_report, audit_cached, re_elapsed_ms = (
                        re_audit_future.result()
                    )
                    judgment = re_judge_future.result()
                if audit_elapsed_ms is not None and re_elapsed_ms is not None:
                    audit_elapsed_ms += re_elapsed_ms
                elif re_elapsed_ms is not None:
                    audit_elapsed_ms = re_elapsed_ms
                resolved_issues = compute_resolved_issues(initial_audit, audit_report)
                # Tope estricto: nunca superar 1 reintento aunque persistan hallazgos críticos.
                fix_request = None

            final_cached = bool(audit_cached and auto_repair_attempts == 0)
            audit_msg = (
                f"Auditoría completada ({audit_report.document_ats_score}/100 · {len(resolved_issues)} corregido(s))"
                if auto_repair_attempts > 0
                else f"Auditoría completada ({audit_report.document_ats_score}/100)"
            )
            _emit_progress(
                args.progress,
                "auditing",
                audit_msg,
                cached=final_cached,
                duration_ms=audit_elapsed_ms,
                status="cached" if final_cached else "completed",
            )
            _emit_progress(
                args.progress,
                "judge",
                "Evaluando el CV con el juez ATS independiente",
                status="completed",
            )

        auto_repaired = bool(auto_repair_attempts > 0 and resolved_issues)
    except (TailorError, GeneratorError) as exc:
        formatted = _format_tailor_error(
            exc, provider=args.provider, model=args.model
        )
        print(f"Error: {formatted}", file=sys.stderr)
        return 2
    except (
        StageError,
        ProviderError,
        RenderError,
        AtsError,
        ProfileStoreError,
        FileNotFoundError,
        ValidationError,
        OSError,
        ValueError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.result_json is not None:
        _write_result(
            args.result_json,
            args.out,
            json_path,
            profile,
            rendered_cv,
            report,
            feedback,
            company,
            schema=schema,
            judgment=judgment,
            job_analysis=job_analysis,
            match_report=match_report,
            traceability=traceability,
            audit_report=audit_report,
            auto_repaired=auto_repaired,
            auto_repair_attempts=auto_repair_attempts,
            resolved_issues=resolved_issues,
            template_id=template_entry.id if template_entry is not None else None,
        )
    _emit_progress(args.progress, "done", "PDF generado y verificado")
    _print_result(
        args.out,
        rendered_cv,
        report,
        json_path,
        judgment=judgment,
        audit_report=audit_report,
        auto_repaired=auto_repaired,
        auto_repair_attempts=auto_repair_attempts,
        resolved_issues=resolved_issues,
    )
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
