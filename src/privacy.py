"""Redacción de datos personales identificables (PII) antes de enviarlos a LLMs."""

from __future__ import annotations

import json
import re
from typing import Any

from src.schema import Personal, Profile


def redact_profile_for_llm(profile: Profile) -> dict[str, Any]:
    """Devuelve una copia serializable del perfil con PII reemplazada por placeholders.

    Conserva ubicación, disponibilidad y toda la información profesional/académica
    necesaria para redactar y auditar el CV, sin exponer datos de contacto ni
    nombres personales al proveedor LLM.
    """
    data: dict[str, Any] = profile.model_dump(mode="json")

    personal = data.get("personal")
    if isinstance(personal, dict):
        personal["name"] = "[CANDIDATO]"
        personal["email"] = "[EMAIL]"
        personal["phone"] = None
        personal["linkedin"] = None
        personal["github"] = None
        personal["portfolio"] = None

    references = data.get("references")
    if isinstance(references, list):
        for ref in references:
            if not isinstance(ref, dict):
                continue
            ref["name"] = "[REFERENCIA]"
            if ref.get("contact"):
                ref["contact"] = "[CONTACTO]"

    return data


def redact_profile_json_for_llm(profile: Profile) -> str:
    """Serializa el perfil redactado a JSON legible para prompts de LLM."""
    return json.dumps(redact_profile_for_llm(profile), ensure_ascii=False, indent=2)


def _replace_ci(text: str, target: str, placeholder: str) -> str:
    cleaned = target.strip()
    if not cleaned:
        return text
    return re.sub(re.escape(cleaned), placeholder, text, flags=re.IGNORECASE)


def _url_variants(raw_url: str | None) -> list[str]:
    if not raw_url or not raw_url.strip():
        return []
    cleaned = raw_url.strip()
    variants = [cleaned]
    without_scheme = re.sub(r"^https?://", "", cleaned, flags=re.IGNORECASE).rstrip("/")
    if without_scheme and without_scheme != cleaned and len(without_scheme) >= 6:
        variants.append(without_scheme)
    return variants


def redact_text_pii(text: str, personal: Personal) -> str:
    """Enmascara PII del candidato en texto libre (por ejemplo texto extraído de PDF)."""
    if not text:
        return text

    result = text

    if personal.email and personal.email.strip():
        result = _replace_ci(result, personal.email, "[EMAIL]")

    if personal.phone and personal.phone.strip():
        result = _replace_ci(result, personal.phone, "[TELEFONO]")
        compact_phone = re.sub(r"[\s\-()]+", "", personal.phone)
        digits = re.sub(r"\D+", "", personal.phone)
        if len(digits) >= 6:
            if compact_phone and compact_phone != personal.phone.strip():
                result = _replace_ci(result, compact_phone, "[TELEFONO]")
            if digits != compact_phone:
                result = _replace_ci(result, digits, "[TELEFONO]")

    for variant in _url_variants(personal.linkedin):
        result = _replace_ci(result, variant, "[LINKEDIN]")

    for variant in _url_variants(personal.github):
        result = _replace_ci(result, variant, "[GITHUB]")

    for variant in _url_variants(personal.portfolio):
        result = _replace_ci(result, variant, "[PORTFOLIO]")

    if personal.name and personal.name.strip():
        result = _replace_ci(result, personal.name, "[CANDIDATO]")

    return result
