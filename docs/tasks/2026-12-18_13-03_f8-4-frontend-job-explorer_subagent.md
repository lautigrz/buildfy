# F8.4 — Frontend UI y puente Electron IPC para Explorador de ofertas

- **Fecha / Hora inicio:** 2026-12-18 13:03 (-03:00)
- **Fecha / Hora fin:** 2026-12-18 13:08 (-03:00)
- **Duración aproximada:** ~5 minutos
- **Responsable:** Subagente Frontend F8.4 (`self`)
- **Modelo:** Gemini (modelo heredado del agente principal)
- **Rama:** `feat/f8-4-job-explorer`

## Qué se hizo

Se implementó la interfaz de usuario en español y la capa de comunicación (HTTP y Electron IPC) para el **Explorador de ofertas LATAM / Argentina vía APIs públicas y pre-análisis directo (F8.4)**, siguiendo el contrato compartido con el backend sin modificar archivos Python bajo `src/` ni `tests/`.

## Cambios aplicados

1. **`frontend/src/types/cv-agent.ts`**
   - Se agregaron los tipos TypeScript del contrato F8.4: `JobModality`, `JobRegionFilter`, `JobModalityFilter`, `JobSourceAuthType`, `JobSourceDescriptor`, `CuratedAtsBoard`, `JobSourcesResponse`, `JobSearchPayload`, `ExternalJobListing`, `SourceFetchStatus` y `JobSearchResponse`.
   - Se incorporaron `listJobSources` y `searchJobs` a la interfaz `CvAgentApi`.

2. **`frontend/src/lib/browser-api.ts`**
   - Se implementaron `listJobSources()` (`GET /api/jobs/sources`) y `searchJobs(payload)` (`POST /api/jobs/search`) en `browserCvAgentApi` con manejo defensivo de errores HTTP y de red.

3. **`frontend/electron/preload.cjs` y `frontend/electron/main.cjs`**
   - Se expusieron `listJobSources` (`cv:list-job-sources`) y `searchJobs` (`cv:search-jobs`) en `window.cvAgent`.
   - Se agregaron los handlers IPC en `main.cjs` ejecutando `src.job_sources.list_job_sources` y `src.job_sources.search_jobs` mediante `runPython` / `runPythonWithJsonFile` (sin interpolación de strings en Python, timeout de 45s para `cv:search-jobs`).
   - Se actualizó `setWindowOpenHandler` para abrir enlaces `http://` y `https://` en el navegador externo del sistema mediante `shell.openExternal`, manteniendo bloqueada la creación de ventanas Electron internas.

4. **`frontend/src/components/top-bar.tsx`**
   - Se agregó un selector de vistas en español en el encabezado: **Generador** y **Explorar ofertas** (`AppView = "generator" | "explorer"`), manteniendo la estética y tokens de `buildfy`.

5. **`frontend/src/components/job-explorer-view.tsx` (nuevo)**
   - Vista master-detail completa en español:
     - Barra superior con búsqueda por palabras clave (`Enter` para buscar), botón **Buscar**, botón **Actualizar** (`forceRefresh`), selector de región (`Argentina` por defecto, `LATAM`, `Remoto global`, `Todas`) y modalidad (`Todas`, `Remoto`, `Híbrido`, `Presencial`).
     - Chips de fuentes configuradas/no configuradas (con tooltip indicando variables de entorno requeridas en fuentes sin API key y etiqueta `Resumen parcial` en fuentes tipo snippet).
     - Sección colapsable **Tableros ATS (Greenhouse / Lever)** con empresas curadas toggleables y formulario para agregar/quitar slugs personalizados (`greenhouse:slug` / `lever:slug`).
     - Franja compacta de estado por fuente (cantidad, indicador `(caché)`, tooltips de advertencia/error no fatales).
     - Auto-carga inicial de fuentes y búsqueda automática al abrir el explorador por primera vez.
     - Columna izquierda con esqueletos de carga, estados vacíos con accesos rápidos para ampliar región y tarjetas con título, empresa, ubicación, modalidad, fuente, fecha relativa y badge de resumen parcial.
     - Columna derecha con detalle completo, etiquetas, enlace externo obligatorio `Ver oferta en {attribution_label}`, enlace condicional `Sitio de la empresa` (solo si `company_url` está presente), alerta informativa para ofertas de resumen parcial, descripción desplazable y acciones **Analizar compatibilidad** (1 clic) y **Cargar en generador**.

6. **`frontend/src/App.tsx`**
   - Se agregó estado `activeView` conservando montado `JobExplorerView` (mediante `hidden`) para preservar resultados, filtros y selección al alternar entre vistas.
   - Se extendió `analyze` para aceptar `{ jobText?: string }` opcional y ejecutar el pre-análisis en 1 clic sin esperar al flush de estado.
   - Se conectaron `handleLoadExternalJob` y `handleAnalyzeExternalJob` cargando el brief formateado, `companyName` y `companyUrl` (estrictamente desde `listing.company_url ?? ""`, nunca la URL del portal de ofertas).

## Validaciones ejecutadas

- `node --check frontend/electron/main.cjs` y `node --check frontend/electron/preload.cjs`: sin errores de sintaxis.
- `npm run lint` (`oxlint` en `frontend/`): **0 errores** (y 0 advertencias en los archivos nuevos/modificados del explorador).
- `npm run build` (`tsc -b && vite build` en `frontend/`): compilación TypeScript y bundle de producción exitosos (`dist/` generado en 11.16s).
