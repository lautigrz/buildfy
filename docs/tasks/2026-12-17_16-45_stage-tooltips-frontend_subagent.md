# Tarea: Selector por etapa y tooltips explicativos en UI

- **Inicio**: `2026-12-17 16:45`
- **Fin**: `2026-12-17 16:48`
- **Duración**: ~3 minutos
- **Responsable**: Subagente F8.x Stage Selector & Tooltips Engineer
- **Modelo**: Gemini 4 Neon
- **Rama**: `feat/pipeline-speed-and-stage-tooltips`

## Qué se hizo

1. **Tooltips explicativos y resumen por etapa en `ModelBadge`** (`frontend/src/components/model-badge.tsx`):
   - Se agregó el helper local accesible `StageHelpTooltip` (`HelpCircle` + `Tooltip`/`TooltipTrigger`/`TooltipContent` de `@/components/ui/tooltip`, con `aria-label`, `cursor-help` y `max-w-[260px] text-xs leading-relaxed`).
   - Se incorporaron íconos `(?)` con explicación clara en **Estrategia por etapa**, **Generación del CV**, **Análisis y matching** y **Auditoría y Juez ATS**.
   - Se agregó una tarjeta compacta de **Resumen por etapa** con acceso directo a **"Elegir modelo por etapa"** que muestra en tiempo real qué proveedor y modelo corre en `Análisis`, `Generación` y `Auditoría / Juez`, permitiendo hacer clic en cualquier etapa para abrir el desplegable y enfocar directamente su selector (`#analysis-provider-select`, `#provider-select`, `#judge-provider-select`).
   - Se renombró el desplegable a **"Elegir modelo por etapa"** con badge de estado (`Personalizado` / `Heredado`), manteniendo intactos todos los `id` y props públicas.

2. **Tooltips explicativos en el stepper de progreso** (`frontend/src/components/generation-status.tsx`):
   - Se enriqueció `STAGE_CATALOG` con una descripción concisa para cada etapa (`Perfil`, `Análisis`, `Encaje`, `Empresa`, `Modelo`, `PDF`, `ATS`, `Auditoría`, `Juez`), indicando si utiliza LLM o es determinista/local y su propósito.
   - Se agregó un botón discreto `(?)` (`HelpCircle` + `Tooltip`) junto al nombre de cada etapa en el stepper de progreso.

## Archivos modificados / creados

- `frontend/src/components/model-badge.tsx` (modificado)
- `frontend/src/components/generation-status.tsx` (modificado)
- `docs/tasks/2026-12-17_16-45_stage-tooltips-frontend_subagent.md` (creado)

## Validaciones ejecutadas

- `npx.cmd oxlint src/components/model-badge.tsx src/components/generation-status.tsx` (desde `frontend/`): **0 warnings, 0 errors**.
- `npm.cmd run build` (`tsc -b && vite build`, desde `frontend/`): **0 errors** (`built in 5.50s`).
