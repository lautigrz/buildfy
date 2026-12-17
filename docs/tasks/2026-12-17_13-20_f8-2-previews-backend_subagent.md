# F8.2 — Previews PNG de Plantillas Typst (Backend y Generación)

- **Tarea**: Implementación de compilación PNG de plantillas Typst (`render_cv_png`), catálogo con `preview_url`, generación de las 6 vistas previas PNG reales en `templates/previews/`, endpoint HTTP `GET /api/templates/preview` y pruebas automatizadas.
- **Responsable**: Subagente — F8.2 Previews Backend Engineer
- **Modelo**: Gemini 4 Neon
- **Rama**: `feat/f8-2-template-previews`
- **Inicio**: `2026-12-17 13:20`
- **Fin**: `2026-12-17 13:24`
- **Duración**: ~4 minutos

## Resumen de cambios

1. **Renderizado a PNG (`src/render.py`)**:
   - Se agregó `render_cv_png(data, out_path, template_path, *, ppi=144.0) -> Path` junto con los helpers `_compile_png_with_python` y `_compile_png_with_cli` (fallback a CLI de Typst).
   - Valida `template_path.is_file()`, prepara el directorio temporal con `_prepare_workdir`, resuelve `_package_path(template_path)` y compila con `typst.compile(..., format="png", ppi=ppi)` tomando la primera página si el resultado es `list[bytes]`.

2. **Catálogo y generación de vistas previas (`src/templates.py`)**:
   - Se incorporó `"preview_url": f"/api/templates/preview?id={self.id}"` en `TemplateEntry.to_dict()`.
   - Se agregó `template_preview_path(template_id, root=None)` con validación estricta (case-insensitive) contra `_TEMPLATES_BY_ID` para evitar path traversal.
   - Se agregó `_build_preview_payload(root=None)` basado en el perfil ficticio *Lucía Fernández* (`tests/fixtures/profile.json` + modelos `Personal` y `TailoredCV` + `resolve_schema("it")`) y `generate_template_previews(root=None, *, ppi=144.0)` con soporte `python -m src.templates`.
   - Se ejecutó la generación real de los 6 PNGs en `templates/previews/`.

3. **Endpoint HTTP (`src/server.py`)**:
   - Se agregó la ruta `GET /api/templates/preview?id=<template_id>` manejada por `_handle_template_preview`.
   - Devuelve `200 OK` con `Content-Type: image/png`, `Content-Length` y `Cache-Control: public, max-age=3600`, o `404` JSON ante IDs inexistentes / path traversal o archivos faltantes.

4. **Tests (`tests/test_templates.py`)**:
   - Verificación de `preview_url` en `templates_as_dicts()` y `GET /api/templates`.
   - Validación de existencia, tamaño (> 10 KB) y cabecera mágica PNG (`\x89PNG\r\n\x1a\n`) para los 6 archivos en `templates/previews/`.
   - Pruebas de `template_preview_path` (case-insensitive y rechazo de IDs inválidos / `../etc`), `render_cv_png` y `GET /api/templates/preview` (`200` válido y `404` ante entradas inválidas).

## Archivos creados / modificados

- Modificado: `src/render.py`
- Modificado: `src/templates.py`
- Modificado: `src/server.py`
- Creado: `templates/previews/silver-dev-cv.png` (336,439 bytes)
- Creado: `templates/previews/basic-resume.png` (303,182 bytes)
- Creado: `templates/previews/modern-cv.png` (347,504 bytes)
- Creado: `templates/previews/rendercv.png` (328,102 bytes)
- Creado: `templates/previews/cv-soft-and-hard.png` (314,189 bytes)
- Creado: `templates/previews/pro-academic-cv.png` (325,369 bytes)
- Modificado: `tests/test_templates.py`
- Creado: `docs/tasks/2026-12-17_13-20_f8-2-previews-backend_subagent.md`

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m src.templates`: generó los 6 PNGs reales en `templates/previews/` (> 300 KB cada uno, cabecera PNG válida).
- `.\.venv\Scripts\python.exe -m pytest tests/test_templates.py tests/test_render.py -v`: **20 passed in 2.86s**.
