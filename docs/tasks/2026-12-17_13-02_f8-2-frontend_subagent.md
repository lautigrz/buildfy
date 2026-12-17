# Tarea F8.2 — Frontend (Selector de plantillas Typst + cambio rápido sin LLM)

- **Inicio:** `2026-12-17 13:02`
- **Fin:** `2026-12-17 13:05`
- **Duración:** ~3 minutos
- **Responsable:** Subagente F8.2 Frontend Engineer
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-typst-templates`

## Resumen de lo realizado

Se implementó el soporte de selección de plantillas Typst en el frontend y el cambio rápido de plantilla desde la barra del visor PDF sin volver a invocar al LLM.

## Cambios aplicados

1. **`frontend/src/types/cv-agent.ts`**
   - Se agregaron las interfaces `CvTemplateOption` y `TemplatesResponse`.
   - Se agregó `template?: string | null` a `CvResult`.
   - Se agregó `template?: string` a `RerenderPayload` y al payload de `CvAgentApi.generate`.
   - Se agregó `listTemplates?: () => Promise<TemplatesResponse>` a `CvAgentApi`.

2. **`frontend/src/lib/browser-api.ts`**
   - Se implementó `listTemplates()` contra `GET /api/templates` devolviendo `TemplatesResponse`.

3. **`frontend/src/components/brief-panel.tsx`**
   - Se agregaron las props `templates`, `templateId` y `onTemplateChange`.
   - Se incorporó el selector de plantilla (`#template-select`, etiqueta `"Plantilla"`) en el bloque superior de configuración del CV, mostrando `{tpl.name} · {tpl.style}`, la descripción breve de la plantilla activa y un badge discreto con su paquete Typst (`activeTemplate.package`).

4. **`frontend/src/components/proof-panel.tsx`**
   - Se agregaron las props opcionales `templates`, `templateId` y `onQuickTemplateChange`.
   - Se incorporó en la barra del visor PDF un `<select>` compacto (`aria-label="Cambiar plantilla sin LLM"`) con el ícono `LayoutTemplate` visible cuando hay un CV editable generado (`canEdit && templates.length > 1`), deshabilitado durante generación, análisis o recompilación.

5. **`frontend/src/App.tsx`**
   - Se agregó `FALLBACK_TEMPLATES` con las 6 plantillas del catálogo (`silver-dev-cv`, `basic-resume`, `modern-cv`, `rendercv`, `cv-soft-and-hard`, `pro-academic-cv`).
   - Se inicializó el estado `templates` y `templateId` (`"silver-dev-cv"`) y se agregó `loadTemplates()` en el `useEffect` inicial vía `api.listTemplates?.()`.
   - Se incorporó `templateId` en `GenerationContext`, `api.generate` y `api.rerender`.
   - Se extendió `rerender(overrideTemplateId?: string)` para aceptar el identificador de plantilla directamente sin depender del estado React aún no commiteado, usando `cvDraft ?? renderedCv` al cambiar de plantilla y actualizando `generationContext.templateId`.
   - Se implementó `handleQuickTemplateChange(nextTemplateId)` que actualiza `templateId` y dispara inmediatamente el `rerender` sin LLM cuando ya existe un CV generado, con toast `"Plantilla actualizada sin usar el LLM."` (o advertencia si hubo recorte automático o alertas ATS).
   - Se pasaron las props nuevas a `BriefPanel` y `ProofPanel`.

## Validaciones ejecutadas

- `frontend/`: `npm.cmd run lint` (`oxlint`) → exit code `0`, `0 errors` (`108 warnings` preexistentes en el proyecto/skills, `0` errores).
- `frontend/`: `npm.cmd run build` (`tsc -b && vite build`) → exit code `0`, `0` errores de TypeScript (`built in 16.38s`).
