# Eliminación completa de Electron en el frontend

- **Fecha / Hora inicio:** 2026-12-22 12:10 (-03:00)
- **Fecha / Hora fin:** 2026-12-22 12:12 (-03:00)
- **Duración aproximada:** ~2 minutos
- **Responsable:** Subagente Frontend (`self`)
- **Modelo:** Gemini (modelo heredado del agente principal)
- **Rama:** `chore/remove-electron`

## Qué se hizo

Se eliminó por completo la capa de Electron y los scripts Playwright exclusivos de Electron del directorio `frontend/`, dejando la interfaz React/Vite orientada exclusivamente al servidor HTTP local (`python -m src.server`) y limpiando dependencias, `package-lock.json` y referencias en código TypeScript.

## Cambios aplicados

1. **Archivos y directorios eliminados**
   - `frontend/electron/main.cjs`
   - `frontend/electron/preload.cjs` (y directorio vacío `frontend/electron/`)
   - `frontend/scripts/smoke-check.cjs`
   - `frontend/scripts/visual-check.cjs` (y directorio vacío `frontend/scripts/`)

2. **`frontend/package.json`**
   - Se eliminó `"main": "electron/main.cjs"`.
   - Se actualizaron los scripts:
     - `"dev"`: `"concurrently -k -s first \"cd .. && .\\.venv\\Scripts\\python.exe -m src.server\" \"vite\""`
     - `"dev:ui"`: `"vite"`
     - `"build"`: `"tsc -b && vite build"`
     - `"lint"`: `"oxlint"`
     - `"preview"`: `"vite preview"`
     - Se eliminaron `"dev:web"` y `"start"`.
   - Se eliminaron `"electron"`, `"cross-env"`, `"wait-on"` y `"playwright-core"` de `devDependencies` (conservando `"concurrently"`).

3. **Limpieza de referencias en TypeScript**
   - `frontend/src/types/cv-agent.ts`: se eliminó el bloque `declare global { interface Window { cvAgent?: CvAgentApi; } }`.
   - `frontend/src/lib/browser-api.ts`: se simplificó `getCvAgentApi()` para retornar `browserCvAgentApi` directamente.
   - `frontend/src/App.tsx`:
     - Se eliminaron las comprobaciones `if (!api)` con mensajes de Electron en `refreshConfig`, `generate` y `loadSample`.
     - Se simplificó el listener `beforeunload` de `if (!window.cvAgent && navigator.sendBeacon)` a `if (navigator.sendBeacon)`.

4. **`frontend/package-lock.json`**
   - Se regeneró limpiamente con `npm install --package-lock-only --offline` en `frontend/`, verificando cero referencias residuales a `electron`, `cross-env`, `wait-on` o `playwright-core`.

## Validaciones ejecutadas

- Búsqueda en `frontend/package-lock.json` y `frontend/src/`: **0 referencias** restantes a `electron`, `cross-env`, `wait-on`, `playwright-core` o `window.cvAgent`.
- `npm run lint` (`oxlint` en `frontend/`): **0 errores** (108 advertencias preexistentes en 49 archivos, 405 ms).
- `npm run build` (`tsc -b && vite build` en `frontend/`): compilación TypeScript y bundle de producción exitosos (`dist/` generado en 11.38 s).
