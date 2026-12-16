"""Validación y utilidades de re-renderizado sin llamadas al LLM."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from pydantic import ValidationError

from src.cv_schemas import ResolvedSchema
from src.pipeline.matcher import MatchReport
from src.profile_normalizer import normalize_profile, upgrade_profile_to_v2
from src.schema import Profile, TailoredCV
from src.tailor import TailorError, validate_against_profile

RENDER_ONLY_KEYS = {"personal", "layout", "schema"}


class RerenderError(ValueError):
    """Error al validar o preparar un CV editado manualmente."""


def format_validation_error(exc: ValidationError) -> str:
    """Formatea errores de validación de Pydantic en mensajes legibles en español."""
    lines: list[str] = []
    for err in exc.errors():
        loc_parts = [str(part) for part in err.get("loc", ())]
        loc = ".".join(loc_parts) or "cv"
        msg = str(err.get("msg", "")).strip()
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, ") :]
        lines.append(f"- {loc}: {msg}")
    return "El CV editado no cumple las reglas básicas:\n" + "\n".join(lines)


def parse_edited_cv(raw: object, schema: ResolvedSchema) -> TailoredCV:
    """Valida el JSON de un TailoredCV editado descartando claves solo de renderizado."""
    if not isinstance(raw, Mapping):
        raise RerenderError("El CV editado debe ser un objeto JSON.")
    data = {key: value for key, value in raw.items() if key not in RENDER_ONLY_KEYS}
    try:
        return TailoredCV.model_validate(
            data,
            context={"enabled_sections": set(schema.sections)},
        )
    except ValidationError as exc:
        raise RerenderError(format_validation_error(exc)) from exc


def collect_profile_warnings(
    cv: TailoredCV,
    profile: Profile,
    job_description: str,
    *,
    schema: ResolvedSchema,
    match_report: MatchReport | None = None,
) -> list[str]:
    """Evalúa advertencias de fidelidad frente al perfil sin bloquear el re-renderizado."""
    try:
        normalized = (
            normalize_profile(upgrade_profile_to_v2(profile))
            if profile.schema_version == 1
            else normalize_profile(profile)
        )
        validate_against_profile(
            cv.model_copy(deep=True),
            normalized.profile,
            job_description,
            schema=schema,
            match_report=match_report,
            normalized_profile=normalized,
            allow_unsupported_skills=False,
        )
    except TailorError as exc:
        lines = [
            line[2:].strip()
            for line in str(exc).splitlines()
            if line.startswith("- ") and line[2:].strip()
        ]
        return lines or [str(exc)]
    except (ValueError, TypeError, AttributeError):
        return []
    return []


def new_warnings(
    edited_warnings: Sequence[str],
    baseline_warnings: Sequence[str],
) -> list[str]:
    """Devuelve solo las advertencias nuevas respecto al baseline, preservando orden y deduplicando."""
    baseline = set(baseline_warnings)
    result: list[str] = []
    seen: set[str] = set()
    for warning in edited_warnings:
        if warning in baseline or warning in seen:
            continue
        seen.add(warning)
        result.append(warning)
    return result
