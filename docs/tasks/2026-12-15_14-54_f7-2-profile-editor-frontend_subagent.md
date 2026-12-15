# [F7.2] Editor visual de CV Madre v2 e importador asistido desde PDF/texto (Frontend + Electron IPC)

- **Fecha:** 2026-12-15
- **Hora de inicio / fin:** 14:50 – 14:55 (duración aprox. 5 minutos)
- **Responsable:** Subagente F7.2 Frontend & Electron Engineer
- **Modelo:** Gemini 4 Neon (Medium)
- **Rama:** `feat/f7-2-profile-editor-frontend`

## Qué se hizo

1. **Electron IPC y Preload (`frontend/electron/main.cjs`, `frontend/electron/preload.cjs`)**:
   - Se implementó `runPythonWithJsonFile` para pasar payloads JSON de forma segura mediante archivos temporales (sin interpolación en código Python).
   - Se agregaron los 5 handlers IPC (`cv:get-profile`, `cv:validate-profile`, `cv:save-profile`, `cv:import-profile-draft`, `cv:doctor`) invocando `src.profiles`, `src.profile_importer` y `src.doctor.run_doctor`.
   - Se expusieron `getProfile`, `validateProfile`, `saveProfile`, `importProfileDraft` y `runDoctor` en `window.cvAgent` a través de `preload.cjs`.

2. **Tipos TypeScript y Cliente HTTP (`frontend/src/types/cv-agent.ts`, `frontend/src/lib/browser-api.ts`)**:
   - Se definieron los tipos completos de `ProfileData` v2 (`ProfilePersonal`, `ProfileExperience`, `ProfileResponsibility`, `ProfileAchievement`, `ProfileProject`, `ProfileSkillEntry`, `ProfileEducation`, `ProfileCertification`, `ProfileLanguage`, `ProfileReference`), además de `ProfileValidationError`, `ImportDraftPayload`, `ImportDraftResponse`, `DoctorCheck` y `DoctorReport`.
   - Se implementaron los 5 métodos correspondientes en `browserCvAgentApi` consumiendo `/api/profiles/detail`, `/api/profiles/validate`, `/api/profiles/save`, `/api/profiles/import-draft` y `/api/doctor`.

3. **Editor Visual de CV Madre v2 (`frontend/src/components/profile-editor-modal.tsx`)**:
   - Modal amplio basado en `shadcn/ui` con 6 pestañas editables: **Personal y Resumen**, **Experiencias**, **Proyectos**, **Habilidades**, **Educación y Certs**, e **Idiomas y Referencias**.
   - Validación en tiempo real en cliente por campo y validación bajo demanda/pre-guardado contra el servidor (`validateProfile`).
   - Flujo **Importar desde PDF/Texto** (lectura de `.pdf` como base64 vía `FileReader` o pegado de texto) que carga el borrador en el editor visual con el banner explícito *"Borrador importado: revisá y confirmá los datos antes de guardar"*, sin guardar automáticamente.

4. **Diagnóstico de entorno (`frontend/src/components/doctor-dialog.tsx`)**:
   - Diálogo que ejecuta `runDoctor` y muestra el estado (`ok` / `warning` / `error`) de Python, Typst, lectura de PDFs, claves API y perfiles válidos, con botón de re-verificación.

5. **Integración (`frontend/src/components/brief-panel.tsx`, `frontend/src/components/top-bar.tsx`, `frontend/src/App.tsx`)**:
   - En `BriefPanel`, junto al selector de perfil e importación JSON, se agregaron los botones **Editar perfil** y **Crear / Importar CV**.
   - En `TopBar`, se agregó el botón **Diagnóstico** junto al selector de modelo.
   - Al guardar un perfil desde `ProfileEditorModal`, se recarga la lista de perfiles y se selecciona automáticamente el perfil guardado.

## Archivos modificados / creados

- Modificados:
  - `frontend/electron/main.cjs`
  - `frontend/electron/preload.cjs`
  - `frontend/src/types/cv-agent.ts`
  - `frontend/src/lib/browser-api.ts`
  - `frontend/src/components/brief-panel.tsx`
  - `frontend/src/components/top-bar.tsx`
  - `frontend/src/App.tsx`
- Creados:
  - `frontend/src/components/profile-editor-modal.tsx`
  - `frontend/src/components/doctor-dialog.tsx`
  - `docs/tasks/2026-12-15_14-54_f7-2-profile-editor-frontend_subagent.md`

## Validaciones ejecutadas

- `npm.cmd run lint` (`oxlint`): 0 errors (108 warnings preexistentes).
- `npm.cmd run build` (`tsc -b && vite build`): exit code 0.
