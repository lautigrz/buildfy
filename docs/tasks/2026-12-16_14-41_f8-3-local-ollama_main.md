# [F8.3] IA local con Ollama, router por etapas y privacidad PII

- **Fecha:** 2026-12-16
- **Hora de inicio / fin:** 14:41 – 14:53 (duración aprox. 12 minutos)
- **Responsable:** Agente principal (coordinación, integración y verificación integral)
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-3-local-ollama`
- **Tarjeta Trello:** `[F8.3] IA local (Qwen en navegador vía WebLLM o runtime local)` (`https://trello.com/c/bdz7DcaL`)

## Qué se hizo

Se coordinó la implementación en paralelo de la integración de **Ollama local**, **router por etapas con presets** (incluyendo *Pre-análisis local → Generación externa*, *Todo local*, *Todo externo* y *Personalizado*) y **redacción automática de PII** antes de enviar datos a LLMs externos:

1. **Backend y privacidad PII** — delegado al subagente `F8.3 Backend & Privacy Engineer`:
   - Documentado en [2026-12-16_14-42_f8-3-backend_subagent.md](2026-12-16_14-42_f8-3-backend_subagent.md).
   - Creación de `src/privacy.py` (`redact_profile_for_llm`, `redact_profile_json_for_llm`, `redact_text_pii`) e integración en `src/tailor.py`, `src/pipeline/generator.py`, `src/pipeline/auditor.py`, `src/judge.py` y `src/main.py` (manteniendo `profile.personal` real en `build_payload` para Typst).
   - Nuevo proveedor `ollama` en `src/providers.py` con salida JSON Schema estricto (`/api/chat` + `format`), `think=false`, `num_ctx=8192`, limpieza de `<think>...</think>` y autodetección vía `/api/tags`.
   - `min_length`/`max_length` explícitos en `src/schema.py` para que la gramática estructurada respete los límites de bullets e ítems.
   - Check `_check_ollama()` en `src/doctor.py`.
   - Flags `--analysis-provider`/`--analysis-model`, soporte `CV_ANALYSIS_*`/`CV_JUDGE_*`, modo liviano automático para `ollama`, y reenvío de parámetros por etapa en `src/server.py`.
   - Suite de pruebas en `tests/test_ollama_and_privacy.py` y actualización de `README.md` y `AGENTS.md`.

2. **Frontend y router por etapas** — delegado al subagente `F8.3 Frontend & Stage Router Engineer`:
   - Documentado en [2026-12-16_14-42_f8-3-frontend_subagent.md](2026-12-16_14-42_f8-3-frontend_subagent.md).
   - Tipos `LocalOllamaStatus`, `StageRoutingPreset`, `StageRoutingConfig` y payload por etapa en `frontend/src/types/cv-agent.ts`.
   - Selector de presets, configuración desplegable por etapa (Análisis, Generación, Auditoría/Juez), estado de Ollama local y aviso de privacidad PII en `frontend/src/components/model-badge.tsx`, `frontend/src/components/top-bar.tsx` y `frontend/src/App.tsx`.

## Validaciones ejecutadas

- **Suite Python completa**: `.\.venv\Scripts\python.exe -m pytest` → **312 passed** en 11.50s (exit code `0`).
- **Lint y build del frontend** (en `frontend/`):
  - `npm.cmd run lint` (`oxlint`): **0 errors** (108 warnings preexistentes).
  - `npm.cmd run build` (`tsc -b && vite build`): exit code `0` (`✓ built in 1.12s`).
- **Verificación en vivo contra Ollama local (`http://localhost:11434`)**:
  - `.\.venv\Scripts\python.exe -m src.main doctor` → **7/7 verificaciones OK**, detectando `[OK] Ollama (IA local): Ollama activo en http://localhost:11434 (1 modelo(s): qwen3:4b; CPU: 12 núcleos)`.
  - `provider_catalog()` → `"available": ["gemini", "ollama"]`, `"local": {"ollama": {"available": true, "models": ["qwen3:4b"]}}`.
