# [F8.2] Múltiples plantillas Typst de CV y selector de diseño

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 13:00 – 13:13 (duración aprox. 13 minutos)
- **Responsable:** Agente principal (vendoring de paquetes Typst Universe, coordinación paralela y verificación integral)
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-typst-templates`
- **Tarjeta Trello:** `[F8.2] Múltiples plantillas Typst de CV y selector de diseño` (`https://trello.com/c/fVKYYM3L`)

## Qué se hizo

1. **Vendoring offline de paquetes oficiales de Typst Universe (`templates/vendor/typst/packages/preview/`)**:
   - Se descargaron los 5 paquetes oficiales solicitados por el usuario junto con sus dependencias transitivas para compilación 100% offline:
     - `basic-resume:0.2.10`
     - `modern-cv:0.10.0` (deps: `fontawesome:0.6.0`, `linguify:0.5.0`)
     - `cv-soft-and-hard:0.1.0`
     - `rendercv:0.3.0`
     - `pro-academic-cv:0.1.1` (dep: `cuti:0.4.0`)
   - Se conservó `silver-dev-cv:1.0.2` (`templates/cv.typ`) como plantilla por defecto.

2. **Backend y wrappers Typst** — delegado al subagente `F8.2 Backend & Typst Templates Engineer`:
   - Documentado en [2026-12-17_13-02_f8-2-backend_subagent.md](2026-12-17_13-02_f8-2-backend_subagent.md).
   - Creación de `src/templates.py`, los 5 wrappers `.typ` en `templates/`, integración de `--template <id|ruta>` en `src/main.py` (generación + `rerender`), endpoint `GET /api/templates` y reenvío de `template` en `src/server.py`, check en `src/doctor.py`, suite `tests/test_templates.py`, y actualización de `README.md` y `AGENTS.md`.

3. **Frontend y cambio rápido sin LLM** — delegado al subagente `F8.2 Frontend Engineer`:
   - Documentado en [2026-12-17_13-02_f8-2-frontend_subagent.md](2026-12-17_13-02_f8-2-frontend_subagent.md).
   - Tipos `CvTemplateOption`/`TemplatesResponse`, `listTemplates()` en `browser-api.ts`, selector de plantilla en `BriefPanel`, selector rápido en `ProofPanel` para cambiar de plantilla sin volver a llamar al LLM (vía `rerender`), e integración en `App.tsx`.

## Validaciones ejecutadas

- **Suite Python completa**: `.\.venv\Scripts\python.exe -m pytest` → **322 passed** en 14.04s (incluyendo los 10 tests de `tests/test_templates.py` con compilación y `verify_ats` en las 6 plantillas).
- **Lint y build del frontend** (en `frontend/`):
  - `npm.cmd run lint` (`oxlint`): **0 errors** (108 warnings preexistentes).
  - `npm.cmd run build` (`tsc -b && vite build`): exit code `0` (`✓ built in 1.41s`).
- **Verificación end-to-end en modo web (`python -m src.server`, sin API keys)**:
  - `GET /api/templates` → 6 plantillas (`silver-dev-cv`, `basic-resume`, `modern-cv`, `rendercv`, `cv-soft-and-hard`, `pro-academic-cv`).
  - `POST /api/rerender` para las 5 plantillas nuevas → todas devolvieron `ok=true`, `ats_passed=True`, `score=98`, `llm_called=False` y `result.template` coincidente.
