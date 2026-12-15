# F7.2 — Backend: Editor visual de CV Madre v2 e importador asistido desde PDF/texto

- **Responsable**: Subagente F7.2 Backend Engineer
- **Modelo**: Gemini 4 Neon (Medium)
- **Rama**: `feat/f7-2-profile-editor-backend`
- **Inicio**: `2026-12-15 14:50:43` (17:50:43 UTC)
- **Fin**: `2026-12-15 14:54:00` (17:54:00 UTC)
- **Duración**: ~3 minutos

## Qué se hizo

1. **CRUD y validación de perfiles (`src/profiles.py`)**:
   - `read_profile_data(identifier, root)`: resuelve el perfil, lo valida contra `Profile` y retorna `(ProfileEntry, dict)`.
   - `validate_profile_data(data)`: valida contra `Profile.model_validate` y devuelve `{"ok", "errors", "profile"}` con errores estructurados por campo.
   - `save_profile_data(data, identifier, filename, upgrade_v2, root)`: valida el perfil, aplica `upgrade_profile_to_v2` para asignar IDs estables y `evidence_ids`, guarda JSON formateado (sobrescribiendo si hay `identifier` o creando nombre único en `data/profiles/` si es nuevo) y devuelve `(ProfileEntry, saved_dict)`.

2. **Importador asistido desde PDF o texto (`src/profile_importer.py`)**:
   - `extract_pdf_text_bytes(pdf_bytes)`: extrae texto de PDFs con `pypdf.PdfReader`, lanzando `ProfileImportError` claro ante PDF vacío, corrupto o sin texto extraíble.
   - `draft_profile_from_text(text, provider, model, client)`: ejecuta `run_structured_stage` con esquema `Profile` y prompt estricto anti-invención (`proficiency="unspecified"` por defecto, `"proven"` solo con evidencia explícita), normaliza con `upgrade_profile_to_v2` y retorna borrador + advertencias sin escribir en disco.

3. **Doctor de entorno (`src/doctor.py` + `src/main.py`)**:
   - `run_doctor(root)` verifica Python >= 3.11, Typst (paquete o CLI), `pypdf`, proveedores LLM (`provider_catalog()`), validez de perfiles JSON y existencia de `templates/cv.typ`.
   - `src/main.py` incorpora el flag `--doctor` y el subcomando `doctor` (con soporte para `--result-json`), devolviendo código `0` si `ok` o `1` si hay errores.

4. **Endpoints HTTP (`src/server.py`)**:
   - `GET /api/profiles/detail?id=<id>`
   - `POST /api/profiles/validate`
   - `POST /api/profiles/save`
   - `POST /api/profiles/import-draft`
   - `GET /api/doctor`

5. **Tests**:
   - Ampliación de `tests/test_profiles.py` y `tests/test_server_pdf.py`.
   - Nuevos tests en `tests/test_profile_importer.py` y `tests/test_doctor.py`.
   - Validación completa con `e:\workspace-python\buildfy\.venv\Scripts\python.exe -m pytest`: **298 passed in 15.01s**.

## Archivos creados y modificados

- `src/profiles.py` (modificado)
- `src/profile_importer.py` (creado)
- `src/doctor.py` (creado)
- `src/main.py` (modificado)
- `src/server.py` (modificado)
- `tests/test_profiles.py` (modificado)
- `tests/test_profile_importer.py` (creado)
- `tests/test_doctor.py` (creado)
- `tests/test_server_pdf.py` (modificado)
- `docs/tasks/2026-12-15_14-53_f7-2-profile-editor-backend_subagent.md` (creado)
