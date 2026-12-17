# Optimización de velocidad del pipeline y tooltips `(?)` por etapa

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 16:44 – 16:51 (duración aprox. 7 minutos)
- **Responsable:** Agente principal (coordinación paralela, integración y verificación)
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/pipeline-speed-and-stage-tooltips`

## Qué se hizo

1. **Backend — Velocidad y paralelismo** — delegado al subagente `F8.x Pipeline Speed Engineer`:
   - Documentado en [2026-12-17_16-45_pipeline-speed-backend_subagent.md](2026-12-17_16-45_pipeline-speed-backend_subagent.md).
   - `OpenRouterProvider` desactiva *reasoning/thinking* por defecto (`extra_body={"reasoning": {"enabled": False}}`, override vía `OPENROUTER_THINK=1`), con fallback automático en `_openai_compatible_generate` si el proveedor rechaza `reasoning`/`extra_body`.
   - `src/main.py` paraleliza `CvAuditor` (`_run_audit_step`) y `AtsJudge` (`judge_cv`) usando `ThreadPoolExecutor(max_workers=2)` (re-ejecutando ambos en paralelo sobre el PDF reparado cuando se dispara auto-reparación).
   - Suite `tests/test_pipeline_speed.py` con verificación de concurrencia real mediante `threading.Barrier(2)`.

2. **Frontend — Tooltips `(?)` y selector por etapa** — delegado al subagente `F8.x Stage Selector & Tooltips Engineer`:
   - Documentado en [2026-12-17_16-45_stage-tooltips-frontend_subagent.md](2026-12-17_16-45_stage-tooltips-frontend_subagent.md).
   - Íconos `(?)` (`HelpCircle` + `Tooltip`) explicando cada etapa tanto en `ModelBadge` (**Estrategia**, **Generación del CV**, **Análisis y matching**, **Auditoría y Juez ATS**) como en cada paso del stepper `GenerationStatus`.
   - Tarjeta de **Resumen por etapa** siempre visible en `ModelBadge` con acceso directo a **"Elegir modelo por etapa"**.

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest`: **339 passed**.
- `npm.cmd run lint` (`oxlint`): **0 errors** (0 warnings en los archivos editados).
- `npm.cmd run build` (`tsc -b && vite build`): exit code `0`.
