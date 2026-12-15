"""Importador asistido de perfiles desde texto plano o PDF."""

from __future__ import annotations

import io
from typing import Any

from pydantic import ValidationError

from src.pipeline.base import StageError, run_structured_stage
from src.profile_normalizer import upgrade_profile_to_v2
from src.providers import (
    DEFAULT_MODELS,
    LLMProvider,
    ProviderError,
    create_provider,
    resolve_provider,
)
from src.schema import Profile

MAX_IMPORT_CHARS = 30_000

_SYSTEM_PROMPT = """Sos un extractor estricto de CV a formato estructurado JSON (Profile v2).
Reglas obligatorias:
1. Extraé ÚNICAMENTE información que aparezca explícitamente en el texto del CV provisto.
2. PROHIBIDO inventar, deducir o completar empresas, puestos, fechas, métricas, tecnologías, títulos, certificaciones, idiomas o datos de contacto que no estén en el texto.
3. Si falta un dato opcional (teléfono, LinkedIn, GitHub, portfolio, fechas de fin, ubicación, etc.), dejalo en null o lista vacía.
4. Para `summary_base`: usá el resumen profesional del CV si existe; si no hay resumen explícito, redactá una síntesis breve usando solo el rol y tecnologías explícitas del texto (sin inventar logros ni años).
5. Para `skill_entries`: asigná `proficiency="unspecified"` por defecto. Usá `proficiency="proven"` SOLO si la habilidad tiene evidencia explícita en experiencias, logros o proyectos dentro del mismo texto.
6. Respetá el idioma original del CV."""


class ProfileImportError(RuntimeError):
    """Error al extraer texto de un PDF o generar el borrador de perfil."""


def extract_pdf_text_bytes(pdf_bytes: bytes) -> str:
    """Extrae texto legible de un PDF en memoria usando pypdf."""
    if not isinstance(pdf_bytes, (bytes, bytearray)) or len(pdf_bytes) == 0:
        raise ProfileImportError("El archivo PDF está vacío.")

    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ProfileImportError(
            "No está instalado 'pypdf' para leer archivos PDF."
        ) from exc

    try:
        reader = PdfReader(io.BytesIO(bytes(pdf_bytes)))
        pages_text: list[str] = []
        for page in reader.pages:
            extracted = page.extract_text() or ""
            if extracted.strip():
                pages_text.append(extracted.strip())
    except Exception as exc:
        raise ProfileImportError(f"El archivo PDF está corrupto o no se pudo leer: {exc}") from exc

    combined = "\n\n".join(pages_text).strip()
    if not combined:
        raise ProfileImportError(
            "El PDF no contiene texto extraíble (puede ser un documento escaneado sin OCR)."
        )
    return combined


def _build_warnings(profile: Profile, *, truncated: bool) -> list[str]:
    warnings: list[str] = []
    if truncated:
        warnings.append(
            f"El texto superó {MAX_IMPORT_CHARS} caracteres y fue recortado para el análisis."
        )
    if not profile.personal.email or "@" not in profile.personal.email:
        warnings.append("Revisá el email de contacto antes de guardar el perfil.")
    if not profile.summary_base.strip():
        warnings.append("No se detectó un resumen profesional; completalo manualmente.")
    if not profile.experience:
        warnings.append("No se detectaron experiencias laborales en el texto.")
    if not profile.education:
        warnings.append("No se detectó formación académica en el texto.")
    unspecified_count = sum(
        1 for entry in profile.skill_entries if entry.proficiency == "unspecified"
    )
    if unspecified_count > 0:
        warnings.append(
            f"{unspecified_count} skill(s) quedaron con proficiency 'unspecified' para revisión manual."
        )
    return warnings


def draft_profile_from_text(
    text: str,
    *,
    provider: str | None = None,
    model: str | None = None,
    client: LLMProvider | None = None,
) -> dict[str, Any]:
    """Genera un borrador de Profile v2 desde texto sin guardarlo en disco."""
    if not isinstance(text, str) or not text.strip():
        raise ProfileImportError("El texto del CV está vacío.")

    cleaned = text.strip()
    truncated = len(cleaned) > MAX_IMPORT_CHARS
    prompt_text = cleaned[:MAX_IMPORT_CHARS]

    try:
        if client is None:
            provider_name, model_name = resolve_provider(provider, model)
            llm_client = create_provider(provider_name)
        else:
            llm_client = client
            provider_name = getattr(client, "name", "") or (provider or "")
            model_name = (model or "").strip() or DEFAULT_MODELS.get(
                provider_name, "custom-model"
            )

        user_prompt = (
            "Extraé el perfil estructurado (Profile) del siguiente CV en texto plano.\n"
            "Recordá: no inventes datos ni marques skills como 'proven' sin evidencia explícita.\n\n"
            f"--- TEXTO DEL CV ---\n{prompt_text}\n--- FIN DEL TEXTO ---"
        )
        stage_result = run_structured_stage(
            "profile_import",
            schema=Profile,
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            client=llm_client,
            model=model_name,
            tool_name="submit_profile",
            tool_description="Devuelve el borrador de perfil estructurado extraído del CV.",
        )
        upgraded = upgrade_profile_to_v2(stage_result.data)
        validated = Profile.model_validate(upgraded.model_dump())
    except (StageError, ProviderError, ValidationError, ValueError) as exc:
        raise ProfileImportError(f"No se pudo generar el borrador de perfil: {exc}") from exc

    warnings = _build_warnings(validated, truncated=truncated)
    return {
        "ok": True,
        "profile": validated.model_dump(mode="json"),
        "warnings": warnings,
        "extracted_chars": len(text),
    }
