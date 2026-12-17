"""Etapa 3 del pipeline: generación trazable de CV por source_ids y reporte de procedencia."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Literal

from pydantic import ValidationError

if TYPE_CHECKING:
    from src.pipeline.auditor import AuditFixRequest

from src.cv_schemas import ResolvedSchema, resolve_schema
from src.pipeline.base import StageError, StageResult, _generate_kwargs
from src.pipeline.cache import StageCache
from src.pipeline.job_analyzer import JobAnalysis
from src.pipeline.matcher import MatchReport
from src.pipeline.models import StageMetrics, StageModelConfig, _StrictModel, resolve_stage_model
from src.privacy import redact_profile_json_for_llm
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
    ProviderOutputError,
    create_provider,
    resolve_provider,
)
from src.schema import (
    MAX_SKILL_GROUPS,
    MAX_SKILL_ITEMS,
    CompanyBrief,
    Profile,
    TailoredBullet,
    TailoredCV,
    TraceabilityEntry,
    TraceabilityReport,
    TraceabilitySource,
    bullet_source_ids,
    bullet_text,
)
from src.tailor import (
    _audit_fix_context,
    _cap_skill_and_certification_lists,
    _clamp_raw_summary,
    _company_context,
    _contains_term,
    _fallback_skill_groups,
    _keyword_taxonomy_context,
    _matches_pool,
    _normalize,
    _sanitize_raw_summary,
    _skill_pool,
    _strip_disabled_sections,
    build_system_prompt,
    validate_against_profile,
    validate_provenance,
)

GENERATOR_STAGE = "cv_generation"
GENERATOR_SCHEMA_VERSION = "1.0"
GENERATOR_TOOL_NAME = "submit_cv"

_TRACEABILITY_SYSTEM_RULES = """Reglas obligatorias de trazabilidad y procedencia (`source_ids`):
- Todo `source_id` citado debe existir exactamente en el perfil normalizado entregado en `<perfil>`.
- `summary_source_ids`: incluí los IDs del perfil (`exp_*`, `ach_*`, `resp_*`, `proj_*`, `skill_*`, etc.) y/o `"summary_base"` que respaldan el resumen.
- Cada objeto de `experience` debe declarar `source_experience_id` con el `id` exacto de esa experiencia en `<perfil>`.
- Cada bullet de `experience` debe ser un objeto `TailoredBullet` con `{"text": ..., "source_ids": [...], "keywords_used": [...]}`.
- Aislamiento estricto entre experiencias: un bullet dentro de `exp_X` SOLO puede citar `source_ids` pertenecientes a `exp_X` (el propio `exp_X` o sus `resp_*` / `ach_*`). Está terminantemente prohibido citar IDs de otra empresa o experiencia.
- Cada objeto de `projects` debe declarar `source_project_id` con el `id` exacto de ese proyecto y sus bullets deben ser objetos `TailoredBullet` que citen el ID de ese proyecto.
- Cada grupo de `skills` debe declarar `source_skill_ids` con los IDs (`skill_*`) de `skill_entries` que respaldan los ítems del grupo.
- Skills con nivel `basic` (`proficiency == "basic"`): JAMÁS las redactes con afirmaciones de dominio avanzado, arquitectura o liderazgo ("experto", "avanzado", "arquitecto", "lideró", "maestría", "senior", "especialista")."""


class GeneratorError(StageError):
    """Error al generar o validar la trazabilidad del CV."""


class CvGenerationOutput(_StrictModel):
    """Salida de la etapa de generación: CV adaptado + reporte de trazabilidad."""

    cv: TailoredCV
    traceability: TraceabilityReport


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


def _synthesize_job_description(
    job_analysis: JobAnalysis,
    match_report: MatchReport,
) -> str:
    parts: list[str] = [
        job_analysis.role_title,
        job_analysis.work_area,
        job_analysis.seniority,
        *job_analysis.responsibilities,
        *(req.text for req in job_analysis.requirements),
        *(term for req in job_analysis.requirements for term in req.canonical_terms),
        *job_analysis.technical_knowledge,
        *job_analysis.tools_and_technologies,
        *job_analysis.soft_skills,
        *job_analysis.ats_keywords,
        *match_report.keyword_analysis.exact,
        *match_report.keyword_analysis.equivalent,
        *match_report.keyword_analysis.semantic,
        *match_report.keyword_analysis.missing,
    ]
    return "\n".join(part.strip() for part in parts if part and part.strip())


def _to_traceability_source(item: SourceItem) -> TraceabilitySource:
    return TraceabilitySource(
        id=item.id,
        kind=item.kind,
        text=item.text,
        parent_id=item.parent_id,
    )


def build_traceability_report(
    cv: TailoredCV,
    profile: Profile | NormalizedProfile,
) -> TraceabilityReport:
    """Construye el TraceabilityReport emparejando cada ítem del CV con su fuente en el perfil."""
    normalized = _ensure_normalized_profile(profile)
    entries: list[TraceabilityEntry] = []
    cited_ids: list[str] = []
    seen_cited: set[str] = set()
    missing_ids: list[str] = []
    seen_missing: set[str] = set()
    untraced_items: list[str] = []

    def _register_ids(ids: list[str]) -> list[TraceabilitySource]:
        sources: list[TraceabilitySource] = []
        for sid in ids:
            if sid not in seen_cited:
                seen_cited.add(sid)
                cited_ids.append(sid)
            if sid == "summary_base" and normalized.profile.summary_base.strip():
                sources.append(
                    TraceabilitySource(
                        id="summary_base",
                        kind="summary_base",
                        text=normalized.profile.summary_base.strip(),
                    )
                )
                continue
            item = normalized.get(sid)
            if item is None:
                if sid not in seen_missing:
                    seen_missing.add(sid)
                    missing_ids.append(sid)
            else:
                sources.append(_to_traceability_source(item))
        return sources

    if cv.summary.strip():
        summary_sources = _register_ids(cv.summary_source_ids)
        entries.append(
            TraceabilityEntry(
                section="summary",
                item_label="summary",
                generated_text=cv.summary,
                source_ids=list(cv.summary_source_ids),
                sources=summary_sources,
            )
        )
        if not cv.summary_source_ids:
            untraced_items.append("summary")

    for exp_idx, role in enumerate(cv.experience):
        if role.source_experience_id:
            _register_ids([role.source_experience_id])
        for b_idx, bullet in enumerate(role.bullets):
            label = (
                f"experience[{exp_idx}].bullets[{b_idx}] "
                f"({role.company} - {role.title})"
            )
            src_ids = bullet_source_ids(bullet)
            kw_used = (
                list(bullet.keywords_used)
                if isinstance(bullet, TailoredBullet)
                else []
            )
            sources = _register_ids(src_ids)
            entries.append(
                TraceabilityEntry(
                    section="experience_bullet",
                    item_label=label,
                    generated_text=bullet_text(bullet),
                    source_ids=src_ids,
                    parent_source_id=role.source_experience_id,
                    keywords_used=kw_used,
                    sources=sources,
                )
            )
            if not src_ids:
                untraced_items.append(label)

    for proj_idx, project in enumerate(cv.projects):
        if project.source_project_id:
            _register_ids([project.source_project_id])
        for b_idx, bullet in enumerate(project.bullets):
            label = f"projects[{proj_idx}].bullets[{b_idx}] ({project.name})"
            src_ids = bullet_source_ids(bullet)
            kw_used = (
                list(bullet.keywords_used)
                if isinstance(bullet, TailoredBullet)
                else []
            )
            sources = _register_ids(src_ids)
            entries.append(
                TraceabilityEntry(
                    section="project_bullet",
                    item_label=label,
                    generated_text=bullet_text(bullet),
                    source_ids=src_ids,
                    parent_source_id=project.source_project_id,
                    keywords_used=kw_used,
                    sources=sources,
                )
            )
            if not src_ids:
                untraced_items.append(label)

    for g_idx, group in enumerate(cv.skills):
        label = f"skills[{g_idx}] ({group.category})"
        src_ids = list(group.source_skill_ids)
        sources = _register_ids(src_ids)
        entries.append(
            TraceabilityEntry(
                section="skill_group",
                item_label=label,
                generated_text=", ".join(group.items),
                source_ids=src_ids,
                sources=sources,
            )
        )
        if not src_ids:
            untraced_items.append(label)

    return TraceabilityReport(
        entries=entries,
        cited_source_ids=cited_ids,
        missing_source_ids=missing_ids,
        untraced_items=untraced_items,
    )


def build_generator_system_prompt(schema: ResolvedSchema | None = None) -> str:
    """Construye el system prompt del generador trazable por source_ids."""
    base_prompt = build_system_prompt(schema)
    marker = "\n\nRespondé exclusivamente con el objeto JSON del CV."
    if marker in base_prompt:
        head, _ = base_prompt.split(marker, 1)
        return f"{head}\n\n{_TRACEABILITY_SYSTEM_RULES}{marker}"
    return f"{base_prompt}\n\n{_TRACEABILITY_SYSTEM_RULES}"


def _basic_skills_context(normalized: NormalizedProfile) -> str:
    basic = [
        skill.name
        for skill in normalized.profile.skill_entries
        if skill.proficiency == "basic"
    ]
    if not basic:
        return ""
    return (
        "<skills_basicas>\n"
        "Skills con nivel `basic` (PROHIBIDO redactarlas como dominio avanzado, "
        "senior, arquitecto o liderazgo): "
        + ", ".join(basic)
        + "\n</skills_basicas>\n\n"
    )


def build_generator_user_prompt(
    job_analysis: JobAnalysis,
    match_report: MatchReport,
    profile: Profile | NormalizedProfile,
    *,
    job_description: str | None = None,
    lang: Literal["es", "en"] | None = None,
    company: CompanyBrief | None = None,
    schema: ResolvedSchema | None = None,
    fix_request: AuditFixRequest | None = None,
) -> str:
    """Construye el prompt de usuario integrando JobAnalysis, MatchReport y perfil normalizado."""
    normalized = _ensure_normalized_profile(profile)
    active_schema = schema or resolve_schema(job_analysis.recommended_schema)
    effective_job = (
        job_description.strip()
        if job_description and job_description.strip()
        else _synthesize_job_description(job_analysis, match_report)
    )

    if lang == "es":
        language_instruction = 'Forzá el idioma del CV en español (lang = "es").'
    elif lang == "en":
        language_instruction = 'Forzá el idioma del CV en inglés (lang = "en").'
    else:
        language_instruction = (
            f'Usá el idioma principal detectado para la oferta (lang = "{job_analysis.detected_lang}").'
        )

    company_block = _company_context(company) if company is not None else ""
    taxonomy_block = _keyword_taxonomy_context(match_report.keyword_analysis)
    basic_skills_block = _basic_skills_context(normalized)
    fix_block = _audit_fix_context(fix_request)

    disabled = [key for key in active_schema.labels_es if not active_schema.has_section(key) and key != "availability"]
    schema_lines = [
        f"Esquema activo: {active_schema.name} ({active_schema.id})",
        "Secciones habilitadas: " + ", ".join(active_schema.sections),
    ]
    if disabled:
        schema_lines.append(
            "Secciones desactivadas (devolver vacías): " + ", ".join(disabled)
        )
    schema_block = "<esquema>\n" + "\n".join(schema_lines) + "\n</esquema>\n\n"

    match_payload = {
        "profile_fit_score": match_report.profile_fit_score,
        "fit_verdict": match_report.fit_verdict,
        "selection_plan": match_report.selection_plan.model_dump(mode="json"),
        "missing_must_haves": match_report.missing_must_haves,
        "context_only_terms": match_report.context_only_terms,
        "requirement_matches": [
            {
                "requirement_id": m.requirement_id,
                "priority": m.priority,
                "status": m.status,
                "matched_source_ids": m.matched_source_ids,
                "matched_terms": m.matched_terms,
                "allows_skill_claim": m.allows_skill_claim,
            }
            for m in match_report.requirement_matches
        ],
    }

    return (
        "Generá el CV adaptado y trazable para el puesto.\n\n"
        f"{schema_block}"
        "<perfil>\n"
        f"{redact_profile_json_for_llm(normalized.profile)}\n"
        "</perfil>\n\n"
        "<job_analysis>\n"
        f"{job_analysis.model_dump_json(indent=2)}\n"
        "</job_analysis>\n\n"
        "<match_report>\n"
        f"{json.dumps(match_payload, ensure_ascii=False, indent=2)}\n"
        "</match_report>\n\n"
        "<descripcion_puesto>\n"
        f"{effective_job}\n"
        "</descripcion_puesto>\n\n"
        f"{company_block}{taxonomy_block}{basic_skills_block}{fix_block}"
        f"{language_instruction}\n"
        "Priorizá los IDs ordenados en `selection_plan` sin inventar entidades ni métricas.\n"
        "Mantené el resumen con lenguaje más general de perfil y enfoque (evitando listar "
        "en exceso herramientas concretas), demostrá las tecnologías específicas en los "
        "bullets de experiencia/proyectos y priorizá en `skills` las herramientas avaladas "
        "por esas experiencias y proyectos incluidos en el CV.\n"
        "Incluí `summary_source_ids`, `source_experience_id`, `source_project_id`, "
        "`source_skill_ids` y bullets en formato `TailoredBullet` (`text`, `source_ids`, "
        "`keywords_used`), respetando que cada bullet de una experiencia `exp_X` solo "
        "cite `source_ids` de esa misma experiencia.\n"
        "El CV completo debe entrar en una sola página A4. Devolvé únicamente el objeto "
        "JSON del CV."
    )


def _skill_ids_for_names(
    items: list[str],
    normalized: NormalizedProfile,
) -> list[str]:
    matched_ids: list[str] = []
    seen: set[str] = set()
    for item in items:
        norm_item = _normalize(item)
        for skill in normalized.profile.skill_entries:
            if not skill.id:
                continue
            candidates = [_normalize(skill.name), *(_normalize(s) for s in skill.synonyms)]
            if norm_item in candidates and skill.id not in seen:
                seen.add(skill.id)
                matched_ids.append(skill.id)
    return matched_ids


def _ensure_traceable_fallback_skills(
    raw: object,
    normalized: NormalizedProfile,
    job_description: str,
) -> object:
    if not isinstance(raw, dict):
        return raw

    profile = normalized.profile
    pool = _skill_pool(profile)
    skills = raw.get("skills")
    if isinstance(skills, list):
        has_supported = any(
            isinstance(group, dict)
            and isinstance(group.get("items"), list)
            and any(
                isinstance(skill, str) and _matches_pool(skill, pool)
                for skill in group["items"]
            )
            for group in skills
        )
        if has_supported:
            updated_groups: list[object] = []
            for group in skills:
                if isinstance(group, dict) and not group.get("source_skill_ids"):
                    raw_items = [
                        str(s) for s in (group.get("items") or []) if isinstance(s, str)
                    ]
                    inferred_ids = _skill_ids_for_names(raw_items, normalized)
                    if inferred_ids:
                        group = {**group, "source_skill_ids": inferred_ids}
                updated_groups.append(group)
            return {**raw, "skills": updated_groups}

    groups = _fallback_skill_groups(profile, job_description, raw.get("lang"))
    if not groups and profile.skill_entries:
        normalized_job = _normalize(job_description)
        relevant_entries = [
            skill
            for skill in profile.skill_entries
            if _contains_term(normalized_job, _normalize(skill.name))
        ] or list(profile.skill_entries)
        groups = [
            {
                "category": "Skills",
                "items": [skill.name for skill in relevant_entries[:MAX_SKILL_ITEMS]],
                "source_skill_ids": [
                    skill.id
                    for skill in relevant_entries[:MAX_SKILL_ITEMS]
                    if skill.id
                ],
            }
        ]
    if not groups:
        return raw

    enriched_groups: list[dict[str, object]] = []
    for group in groups[:MAX_SKILL_GROUPS]:
        items = [str(item) for item in group.get("items", [])]
        enriched_groups.append(
            {
                **group,
                "source_skill_ids": _skill_ids_for_names(items, normalized),
            }
        )
    return {**raw, "skills": enriched_groups}


class CvGenerator:
    """Generador de CV trazable por source_ids con validación determinística de procedencia."""

    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        client: LLMProvider | None = None,
        stage_overrides: Mapping[str, StageModelConfig] | None = None,
        cache: StageCache | None = None,
        use_cache: bool = True,
        max_attempts: int = 2,
        require_traceability: bool = True,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts debe ser al menos 1.")
        self.provider = provider
        self.model = model
        self.client = client
        self.stage_overrides = stage_overrides
        self.cache = cache
        self.use_cache = use_cache
        self.max_attempts = max_attempts
        self.require_traceability = require_traceability

    def generate(
        self,
        job_analysis: JobAnalysis,
        match_report: MatchReport,
        profile: Profile | NormalizedProfile,
        *,
        job_description: str | None = None,
        lang: Literal["es", "en"] | None = None,
        company: CompanyBrief | None = None,
        schema: ResolvedSchema | None = None,
        fix_request: AuditFixRequest | None = None,
        client: LLMProvider | None = None,
        provider: str | None = None,
        model: str | None = None,
        stage_overrides: Mapping[str, StageModelConfig] | None = None,
        cache: StageCache | None = None,
        use_cache: bool | None = None,
        max_attempts: int | None = None,
        require_traceability: bool | None = None,
    ) -> StageResult[CvGenerationOutput]:
        """Genera un TailoredCV trazable y su TraceabilityReport."""
        if lang not in (None, "es", "en"):
            raise GeneratorError(f"Idioma no soportado: {lang}")

        started = time.perf_counter()
        normalized = _ensure_normalized_profile(profile)
        active_schema = schema or resolve_schema(job_analysis.recommended_schema)
        enabled_sections = set(active_schema.sections)
        effective_job = (
            job_description.strip()
            if job_description and job_description.strip()
            else _synthesize_job_description(job_analysis, match_report)
        )
        effective_require_traceability = (
            self.require_traceability
            if require_traceability is None
            else require_traceability
        )
        effective_attempts = (
            self.max_attempts if max_attempts is None else max_attempts
        )
        if effective_attempts < 1:
            raise ValueError("max_attempts debe ser al menos 1.")

        active_override = stage_overrides if stage_overrides is not None else self.stage_overrides
        stage_provider, stage_model = resolve_stage_model(
            GENERATOR_STAGE,
            default_provider=provider if provider is not None else self.provider,
            default_model=model if model is not None else self.model,
            overrides=active_override,
        )

        effective_client = client if client is not None else self.client
        active_client: LLMProvider
        if effective_client is None:
            try:
                provider_name, model_name = resolve_provider(stage_provider, stage_model)
                active_client = create_provider(provider_name)
            except ProviderError as exc:
                raise GeneratorError(str(exc)) from exc
        else:
            active_client = effective_client
            provider_name = (
                stage_provider or getattr(effective_client, "name", None) or "custom"
            )
            model_name = (
                stage_model
                or os.environ.get("CV_MODEL")
                or DEFAULT_MODELS.get(provider_name, "test-model")
            )

        effective_use_cache = self.use_cache if use_cache is None else use_cache
        effective_cache = cache if cache is not None else self.cache
        # En reintentos de reparación evitamos leer o sobreescribir el caché del borrador previo.
        active_cache = (
            effective_cache
            if (effective_use_cache and fix_request is None)
            else None
        )
        cache_key: str | None = None
        if active_cache is not None:
            cache_key = StageCache.make_key(
                GENERATOR_STAGE,
                GENERATOR_SCHEMA_VERSION,
                {
                    "job_analysis_hash": _sha256_json(job_analysis.model_dump(mode="json")),
                    "match_report_hash": _sha256_json(match_report.model_dump(mode="json")),
                    "profile_hash": _sha256_json(normalized.profile.model_dump(mode="json")),
                    "job_description": effective_job,
                    "lang": lang,
                    "company_hash": (
                        _sha256_json(company.model_dump(mode="json"))
                        if company is not None
                        else None
                    ),
                    "schema": active_schema.to_template_dict(
                        lang or job_analysis.detected_lang
                    ),
                    "model": model_name,
                    "require_traceability": effective_require_traceability,
                },
            )
            cached = active_cache.get(GENERATOR_STAGE, cache_key, CvGenerationOutput)
            if cached is not None:
                elapsed_ms = int(round((time.perf_counter() - started) * 1000))
                return StageResult(
                    data=cached,
                    metrics=StageMetrics(
                        stage=GENERATOR_STAGE,
                        provider=provider_name,
                        model=model_name,
                        elapsed_ms=elapsed_ms,
                        cached=True,
                        attempts=0,
                    ),
                )

        system_prompt = build_generator_system_prompt(active_schema)
        user_prompt = build_generator_user_prompt(
            job_analysis,
            match_report,
            normalized,
            job_description=effective_job,
            lang=lang,
            company=company,
            schema=active_schema,
            fix_request=fix_request,
        )

        last_error = ""
        for attempt in range(effective_attempts):
            is_final_attempt = attempt == effective_attempts - 1
            kwargs = _generate_kwargs(
                active_client,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=model_name,
                schema=TailoredCV,
                validation_error=last_error if attempt else None,
                tool_name=GENERATOR_TOOL_NAME,
                tool_description="Envía el CV adaptado en JSON con trazabilidad por source_ids.",
            )
            try:
                raw = active_client.generate(**kwargs)
            except ProviderOutputError as exc:
                last_error = str(exc)
            except ProviderError as exc:
                raise GeneratorError(
                    f"Error del proveedor '{provider_name}': {exc}"
                ) from exc
            else:
                try:
                    if is_final_attempt:
                        raw = _strip_disabled_sections(raw, active_schema)
                        raw = _cap_skill_and_certification_lists(raw)
                        if active_schema.has_section("skills"):
                            raw = _ensure_traceable_fallback_skills(
                                raw, normalized, effective_job
                            )
                        if active_schema.has_section("summary"):
                            raw = _clamp_raw_summary(raw)
                            raw = _sanitize_raw_summary(
                                raw, normalized.profile, effective_job
                            )
                    cv = TailoredCV.model_validate(
                        raw,
                        context={"enabled_sections": enabled_sections},
                    )
                    if lang is not None and cv.lang != lang:
                        raise GeneratorError(
                            f"Se pidió el idioma '{lang}' pero el CV quedó en '{cv.lang}'."
                        )
                    validate_against_profile(
                        cv,
                        normalized.profile,
                        effective_job,
                        allow_unsupported_skills=is_final_attempt,
                        schema=active_schema,
                        keyword_analysis=match_report.keyword_analysis,
                        match_report=match_report,
                        normalized_profile=normalized,
                        require_traceability=effective_require_traceability,
                    )
                except (ValidationError, StageError, RuntimeError) as exc:
                    last_error = str(exc)
                else:
                    traceability = build_traceability_report(cv, normalized)
                    output = CvGenerationOutput(cv=cv, traceability=traceability)
                    if active_cache is not None and cache_key is not None:
                        active_cache.set(GENERATOR_STAGE, cache_key, output)
                    elapsed_ms = int(round((time.perf_counter() - started) * 1000))
                    return StageResult(
                        data=output,
                        metrics=StageMetrics(
                            stage=GENERATOR_STAGE,
                            provider=provider_name,
                            model=model_name,
                            elapsed_ms=elapsed_ms,
                            cached=False,
                            attempts=attempt + 1,
                        ),
                    )

        raise GeneratorError(
            f"El modelo '{model_name}' ({provider_name}) no produjo un CV trazable "
            f"válido tras {effective_attempts} intentos. Último error:\n{last_error}"
        )


def generate_cv(
    job_analysis: JobAnalysis,
    match_report: MatchReport,
    profile: Profile | NormalizedProfile,
    *,
    job_description: str | None = None,
    lang: Literal["es", "en"] | None = None,
    company: CompanyBrief | None = None,
    schema: ResolvedSchema | None = None,
    fix_request: AuditFixRequest | None = None,
    client: LLMProvider | None = None,
    provider: str | None = None,
    model: str | None = None,
    stage_overrides: Mapping[str, StageModelConfig] | None = None,
    cache: StageCache | None = None,
    use_cache: bool = True,
    max_attempts: int = 2,
    require_traceability: bool = True,
) -> StageResult[CvGenerationOutput]:
    """Ejecuta la Etapa 3 (CvGenerator) devolviendo el CV trazable y su TraceabilityReport."""
    generator = CvGenerator(
        provider=provider,
        model=model,
        client=client,
        stage_overrides=stage_overrides,
        cache=cache,
        use_cache=use_cache,
        max_attempts=max_attempts,
        require_traceability=require_traceability,
    )
    return generator.generate(
        job_analysis,
        match_report,
        profile,
        job_description=job_description,
        lang=lang,
        company=company,
        schema=schema,
        fix_request=fix_request,
    )


__all__ = [
    "GENERATOR_SCHEMA_VERSION",
    "GENERATOR_STAGE",
    "GENERATOR_TOOL_NAME",
    "CvGenerationOutput",
    "CvGenerator",
    "GeneratorError",
    "build_generator_system_prompt",
    "build_generator_user_prompt",
    "build_traceability_report",
    "generate_cv",
    "validate_provenance",
]
