# F8.1 — Backend: Re-renderizado en tiempo real del CV generado sin regenerar con LLM

- **Responsable**: Subagente F8.1 Backend & CLI Engineer
- **Modelo**: Claude Opus 5.5
- **Rama**: `feat/f8-1-cv-live-editor`
- **Inicio**: `2026-12-16 12:36:00` (15:36:00 UTC)
- **Fin**: `2026-12-16 12:41:30` (15:41:30 UTC)
- **Duración**: ~5 minutos 30 segundos

## Qué se hizo

1. **Validación y utilidades de re-renderizado (`src/rerender.py`)**:
   - Se definió `RerenderError(ValueError)`, `RENDER_ONLY_KEYS = {"personal", "layout", "schema"}` y `format_validation_error(exc)` para formatear errores estructurales en español.
   - `parse_edited_cv(raw, schema)` descarta claves solo de renderizado y valida el objeto contra `TailoredCV` con `enabled_sections` del esquema activo.
   - `collect_profile_warnings(cv, profile, job_description, *, schema, match_report)` normaliza perfiles v1/v2 y reutiliza `validate_against_profile` sobre una copia profunda para reportar desvíos frente al perfil sin bloquear la compilación ni mutar el CV editado.
   - `new_warnings(edited_warnings, baseline_warnings)` filtra únicamente las advertencias nuevas respecto al CV original preservando orden y deduplicando.

2. **Subcomando CLI `rerender` y contrato `--result-json` (`src/main.py`)**:
   - `_write_result(...)` incorpora `"cv": cv.model_dump(mode="json")` y `"manual_edit": manual_edit` (`None` en generación normal).
   - Se incorporó el subcomando `python -m src.main rerender` (`_build_rerender_parser`, `_run_rerender_command`) con soporte para `--cv`, `--job`, `--out`, `--profile`, `--template`, `--schema`, `--sections`, `--tech-links`/`--no-tech-links`, `--company-json`, `--base-result`, `--keep-json`, `--progress` y `--result-json`.
   - Emite eventos `--progress` usando exclusivamente las etapas `loading`, `rendering`, `ats` y `done`, preserva `job_analysis` y `match_report` desde `--base-result`, recompila a 1 página con `render_cv_single_page`, filtra keywords presentes y verifica ATS técnico con códigos de salida `0` (pass), `1` (ATS falló) y `2` (error / edición inválida), sin invocar al LLM.

3. **Endpoint HTTP/SSE (`src/server.py`)**:
   - Se agregó la ruta `POST /api/rerender` (`_handle_rerender`) y el helper compartido `_append_schema_and_profile_flags`.
   - Valida el cuerpo JSON (`cv` dict y `jobText` no vacío), ejecuta `python -m src.main rerender` con archivos temporales (`cv.json`, `job.txt`, y opcionales `company.json` / `base-result.json`), transmite eventos SSE `progress` y `result`, y solo reemplaza `_PENDING_PDF_PATH` / limpia `_SAVED_PDF_PATH` si el re-renderizado tiene éxito (conservando la preview previa ante error).

4. **Tests y documentación (`tests/test_rerender.py`, `README.md`, `AGENTS.md`)**:
   - Se creó `tests/test_rerender.py` con guardia que prohíbe llamadas al LLM y cobertura de edición de resumen, rechazo de estructura inválida (exit 2), advertencias con `--base-result`, descarte de claves solo de renderizado en `parse_edited_cv`, presencia de `cv` y `manual_edit: None` en generación normal, y validación/preservación de preview en `POST /api/rerender`.
   - Se documentó el flujo `rerender` en `README.md` y el contrato en `AGENTS.md`.

## Archivos creados y modificados

- `src/rerender.py` (creado)
- `src/main.py` (modificado)
- `src/server.py` (modificado)
- `tests/test_rerender.py` (creado)
- `README.md` (modificado)
- `AGENTS.md` (modificado)
- `docs/tasks/2026-12-16_12-36_f8-1-backend_subagent.md` (creado)

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest tests/test_rerender.py tests/test_cli.py tests/test_server_pdf.py` -> **34 passed**.
