# Registro de tarea: Fix de layout del brief y feedback de errores en UI

- **Fecha**: 2026-12-15
- **Inicio / Fin**: 14:08 - 14:10 (duración aproximada: ~2 minutos)
- **Quién la realizó**: Subagente UI Layout & Feedback Fixer
- **Modelo**: Gemini 4 Neon (Medium)
- **Rama**: `fix/ui-layout-and-error-feedback`

## Qué se hizo

1. **Altura fija/acotada del textarea de descripción del puesto (Bug 2 & Bug 6)**:
   - En `frontend/src/components/ui/textarea.tsx`, se fijó `fieldSizing: "fixed"` en el estilo base y `[field-sizing:fixed]` en las clases del `<textarea>` para evitar que crezca al alto total del contenido pegado.
   - En `frontend/src/components/brief-panel.tsx`, se reemplazó la altura condicional (`advancedOpen ? "h-[96px] shrink-0" : "min-h-[160px] flex-1"`) de `<Textarea id="job-description">` por una altura fija y acotada (`h-[210px] min-h-[180px] max-h-[260px] shrink-0 resize-none overflow-y-auto` con `style={{ fieldSizing: "fixed" }}` y `[field-sizing:fixed]`), evitando que se achique al abrir **Opciones avanzadas** o se expanda al pegar texto largo o generar el CV.
   - Se aseguró `shrink-0` en los bloques hermanos dentro del área scrollable de `BriefPanel` para que **Opciones avanzadas** empuje el contenido naturalmente con scroll suave.

2. **Contenedor flexible para errores y progreso (Bug 6)**:
   - En `frontend/src/components/brief-panel.tsx`, se envolvió el bloque de error (`<Alert variant="destructive">`) y `<GenerationStatus>` en un contenedor scrollable acotado (`max-h-[36vh] flex-col gap-3 overflow-y-auto`) debajo de los botones de acción, y se limitó `<Alert>` con `max-h-40 shrink-0 overflow-y-auto` para que los errores largos no aplasten el área superior ni acoplen el contenido.
   - Se revisaron `frontend/src/App.tsx`, `frontend/src/components/proof-panel.tsx` y `frontend/src/components/pre-analysis-panel.tsx` confirmando que sus paneles derechos mantienen contenedores con `min-h-0` y scroll independiente.

3. **Feedback comprensible ante errores del modelo / validación (Bug 3 - UI)**:
   - Se agregó `describePipelineError` en `frontend/src/components/brief-panel.tsx` para traducir errores de repetición excesiva, reglas de contenido, validación/esquema del LLM, autenticación, límite de uso y timeout en títulos claros, explicación para el usuario y acción sugerida (reintentar o cambiar de modelo desde la barra superior), conservando el detalle técnico completo en `<details>`.

## Archivos modificados

- `frontend/src/components/ui/textarea.tsx`
- `frontend/src/components/brief-panel.tsx`
- `docs/tasks/2026-12-15_14-10_fix-ui-layout-feedback_subagent.md`

## Verificación ejecutada

- `npm.cmd run lint` (en `frontend/`): exit code 0 (`Found 106 warnings and 0 errors. Finished in 308ms on 47 files with 116 rules using 12 threads.`).
- `npm.cmd run build` (en `frontend/`): exit code 0 (`tsc -b && vite build`, `✓ built in 5.03s`).
