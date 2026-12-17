"""Diagnóstico del entorno, dependencias, proveedores y perfiles."""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.profiles import PROJECT_ROOT, ProfileStoreError, list_profiles
from src.providers import detect_ollama_models, ollama_base_url, provider_catalog
from src.render import typst_available
from src.schema import Profile
from src.templates import list_templates


def _check_python() -> dict[str, Any]:
    ver = sys.version_info
    version_str = f"{ver.major}.{ver.minor}.{ver.micro}"
    if (ver.major, ver.minor) >= (3, 11):
        return {
            "id": "python",
            "label": "Python >= 3.11",
            "status": "ok",
            "detail": f"Python {version_str} disponible.",
        }
    return {
        "id": "python",
        "label": "Python >= 3.11",
        "status": "error",
        "detail": f"Se requiere Python 3.11+ (actual: {version_str}).",
    }


def _check_typst() -> dict[str, Any]:
    has_pkg = importlib.util.find_spec("typst") is not None
    cli_path = shutil.which("typst")
    if has_pkg and cli_path:
        detail = f"Paquete Python 'typst' y CLI disponibles ({cli_path})."
    elif has_pkg:
        detail = "Paquete Python 'typst' disponible."
    elif cli_path or typst_available():
        detail = f"CLI 'typst' disponible ({cli_path or 'en PATH'})."
    else:
        return {
            "id": "typst",
            "label": "Typst",
            "status": "error",
            "detail": "No se encontró el paquete Python 'typst' ni el binario CLI 'typst'.",
        }
    return {
        "id": "typst",
        "label": "Typst",
        "status": "ok",
        "detail": detail,
    }


def _check_pypdf() -> dict[str, Any]:
    if importlib.util.find_spec("pypdf") is not None:
        return {
            "id": "pypdf",
            "label": "pypdf",
            "status": "ok",
            "detail": "Paquete 'pypdf' disponible para lectura y verificación de PDFs.",
        }
    return {
        "id": "pypdf",
        "label": "pypdf",
        "status": "error",
        "detail": "Falta el paquete 'pypdf'. Instalalo con pip install pypdf.",
    }


def _check_providers() -> dict[str, Any]:
    catalog = provider_catalog()
    available = catalog.get("available") or []
    if available:
        has_ollama = "ollama" in available
        cloud = [name for name in available if name != "ollama"]
        if cloud and has_ollama:
            detail = (
                f"Proveedores disponibles: {', '.join(cloud)} (API) y ollama (local)."
            )
        elif has_ollama:
            detail = "Proveedor local disponible: ollama (sin API key externa)."
        else:
            detail = f"API keys configuradas para: {', '.join(available)}."
        return {
            "id": "providers",
            "label": "Proveedores LLM",
            "status": "ok",
            "detail": detail,
        }
    return {
        "id": "providers",
        "label": "Proveedores LLM",
        "status": "warning",
        "detail": (
            "No hay API keys configuradas (OPENAI_API_KEY, ANTHROPIC_API_KEY, "
            "GEMINI_API_KEY, DEEPSEEK_API_KEY u OPENROUTER_API_KEY) ni Ollama activo."
        ),
    }


def _check_ollama() -> dict[str, Any]:
    url = ollama_base_url()
    cpus = os.cpu_count() or 0
    cpu_note = f"CPU: {cpus} núcleos" if cpus else "CPU: núcleos no detectados"
    available, models, _ = detect_ollama_models()
    if available:
        if models:
            preview = ", ".join(models[:4])
            extra = f" (+{len(models) - 4} más)" if len(models) > 4 else ""
            models_detail = f"{len(models)} modelo(s): {preview}{extra}"
        else:
            models_detail = "sin modelos descargados (corré `ollama pull qwen3:4b`)"
        return {
            "id": "ollama",
            "label": "Ollama (IA local)",
            "status": "ok",
            "detail": f"Ollama activo en {url} ({models_detail}; {cpu_note}).",
        }
    return {
        "id": "ollama",
        "label": "Ollama (IA local)",
        "status": "warning",
        "detail": (
            f"Ollama no detectado en {url} "
            f"(opcional para modo local/híbrido; {cpu_note})."
        ),
    }


def _check_profiles(root: Path) -> dict[str, Any]:
    try:
        entries = list_profiles(root)
    except ProfileStoreError as exc:
        return {
            "id": "profiles",
            "label": "Perfiles JSON",
            "status": "error",
            "detail": str(exc),
        }

    if not entries:
        return {
            "id": "profiles",
            "label": "Perfiles JSON",
            "status": "warning",
            "detail": "No hay perfiles en data/profile.json ni en data/profiles/*.json.",
        }

    invalid: list[str] = []
    for entry in entries:
        try:
            Profile.model_validate_json(entry.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, ValidationError) as exc:
            invalid.append(f"{entry.id}: {exc}")

    if invalid:
        return {
            "id": "profiles",
            "label": "Perfiles JSON",
            "status": "error",
            "detail": f"Perfil(es) inválido(s): {'; '.join(invalid)}",
        }

    return {
        "id": "profiles",
        "label": "Perfiles JSON",
        "status": "ok",
        "detail": f"{len(entries)} perfil(es) válido(s) encontrado(s).",
    }


def _check_template(root: Path) -> dict[str, Any]:
    template_path = root / "templates" / "cv.typ"
    available = list_templates(root)
    if template_path.is_file():
        ids = ", ".join(entry.id for entry in available)
        detail = (
            f"{len(available)} plantilla(s) Typst disponible(s) ({ids})."
            if available
            else f"Plantilla encontrada en {template_path.as_posix()}."
        )
        return {
            "id": "template",
            "label": "Plantillas Typst",
            "status": "ok",
            "detail": detail,
        }
    return {
        "id": "template",
        "label": "Plantillas Typst",
        "status": "error",
        "detail": f"Falta la plantilla requerida: {template_path.as_posix()}.",
    }


def run_doctor(root: Path | None = None) -> dict[str, Any]:
    """Ejecuta verificaciones de entorno y devuelve un reporte estructurado."""
    base_root = Path(root) if root is not None else PROJECT_ROOT
    checks = [
        _check_python(),
        _check_typst(),
        _check_pypdf(),
        _check_providers(),
        _check_ollama(),
        _check_profiles(base_root),
        _check_template(base_root),
    ]
    errors = sum(1 for item in checks if item["status"] == "error")
    warnings = sum(1 for item in checks if item["status"] == "warning")
    ok_count = sum(1 for item in checks if item["status"] == "ok")
    ok = errors == 0

    if ok and warnings == 0:
        summary = f"Entorno listo ({ok_count}/{len(checks)} verificaciones OK)."
    elif ok:
        summary = (
            f"Entorno operativo con {warnings} advertencia(s) "
            f"({ok_count}/{len(checks)} OK)."
        )
    else:
        summary = (
            f"Se detectaron {errors} error(es) y {warnings} advertencia(s) "
            f"({ok_count}/{len(checks)} OK)."
        )

    return {
        "ok": ok,
        "checks": checks,
        "summary": summary,
    }


def format_doctor_report(report: dict[str, Any]) -> str:
    """Formatea el reporte del doctor para salida legible en consola."""
    lines = ["Buildfy Doctor — Diagnóstico de entorno", ""]
    status_badges = {"ok": "[OK]", "warning": "[WARN]", "error": "[ERROR]"}
    for check in report.get("checks", []):
        badge = status_badges.get(check.get("status", ""), "[?]")
        lines.append(f"  {badge} {check.get('label')}: {check.get('detail')}")
    lines.append("")
    lines.append(report.get("summary", ""))
    return "\n".join(lines)
