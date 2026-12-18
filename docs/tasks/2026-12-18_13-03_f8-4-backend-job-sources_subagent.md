# Tarea F8.4 — Backend Explorador de Ofertas LATAM / Argentina (`src/job_sources`)

- **Realizada por**: Subagente Backend F8.4 (`self`)
- **Modelo**: Gemini 3.1 Pro (heredado del agente principal)
- **Rama**: `feat/f8-4-job-explorer`
- **Inicio**: 2026-12-18 13:03 (-03:00)
- **Fin**: 2026-12-18 13:10 (-03:00)
- **Duración aproximada**: ~7 minutos

## Qué se hizo

Se implementó el backend completo de la feature F8.4 ("Explorador de ofertas LATAM / Argentina vía APIs públicas y pre-análisis directo") usando únicamente la librería estándar de Python y `pydantic` v2 (sin agregar dependencias nuevas), sin modificar archivos bajo `frontend/`.

1. **Paquete extensible `src/job_sources/`**:
   - `models.py`: modelos Pydantic (`CuratedAtsBoard`, `JobSourceDescriptor`, `JobSearchQuery`, `ExternalJobListing`, `SourceFetchStatus`, `JobSearchResponse`).
   - `http.py`: cliente `HttpClient` con validación de URLs públicas (bloqueo de esquemas no HTTP(S) y direcciones privadas/loopback), límite de descarga de 4 MB, `User-Agent: buildfy/0.1 (local desktop)` y manejo tipado de HTTP 429 (`SourceRateLimitError`) y otros errores (`SourceHttpError`).
   - `cache.py`: `JobSourceCache` con escritura atómica en `.cache/job_sources/<source>/<sha256>.json`, vencimiento TTL y archivo `_meta.json` para aplicar enfriamiento mínimo (`min_interval_seconds`) incluso con `force_refresh=True`.
   - `base.py`: clase abstracta `JobSourceAdapter` y utilidades compartidas (`html_to_clean_text`, `sanitize_public_url`, `infer_regions`, `infer_modality`, `matches_query`).
   - `curated_boards.py`: lista curada de 14 tableros públicos de Greenhouse y Lever con `company_url` oficial y función `resolve_ats_boards` con validación de slugs.
   - `adapters/`: 8 adaptadores implementados (`remotive.py`, `himalayas.py`, `remoteok.py`, `getonboard.py`, `greenhouse.py`, `lever.py`, `jooble.py`, `adzuna.py`) más `__init__.py`.
   - `registry.py`: `JobSourceRegistry` con ejecución paralela vía `ThreadPoolExecutor`, aislamiento de fallos parciales, reporte claro de variables de entorno faltantes, deduplicación priorizando descripciones completas sobre extractos y ordenamiento regional (Argentina > LATAM > Remoto Global > descripción completa > fecha).
   - `__init__.py`: exportaciones públicas del paquete.

2. **Integración CLI (`src/main.py`)**:
   - Subcomando `jobs` con soporte para `--list-sources`, `--query`, `--region`, `--modality`, `--sources`, `--ats-board`, `--limit`, `--force-refresh` y `--json`.

3. **Integración servidor HTTP (`src/server.py`)**:
   - `GET /api/jobs/sources` devolviendo `sources` y `curated_boards`.
   - `POST /api/jobs/search` aceptando tanto `camelCase` (`atsBoards`, `forceRefresh`) como `snake_case` (`ats_boards`, `force_refresh`) y devolviendo `JobSearchResponse`.

4. **Configuración (`.env.example`)**:
   - Variables opcionales comentadas para `HIMALAYAS_API_KEY`, `JOOBLE_API_KEY`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` y `ADZUNA_COUNTRY`.

## Archivos creados y modificados

### Creados
- `src/job_sources/__init__.py`
- `src/job_sources/models.py`
- `src/job_sources/http.py`
- `src/job_sources/cache.py`
- `src/job_sources/base.py`
- `src/job_sources/curated_boards.py`
- `src/job_sources/registry.py`
- `src/job_sources/adapters/__init__.py`
- `src/job_sources/adapters/remotive.py`
- `src/job_sources/adapters/himalayas.py`
- `src/job_sources/adapters/remoteok.py`
- `src/job_sources/adapters/getonboard.py`
- `src/job_sources/adapters/greenhouse.py`
- `src/job_sources/adapters/lever.py`
- `src/job_sources/adapters/jooble.py`
- `src/job_sources/adapters/adzuna.py`
- `tests/test_job_sources.py`
- `tests/test_server_jobs.py`
- `docs/tasks/2026-12-18_13-03_f8-4-backend-job-sources_subagent.md`

### Modificados
- `src/main.py` (subcomando `jobs`)
- `src/server.py` (rutas `GET /api/jobs/sources` y `POST /api/jobs/search`)
- `.env.example` (variables opcionales comentadas)

## Validaciones ejecutadas

- `.venv\Scripts\python.exe -m pytest tests/test_job_sources.py tests/test_server_jobs.py`: **15 passed in 0.48s**.
- `.venv\Scripts\python.exe -m pytest tests/test_cli.py tests/test_server_pdf.py`: **28 passed in 7.68s**.
