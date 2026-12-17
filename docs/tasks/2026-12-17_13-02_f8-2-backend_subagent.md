# F8.2 — Backend y Wrappers de Plantillas Typst

- **Tarea**: Implementación del catálogo de plantillas Typst (`src/templates.py`), 5 nuevos wrappers `.typ` basados en paquetes oficiales vendoreados de Typst Universe, integración en CLI/servidor/doctor y suite de pruebas ATS sobre las 6 plantillas.
- **Responsable**: Subagente — F8.2 Backend & Typst Templates Engineer
- **Modelo**: Gemini 4 Neon
- **Rama**: `feat/f8-2-typst-templates`
- **Inicio**: `2026-12-17 13:02`
- **Fin**: `2026-12-17 13:10`
- **Duración**: ~8 minutos

## Resumen de cambios

1. **Catálogo y resolución de plantillas (`src/templates.py`)**:
   - Se creó `TemplateEntry` (con `to_dict()`), `DEFAULT_TEMPLATE_ID = "silver-dev-cv"` y el catálogo `TEMPLATES` con las 6 plantillas oficiales vendoreadas:
     - `silver-dev-cv` (`templates/cv.typ`, `@preview/silver-dev-cv:1.0.2`, default)
     - `basic-resume` (`templates/basic-resume.typ`, `@preview/basic-resume:0.2.10`)
     - `modern-cv` (`templates/modern-cv.typ`, `@preview/modern-cv:0.10.0`)
     - `rendercv` (`templates/rendercv.typ`, `@preview/rendercv:0.3.0`)
     - `cv-soft-and-hard` (`templates/cv-soft-and-hard.typ`, `@preview/cv-soft-and-hard:0.1.0`)
     - `pro-academic-cv` (`templates/pro-academic-cv.typ`, `@preview/pro-academic-cv:0.1.1`)
   - Se implementaron `list_templates()`, `templates_as_dicts()` y `resolve_template()` (soporte por `None`/default, ID case-insensitive, ruta existente y error `ValueError` en español listando IDs disponibles).

2. **5 nuevos wrappers de plantillas Typst (`templates/`)**:
   - `templates/basic-resume.typ` (`@preview/basic-resume:0.2.10`)
   - `templates/modern-cv.typ` (`@preview/modern-cv:0.10.0`, usando contactos `custom` sin íconos Font Awesome para evitar glifos PUA corruptos en `pypdf` y sin foto raster)
   - `templates/rendercv.typ` (`@preview/rendercv:0.3.0`, con `links-show-external-link-icon: false` y `header-connections-show-icons: false`)
   - `templates/cv-soft-and-hard.typ` (`@preview/cv-soft-and-hard:0.1.0`, sin íconos raster/SVG y evitando el bug de `accent-color` en `styling`)
   - `templates/pro-academic-cv.typ` (`@preview/pro-academic-cv:0.1.1`)
   - Todos consumen `json("data.json")` con el mismo contrato que `templates/cv.typ` (`personal`, `lang`, `summary`, `experience`, `projects`, `skills`, `education`, `certifications`, `languages`, `references`, `schema`, `layout`), usan links contextuales (`LinkedIn`, `GitHub`, `Portfolio`, `Repo`, `Credencial`/`Credential`, `mailto:`), fuentes con fallback seguro en Windows y respetan el orden de lectura secuencial de una columna.

3. **Integración en CLI, Servidor HTTP y Doctor**:
   - `src/main.py`: `--template` ahora acepta ID o ruta `.typ` tanto en generación como en `rerender`; se resuelve mediante `resolve_template()` y se incluye `"template": template_id` en el JSON de resultado (`_write_result`).
   - `src/server.py`: nuevo endpoint `GET /api/templates` y reenvío de `--template` en `_handle_generate` y `_handle_rerender`.
   - `src/doctor.py`: `_check_template(root)` reporta la cantidad e IDs de plantillas Typst disponibles manteniendo `id="template"` y el contrato de estado `ok`/`error`.

4. **Tests y documentación**:
   - `tests/test_templates.py`: cobertura de `list_templates()`, `resolve_template()`, compilación + `verify_ats` parametrizado sobre las 6 plantillas (todas en 1 página A4 con `report.passed is True`), pruebas CLI (`--template basic-resume` y `rerender --template modern-cv`) y prueba de `GET /api/templates`.
   - `README.md` y `AGENTS.md`: documentado el catálogo de plantillas, `--template <id|ruta>` y `GET /api/templates`.

## Archivos creados / modificados

- Creado: `src/templates.py`
- Creado: `templates/basic-resume.typ`
- Creado: `templates/modern-cv.typ`
- Creado: `templates/rendercv.typ`
- Creado: `templates/cv-soft-and-hard.typ`
- Creado: `templates/pro-academic-cv.typ`
- Modificado: `src/main.py`
- Modificado: `src/server.py`
- Modificado: `src/doctor.py`
- Creado: `tests/test_templates.py`
- Modificado: `README.md`
- Modificado: `AGENTS.md`
- Creado: `docs/tasks/2026-12-17_13-02_f8-2-backend_subagent.md`

## Validaciones ejecutadas

- Verificación directa de las 6 plantillas con `render_cv_single_page` + `verify_ats` sobre el fixture estándar (`tests/conftest.py`):
  - `silver-dev-cv`: 1 página, `passed=True`, score `92/100`
  - `basic-resume`: 1 página, `passed=True`, score `92/100`
  - `modern-cv`: 1 página, `passed=True`, score `92/100`
  - `rendercv`: 1 página, `passed=True`, score `92/100`
  - `cv-soft-and-hard`: 1 página, `passed=True`, score `92/100`
  - `pro-academic-cv`: 1 página, `passed=True`, score `92/100`
- `.\.venv\Scripts\python.exe -m pytest tests/test_templates.py -v`: **10 passed in 2.06s**
- `.\.venv\Scripts\python.exe -m pytest` (suite completa): **322 passed in 19.15s**
