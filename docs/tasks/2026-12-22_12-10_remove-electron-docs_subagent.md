# Actualización de documentación tras eliminación de Electron (100% Web)

- **Fecha / Hora inicio:** 2026-12-22 12:10 (-03:00)
- **Fecha / Hora fin:** 2026-12-22 12:11 (-03:00)
- **Duración aproximada:** ~1 minuto
- **Responsable:** Subagente de Documentación (`self`)
- **Modelo:** Gemini (modelo heredado del agente principal)
- **Rama:** `chore/remove-electron`

## Qué se hizo

Se actualizó la documentación del repositorio para reflejar que Electron fue eliminado por completo y que la aplicación funciona 100% como interfaz web local (React + Vite comunicándose con `src/server.py` vía HTTP/SSE), además de la CLI de Python.

## Cambios aplicados

1. **`AGENTS.md`**
   - Se actualizó la descripción inicial para reflejar la UI web React + Vite conectada al servidor HTTP/SSE local (`src/server.py`) junto a la CLI de Python.
   - En **Commands**, se actualizaron los comandos de frontend (`npm run dev` levanta `python -m src.server` + Vite, `npm run dev:ui` solo Vite, `npm run build`, `npm run lint`, y flujo de producción `npm run build` + `python -m src.server --port 8000`), eliminando `npm start` y los chequeos de Electron (`smoke-check.cjs`, `visual-check.cjs`).
   - En **Non-obvious rules** y **Domain invariants**, se removieron todas las referencias a Electron, IPC (`cv:get-config`, `cv:list-job-sources`, `cv:search-jobs`), `frontend/electron/main.cjs`, `CV_AGENT_PYTHON` y `CV_AGENT_ROOT`, manteniendo precisos los contratos entre `src/server.py`, `src/main.py`, `frontend/src/lib/browser-api.ts` y `frontend/src/types/cv-agent.ts`, así como `--progress` y `--result-json`.
   - En **Layout**, se removieron `frontend/electron/main.cjs` y `frontend/scripts`, documentando `src/server.py` (servidor HTTP/SSE local) y `frontend/src` (React + Vite + shadcn/ui).

2. **`README.md`**
   - Se actualizó el diagrama Mermaid de arquitectura reemplazando el puente Electron/HTTP por `UI["Frontend React + Vite\n(Web)"]` -> `Server["Servidor local HTTP/SSE\n(src/server.py)"]` -> `Inputs`.
   - Se simplificó el ítem **Interfaces** para describir únicamente la interfaz web local (`src/server.py` + `frontend/`) y `src/samples.py`.
   - Se eliminó `frontend/electron/` del árbol en **Estructura del proyecto**.
   - Se actualizaron las menciones de `React / Electron` a `React / Vite` en **Requisitos e instalación**.
   - En **Uso**, se eliminó la sección de escritorio (Electron), se promovió **1. Interfaz web local (navegador)** mostrando tanto desarrollo (`cd frontend; npm run dev`) como build local (`npm run build` + `python -m src.server --port 8000`), y se renumeraron las secciones restantes (`2. Línea de comandos (CLI)`, `3. Perfiles v2 y migración`, `4. Editar el CV generado`).

3. **`CONTRIBUTING.md`**
   - Se actualizó el subtítulo `### 2. Frontend (React / Electron)` a `### 2. Frontend (React / Vite)`.

4. **`frontend/README.md`**
   - Se reescribió íntegramente en español para documentar la interfaz web de `buildfy` (React + Vite + TypeScript + Tailwind CSS + shadcn/ui) comunicándose con `python -m src.server` vía HTTP/SSE, con instrucciones actualizadas de instalación, desarrollo (`npm run dev` / `npm run dev:ui`), build local (`npm run build` + `python -m src.server --port 8000`) y lint (`npm run lint`).

## Validaciones ejecutadas

- Búsqueda con `Select-String` (case-insensitive) sobre `AGENTS.md`, `README.md`, `CONTRIBUTING.md` y `frontend/README.md` para el patrón `electron|main\.cjs|preload\.cjs|smoke-check|visual-check|CV_AGENT_PYTHON|CV_AGENT_ROOT|cv:get-config|cv:list-job-sources|cv:search-jobs`: **0 coincidencias** residuales.
- Se verificó no haber modificado ningún archivo fuera del alcance asignado (`frontend/package.json`, `frontend/src/**`, `frontend/electron/**`, `frontend/scripts/**`).
