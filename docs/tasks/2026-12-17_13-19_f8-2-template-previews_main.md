# [F8.2] Galería visual y vistas previas PNG reales de plantillas Typst

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 13:19 – 13:26 (duración aprox. 7 minutos)
- **Responsable:** Agente principal (coordinación paralela, integración y verificación integral)
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-template-previews`

## Qué se hizo

Se implementó la generación real de vistas previas PNG con Typst para las 6 plantillas oficiales y la galería visual interactiva en la interfaz web:

1. **Backend y generación PNG real** — delegado al subagente `F8.2 Previews Backend Engineer`:
   - Documentado en [2026-12-17_13-20_f8-2-previews-backend_subagent.md](2026-12-17_13-20_f8-2-previews-backend_subagent.md).
   - `render_cv_png()` en `src/render.py` (`typst.compile(..., format="png", ppi=144.0)`).
   - `preview_url`, `template_preview_path()` y `generate_template_previews()` en `src/templates.py`, generando los 6 archivos reales en `templates/previews/*.png`.
   - Endpoint `GET /api/templates/preview?id=<id>` en `src/server.py` con protección contra path traversal y `Cache-Control`.
   - Nuevos tests en `tests/test_templates.py`.

2. **Frontend (Galería de plantillas)** — delegado al subagente `F8.2 Previews Frontend Engineer`:
   - Documentado en [2026-12-17_13-20_f8-2-previews-frontend_subagent.md](2026-12-17_13-20_f8-2-previews-frontend_subagent.md).
   - Nuevo modal `TemplateGalleryDialog` (`frontend/src/components/template-gallery-dialog.tsx`) con grilla A4 de las 6 plantillas, vista ampliada (zoom) y selección con recompilación inmediata sin LLM cuando ya hay CV generado.
   - Botón `"Ver diseños"` en `BriefPanel` y botón de galería en `ProofPanel`, integrados en `App.tsx`.

## Validaciones ejecutadas

- **Suite Python completa**: `.\.venv\Scripts\python.exe -m pytest` → **326 passed** en 14.25s.
- **Lint y build del frontend** (en `frontend/`):
  - `npm.cmd run lint` (`oxlint`): **0 errors** (108 warnings preexistentes).
  - `npm.cmd run build` (`tsc -b && vite build`): exit code `0` (`✓ built in 1.12s`).
- **Verificación en vivo (`python -m src.server`)**:
  - `GET /api/templates` devolvió los 6 `preview_url`, los 6 `GET /api/templates/preview?id=...` respondieron `200 OK` con `Content-Type: image/png` y cabecera PNG válida, y `id=../etc` devolvió `404`.
