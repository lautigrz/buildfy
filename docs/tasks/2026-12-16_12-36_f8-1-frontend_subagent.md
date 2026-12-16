# F8.1 — Frontend + Electron IPC: Editor en tiempo real del CV generado sin regenerar con LLM

- **Responsable:** Subagente F8.1 Frontend & Electron Engineer
- **Modelo:** Claude Opus 5.5
- **Rama:** `feat/f8-1-cv-live-editor`
- **Inicio:** `2026-12-16 12:36`
- **Fin:** `2026-12-16 12:43`
- **Duración:** ~7 minutos

## Qué se hizo

1. **Tipos TypeScript (`frontend/src/types/cv-agent.ts`)**:
   - Se agregaron los tipos espejo de `src/schema.py` para el CV generado (`TailoredBulletData`, `CvBullet`, `TailoredExperienceData`, `TailoredProjectData`, `TailoredSkillGroupData`, `TailoredEducationData`, `TailoredCertificationData`, `TailoredLanguageData`, `TailoredReferenceData`, `TailoredCvData`), además de `ManualEditInfo` y `RerenderPayload`.
   - Se extendió `CvResult` con `cv?: TailoredCvData | null` y `manual_edit?: ManualEditInfo | null`, y `CvAgentApi` con `rerender?: (payload: RerenderPayload) => Promise<GenerateResponse>`.

2. **Electron IPC, Preload y Browser API (`frontend/electron/main.cjs`, `frontend/electron/preload.cjs`, `frontend/src/lib/browser-api.ts`)**:
   - En `main.cjs` se extrajo `parseRenderOptions` y `removeFilesQuietly`, y se implementó `cv:rerender` validando `currentChild`, objeto plano de `cv`, tamaño máximo (`<= 500_000` bytes) y `validateJobAndProfile(payload)`.
   - `cv:rerender` escribe archivos temporales con `crypto.randomUUID()`, invoca `python -m src.main rerender ...`, conserva la vista previa previa si falla (`code === 2` o falta el PDF), y ante éxito (`code === 0 || code === 1`) lee primero el PDF y luego reemplaza `pendingPdfPath`/`pendingJsonPath` y limpia `savedPdfPath`.
   - En `preload.cjs` se expuso `rerender: (payload) => ipcRenderer.invoke("cv:rerender", payload)`.
   - En `browser-api.ts` se implementó `rerender` contra `POST /api/rerender` vía `postSseAction` actualizando `lastPdfBase64` y `lastFileName`.

3. **Helpers puros y validación cliente (`frontend/src/lib/cv-draft.ts`)**:
   - Se definieron las constantes espejo de `src/schema.py` (`MAX_SUMMARY_LINES`, `MAX_SUMMARY_CHARS`, `MIN_EXPERIENCE_BULLETS`, `MAX_EXPERIENCE_BULLETS`, `MAX_PROJECTS`, `MAX_PROJECT_BULLETS`, `MAX_SKILL_GROUPS`, `MAX_SKILL_ITEMS`, `MAX_CERTIFICATIONS`, `MAX_REFERENCES`).
   - Se implementaron `bulletText`, `withBulletText`, `newBullet`, `cloneCv`, `summaryStats`, `normalizeDraftForSubmit`, `validateCvDraft` y `cvEquals` preservando bullets vacíos para validación explícita y evitando filtrar entradas vacías en inputs coma-separados durante la edición en vivo.

4. **Panel de edición en vivo (`frontend/src/components/cv-editor-panel.tsx`)**:
   - Se creó `CvEditorPanel` en el mismo slot izquierdo de `BriefPanel`, con encabezado de estado (`Recompilando…`, `Cambios sin aplicar`, `PDF actualizado`), `Switch` de recompilación automática, botones `Recompilar PDF`, `Descartar cambios` y `Cerrar editor`, atajo `Ctrl/Cmd + S` y nota de costo cero en tokens LLM.
   - Se agregaron secciones colapsables (`Collapsible`) filtradas por las secciones habilitadas, límites en vivo para resumen, bullets de experiencia (`3–5`) y proyectos (`1–4`), sin botones para crear nuevas secciones/entradas, más alertas de validación, errores de compilación, advertencias del perfil (`warnings`), recortes automáticos (`trimmed`) y verificación técnica ATS.

5. **Integración en vista previa y flujo principal (`frontend/src/components/proof-panel.tsx`, `frontend/src/App.tsx`)**:
   - En `ProofPanel` se incorporó el botón `Editar CV` en la barra de herramientas y un badge/overlay discreto `Recompilando…` sobre el visor PDF sin desmontarlo.
   - En `App.tsx` se integraron el estado del editor (`editorOpen`, `cvDraft`, `renderedCv`, `originalCv`, `generationContext`, `autoApply` con debounce de `1200ms`), protección de `onProgress` y `Ctrl+Enter` durante recompilación/edición, confirmación al cerrar con cambios sin aplicar, y el aviso en el footer sobre `ResultNotes` cuando `result.manual_edit?.edited` está activo.

## Archivos modificados / creados

- Modificados:
  - `frontend/src/types/cv-agent.ts`
  - `frontend/electron/main.cjs`
  - `frontend/electron/preload.cjs`
  - `frontend/src/lib/browser-api.ts`
  - `frontend/src/components/proof-panel.tsx`
  - `frontend/src/App.tsx`
- Creados:
  - `frontend/src/lib/cv-draft.ts`
  - `frontend/src/components/cv-editor-panel.tsx`
  - `docs/tasks/2026-12-16_12-36_f8-1-frontend_subagent.md`

## Validaciones ejecutadas

- `npm.cmd run lint` (`oxlint` en `frontend/`): `0 errors` (`108 warnings` preexistentes en el repositorio).
- `npm.cmd run build` (`tsc -b && vite build` en `frontend/`): exit code `0`.
