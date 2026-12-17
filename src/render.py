"""Compilación de la plantilla Typst a PDF."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TEMPLATE_NAME = "cv.typ"
DATA_NAME = "data.json"
PDF_NAME = "cv.pdf"

LAYOUT_PRESETS: tuple[dict[str, float], ...] = (
    {},
    {
        "font_size": 10.0,
        "leading": 0.58,
        "spacing": 0.72,
        "margin_x": 1.4,
        "margin_y": 1.2,
    },
    {
        "font_size": 9.5,
        "leading": 0.55,
        "spacing": 0.62,
        "margin_x": 1.25,
        "margin_y": 1.1,
    },
    {
        "font_size": 9.0,
        "leading": 0.52,
        "spacing": 0.56,
        "margin_x": 1.1,
        "margin_y": 1.0,
    },
)


@dataclass
class FitResult:
    data: dict[str, Any]
    page_count: int
    adjustments: list[str] = field(default_factory=list)


class RenderError(RuntimeError):
    """Error al compilar la plantilla Typst."""


def typst_available() -> bool:
    import importlib.util

    return importlib.util.find_spec("typst") is not None or shutil.which("typst") is not None


def _flatten_bullet(bullet: Any) -> str:
    if isinstance(bullet, str):
        return bullet
    if hasattr(bullet, "text") and isinstance(bullet.text, str):
        return bullet.text
    if isinstance(bullet, dict) and isinstance(bullet.get("text"), str):
        return bullet["text"]
    return str(bullet)


def _serialize_for_typst(data: dict[str, Any]) -> dict[str, Any]:
    """Serializa el payload para ``cv.typ`` aplanando ``TailoredBullet`` a texto plano."""
    serialized = copy.deepcopy(data)
    for section_key in ("experience", "projects"):
        entries = serialized.get(section_key)
        if not isinstance(entries, list):
            continue
        normalized_entries: list[Any] = []
        for entry in entries:
            if hasattr(entry, "model_dump"):
                entry = entry.model_dump()
            if isinstance(entry, dict) and isinstance(entry.get("bullets"), list):
                entry = {
                    **entry,
                    "bullets": [_flatten_bullet(b) for b in entry["bullets"]],
                }
            normalized_entries.append(entry)
        serialized[section_key] = normalized_entries
    return serialized


def _prepare_workdir(workdir: Path, template: Path, data: dict[str, Any]) -> Path:
    typ_file = workdir / TEMPLATE_NAME
    shutil.copyfile(template, typ_file)
    data_file = workdir / DATA_NAME
    typst_data = _serialize_for_typst(data)
    data_file.write_text(
        json.dumps(typst_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return typ_file


def _package_path(template_path: Path) -> Path | None:
    candidate = template_path.parent / "vendor" / "typst" / "packages"
    return candidate if candidate.is_dir() else None


def _compile_with_python(
    typ_file: Path,
    pdf_file: Path,
    root: Path,
    package_path: Path | None,
) -> None:
    import inspect

    import typst

    try:
        parameters = inspect.signature(typst.compile).parameters
    except (TypeError, ValueError):
        parameters = {}
    options: dict[str, str] = {}
    if package_path is not None and "package_path" in parameters:
        options["package_path"] = str(package_path)
    typst.compile(
        str(typ_file),
        output=str(pdf_file),
        root=str(root),
        **options,
    )


def _compile_with_cli(
    typ_file: Path,
    pdf_file: Path,
    root: Path,
    package_path: Path | None,
) -> None:
    executable = shutil.which("typst")
    if executable is None:
        raise RenderError("El CLI de Typst no está instalado.")
    command = [
        executable,
        "compile",
        str(typ_file),
        str(pdf_file),
        "--root",
        str(root),
    ]
    if package_path is not None:
        command.extend(["--package-path", str(package_path)])
    process = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if process.returncode != 0:
        message = (process.stderr or process.stdout or "").strip()
        raise RenderError(message or "Typst devolvió un error sin mensaje.")


def _compile_png_with_python(
    typ_file: Path,
    root: Path,
    package_path: Path | None,
    *,
    ppi: float = 144.0,
) -> bytes:
    import inspect

    import typst

    try:
        parameters = inspect.signature(typst.compile).parameters
    except (TypeError, ValueError):
        parameters = {}
    options: dict[str, Any] = {
        "root": str(root),
        "format": "png",
        "ppi": ppi,
    }
    if package_path is not None and "package_path" in parameters:
        options["package_path"] = str(package_path)

    raw = typst.compile(str(typ_file), **options)
    page_bytes = raw[0] if isinstance(raw, list) else raw
    if not isinstance(page_bytes, (bytes, bytearray)) or len(page_bytes) == 0:
        raise RenderError("Typst no devolvió bytes PNG válidos.")
    return bytes(page_bytes)


def _compile_png_with_cli(
    typ_file: Path,
    png_file: Path,
    root: Path,
    package_path: Path | None,
    *,
    ppi: float = 144.0,
) -> None:
    executable = shutil.which("typst")
    if executable is None:
        raise RenderError("El CLI de Typst no está instalado.")
    command = [
        executable,
        "compile",
        str(typ_file),
        str(png_file),
        "--format",
        "png",
        "--ppi",
        str(ppi),
        "--pages",
        "1",
        "--root",
        str(root),
    ]
    if package_path is not None:
        command.extend(["--package-path", str(package_path)])
    process = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if process.returncode != 0:
        message = (process.stderr or process.stdout or "").strip()
        raise RenderError(message or "Typst devolvió un error sin mensaje.")


def render_cv_png(
    data: dict[str, Any],
    out_path: Path,
    template_path: Path,
    *,
    ppi: float = 144.0,
) -> Path:
    """Renderiza la primera página de ``data`` con la plantilla indicada a PNG."""
    template_path = Path(template_path)
    out_path = Path(out_path)

    if not template_path.is_file():
        raise RenderError(f"No existe la plantilla: {template_path}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    package_path = _package_path(template_path)

    with tempfile.TemporaryDirectory(prefix="cv-agent-png-") as tmp:
        workdir = Path(tmp)
        typ_file = _prepare_workdir(workdir, template_path, data)
        png_file = workdir / "cv.png"

        errors: list[str] = []
        compiled = False

        try:
            png_bytes = _compile_png_with_python(
                typ_file, workdir, package_path, ppi=ppi
            )
            png_file.write_bytes(png_bytes)
            compiled = True
        except ImportError:
            errors.append("Paquete Python 'typst' no disponible.")
        except Exception as exc:
            errors.append(f"typst.compile: {exc}")

        if not compiled:
            try:
                _compile_png_with_cli(
                    typ_file, png_file, workdir, package_path, ppi=ppi
                )
                compiled = True
            except RenderError as exc:
                errors.append(f"typst CLI: {exc}")

        if not compiled or not png_file.is_file() or png_file.stat().st_size == 0:
            detail = " | ".join(error for error in errors if error)
            raise RenderError(detail or "No se pudo generar el PNG.")

        shutil.copyfile(png_file, out_path)

    return out_path


def render_cv(data: dict[str, Any], out_path: Path, template_path: Path) -> Path:
    """Renderiza ``data`` con la plantilla indicada y devuelve la ruta del PDF."""
    template_path = Path(template_path)
    out_path = Path(out_path)

    if not template_path.is_file():
        raise RenderError(f"No existe la plantilla: {template_path}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    package_path = _package_path(template_path)

    with tempfile.TemporaryDirectory(prefix="cv-agent-") as tmp:
        workdir = Path(tmp)
        typ_file = _prepare_workdir(workdir, template_path, data)
        pdf_file = workdir / PDF_NAME

        errors: list[str] = []
        compiled = False

        try:
            _compile_with_python(typ_file, pdf_file, workdir, package_path)
            compiled = True
        except ImportError:
            errors.append("Paquete Python 'typst' no disponible.")
        except Exception as exc:
            errors.append(f"typst.compile: {exc}")

        if not compiled:
            try:
                _compile_with_cli(typ_file, pdf_file, workdir, package_path)
                compiled = True
            except RenderError as exc:
                errors.append(f"typst CLI: {exc}")

        if not compiled or not pdf_file.is_file() or pdf_file.stat().st_size == 0:
            detail = " | ".join(error for error in errors if error)
            raise RenderError(detail or "No se pudo generar el PDF.")

        shutil.copyfile(pdf_file, out_path)

    return out_path

def _pdf_pages(path: Path) -> int:
    from pypdf import PdfReader

    return len(PdfReader(str(path)).pages)


def _trim_list(data: dict[str, Any], key: str, limit: int) -> bool:
    items = data.get(key) or []
    if len(items) <= limit:
        return False
    data[key] = items[:limit]
    return True


def _trim_bullets(data: dict[str, Any], key: str, limit: int) -> bool:
    changed = False
    for item in data.get(key) or []:
        bullets = item.get("bullets") or []
        if len(bullets) > limit:
            item["bullets"] = bullets[:limit]
            changed = True
    return changed


def _keep_latest_experience(data: dict[str, Any]) -> bool:
    items = data.get("experience") or []
    if len(items) <= 1:
        return False
    data["experience"] = items[:1]
    return True


TRANSFORMS: tuple[tuple[str, Any], ...] = (
    ("reducir proyectos a 3", lambda data: _trim_list(data, "projects", 3)),
    ("reducir proyectos a 2", lambda data: _trim_list(data, "projects", 2)),
    ("reducir proyectos a 1", lambda data: _trim_list(data, "projects", 1)),
    ("reducir certificaciones a 3", lambda data: _trim_list(data, "certifications", 3)),
    ("reducir certificaciones a 2", lambda data: _trim_list(data, "certifications", 2)),
    ("reducir certificaciones a 1", lambda data: _trim_list(data, "certifications", 1)),
    ("reducir referencias a 2", lambda data: _trim_list(data, "references", 2)),
    ("reducir referencias a 1", lambda data: _trim_list(data, "references", 1)),
    ("reducir bullets de proyectos a 3", lambda data: _trim_bullets(data, "projects", 3)),
    ("reducir bullets de proyectos a 2", lambda data: _trim_bullets(data, "projects", 2)),
    ("reducir bullets de proyectos a 1", lambda data: _trim_bullets(data, "projects", 1)),
    ("reducir bullets de experiencia a 4", lambda data: _trim_bullets(data, "experience", 4)),
    ("reducir bullets de experiencia a 3", lambda data: _trim_bullets(data, "experience", 3)),
    ("reducir experiencia a 3 puestos", lambda data: _trim_list(data, "experience", 3)),
    ("reducir experiencia a 2 puestos", lambda data: _trim_list(data, "experience", 2)),
    ("quitar sección de proyectos", lambda data: _trim_list(data, "projects", 0)),
    ("quitar sección de certificaciones", lambda data: _trim_list(data, "certifications", 0)),
    ("quitar sección de referencias", lambda data: _trim_list(data, "references", 0)),
    ("conservar solo el puesto más reciente", _keep_latest_experience),
)


def _candidate(base: dict[str, Any], level: int, transforms: list[str]) -> dict[str, Any]:
    data = copy.deepcopy(base)
    selected = set(transforms)
    for label, action in TRANSFORMS:
        if label in selected:
            action(data)
    if level > 0:
        data["layout"] = dict(LAYOUT_PRESETS[level])
    return data


def render_cv_single_page(
    data: dict[str, Any],
    out_path: Path,
    template_path: Path,
) -> FitResult:
    """Renderiza y ajusta el CV para que no supere una página A4."""
    base = copy.deepcopy(data)
    candidates: list[tuple[dict[str, Any], list[str]]] = []

    for level in range(len(LAYOUT_PRESETS)):
        adjustments = [] if level == 0 else [f"compactar layout {level}"]
        candidates.append((_candidate(base, level, []), adjustments))

    applied: list[str] = []
    for label, action in TRANSFORMS:
        if not action(base):
            continue
        applied.append(label)
        for level in range(len(LAYOUT_PRESETS) - 1):
            adjustments = list(applied)
            if level > 0:
                adjustments.append(f"compactar layout {level}")
            candidates.append((_candidate(base, level, applied), adjustments))

    if applied:
        candidates.append(
            (
                _candidate(base, len(LAYOUT_PRESETS) - 1, applied),
                [*applied, f"compactar layout {len(LAYOUT_PRESETS) - 1}"],
            )
        )

    for candidate, adjustments in candidates:
        render_cv(candidate, out_path, template_path)
        pages = _pdf_pages(out_path)
        if pages == 1:
            return FitResult(
                data=candidate,
                page_count=pages,
                adjustments=adjustments,
            )

    raise RenderError(
        "El CV no entra en una página A4 ni siquiera recortando proyectos, "
        "certificaciones y puestos. Reducí el perfil o el resumen."
    )
