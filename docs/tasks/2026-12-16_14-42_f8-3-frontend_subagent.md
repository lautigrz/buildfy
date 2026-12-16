# Tarea: F8.3 — Frontend (Ollama local + Router por etapas con presets)

- **Fecha y hora de inicio:** 2026-12-16 14:42
- **Fecha y hora de fin:** 2026-12-16 14:46
- **Duración aproximada:** 4 minutos
- **Rama:** `feat/f8-3-local-ollama`
- **Responsable:** Subagente F8.3 Frontend & Stage Router Engineer
- **Modelo:** Gemini 4 Neon

## Qué se hizo

Se implementó el soporte de **Ollama local** y el **router de modelos por etapas con presets** en el frontend de Buildfy, manteniendo compatibilidad con el contrato del backend y los selectores existentes (`#provider-select` y `#model-input`).

## Cambios aplicados

1. **`frontend/src/types/cv-agent.ts`**
   - Se agregaron `LocalOllamaStatus`, `StageRoutingPreset` y `StageRoutingConfig`.
   - Se extendió `ConfigResponse` con `local?: { ollama?: LocalOllamaStatus }`.
   - Se extendió `AnalyzePayload` con `analysisProvider?: string` y `analysisModel?: string`.
   - Se extendió `CvAgentApi.generate` con `analysisProvider?`, `analysisModel?`, `judgeProvider?` y `judgeModel?`.

2. **`frontend/src/components/model-badge.tsx`**
   - Se agregó `"ollama"` a `PROVIDERS`.
   - Se incorporaron las props `stageRouting`, `onPresetChange` y `onStageRoutingChange`.
   - Se agregó badge discreto (`Híbrido` / `Local`) en el trigger del header y en la cabecera del popover cuando aplica.
   - Se amplió el `PopoverContent` a `w-[26rem]` con `max-h-[80vh] overflow-y-auto scroll-slim`.
   - Se implementó el selector de estrategia / preset (`Todo externo`, `Híbrido: Pre-análisis local → Generación externa`, `Todo local (Ollama)`, `Personalizado por etapa`) con estados deshabilitados y motivo explicativo según disponibilidad.
   - Se mantuvieron `#provider-select` y `#model-input` para la etapa de generación del CV.
   - Se agregó un `Collapsible` **"Configurar por etapa"** (abierto automáticamente en `custom` e `hybrid_local_analysis`) con selects e inputs con `<datalist>` para **Análisis y matching** (`#analysis-provider-select`, `#analysis-model-input`) y **Auditoría y Juez ATS** (`#judge-provider-select`, `#judge-model-input`), incluyendo la opción `"Igual que generación"`.
   - Se agregó el indicador de estado de **Ollama local** (badge verde con cantidad de modelos detectados o nota opcional con `base_url`) y la nota de privacidad con ícono `ShieldCheck`.

3. **`frontend/src/components/top-bar.tsx`**
   - Se propagaron las props `stageRouting`, `onPresetChange` y `onStageRoutingChange` hacia `ModelBadge`.

4. **`frontend/src/App.tsx`**
   - Se agregó el estado `stageRouting` y el handler `handlePresetChange` con lógica para `all_external`, `hybrid_local_analysis`, `all_local` (incluyendo `setUseJudge(false)` en modo liviano local) y `custom`.
   - Se actualizó `refreshConfig()` para inicializar `all_local` y desactivar el juez cuando `"ollama"` es el único proveedor disponible.
   - Se actualizó `selectProvider()` para mantener sincronizado el preset al cambiar manualmente entre proveedores locales y externos.
   - Se actualizaron `analyze()` y `generate()` para enviar los overrides por etapa (`analysisProvider`, `analysisModel`, `judgeProvider`, `judgeModel`) cuando están definidos.
   - Se conectaron las nuevas props en `<TopBar />`.

## Validaciones ejecutadas

- `npm.cmd run lint` (en `frontend/`): **OK** — exit code `0` (`0 errors`, `108 warnings` preexistentes en otros archivos/scripts; `0 warnings` en `model-badge.tsx`, `top-bar.tsx` y `cv-agent.ts`).
- `npm.cmd run build` (en `frontend/`, `tsc -b && vite build`): **OK** — exit code `0`, `0` errores de TypeScript, bundle compilado correctamente (`✓ built in 1.23s`).
