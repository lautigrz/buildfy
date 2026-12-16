# Tarea: F8.3 — Backend (IA local con Ollama + Router por etapas + Privacidad PII)

- **Fecha y hora de inicio:** 2026-12-16 14:42
- **Fecha y hora de fin:** 2026-12-16 14:51
- **Duración aproximada:** 9 minutos
- **Rama:** `feat/f8-3-local-ollama`
- **Responsable:** Subagente F8.3 Backend & Privacy Engineer
- **Modelo:** Gemini 4 Neon

## Qué se hizo

Se implementó en el backend el soporte completo para **Ollama local** con salida JSON estructurada, el **router de modelos por etapas** (`analysis`, `generation`, `audit/judge`) con modo liviano automático para Ollama en CPU, y la **redacción de datos personales identificables (PII)** antes de enviar perfiles o texto extraído de PDFs a cualquier proveedor LLM.

## Cambios aplicados

1. **`src/privacy.py`** *(nuevo)*
   - Se implementaron `redact_profile_for_llm`, `redact_profile_json_for_llm` y `redact_text_pii`.
   - En perfiles: reemplaza `personal.name` por `"[CANDIDATO]"`, `personal.email` por `"[EMAIL]"`, deja `phone`/`linkedin`/`github`/`portfolio` en `None` (conservando `location`, `availability` y `availability_en`), y enmascara `references[].name` (`"[REFERENCIA]"`) y `references[].contact` (`"[CONTACTO]"`).
   - En texto libre (PDF): reemplaza case-insensitive email, teléfono (incluyendo variantes compactas y solo dígitos con >= 6 dígitos), URLs personales (con y sin esquema) y nombre del candidato.

2. **`src/tailor.py`, `src/pipeline/generator.py`, `src/pipeline/auditor.py`, `src/judge.py`**
   - Se integró `redact_profile_json_for_llm(...)` en `build_user_prompt`, `build_generator_user_prompt` y `build_auditor_user_prompt`.
   - Se integró `redact_text_pii(...)` en `build_auditor_user_prompt` (para `pdf_text`) y en `judge_cv(..., personal=...)`.
   - Se verificó que `build_payload(profile, cv)` en `src/main.py` continúa pasando el `profile.personal` real a la plantilla Typst.

3. **`src/schema.py`**
   - Se agregaron límites explícitos `min_length` / `max_length` en los `Field(...)` de `TailoredExperience.bullets`, `TailoredProject.bullets` y `TailoredSkillGroup.items` para emitir `minItems` / `maxItems` en el JSON Schema consumido por modelos locales.
   - Se pasaron sus validadores a `mode="before"` para conservar los mensajes de error en español esperados por la suite.

4. **`src/providers.py`**
   - Se agregó `"ollama"` a `PROVIDER_NAMES`, `DEFAULT_MODELS` (`"qwen3:4b"`), `MODEL_OPTIONS` y `KEY_ENV_VARS`.
   - Se implementaron `ollama_base_url()`, `detect_ollama_models()` (con prioridad a modelos `qwen*` y resguardo bajo `PYTEST_CURRENT_TEST`), `_has_key("ollama")`, `api_key_for("ollama")` y `OllamaProvider` (`POST /api/chat`, `stream=False`, `think=OLLAMA_THINK` default `False`, `format=schema.model_json_schema()`, `options.num_ctx=OLLAMA_NUM_CTX` default `8192`, `temperature=0.1`, `OLLAMA_TIMEOUT` default `240s`, limpieza de `<think>...</think>`).
   - Se actualizó `resolve_provider` para aceptar cualquier modelo en `ollama` y elegir el primer modelo detectado cuando no se especifica modelo.
   - Se extendió `provider_catalog()` con `local.ollama` (`available`, `base_url`, `models`, `error`).

5. **`src/doctor.py`**
   - Se agregó el chequeo `_check_ollama()` a `run_doctor()` reportando URL, modelos detectados y núcleos de CPU (`status: "ok"` o `"warning"`).
   - Se actualizó `_check_providers()` para reflejar la disponibilidad de `ollama`.

6. **`src/main.py` y `src/server.py`**
   - Se agregaron `--analysis-provider` y `--analysis-model` (con fallback a `CV_ANALYSIS_PROVIDER` / `CV_ANALYSIS_MODEL` y `--provider` / `--model`) y se enrutaron hacia `_run_job_analysis` y `_run_profile_match`.
   - Se respetó `CV_JUDGE_PROVIDER` / `CV_JUDGE_MODEL` para auditoría y juez, y se desactivó automáticamente auditoría/juez cuando el generador efectivo es `ollama` y no se especificó `--judge`/`--audit` ni `--judge-provider`/`CV_JUDGE_PROVIDER`.
   - Se pasó `personal=profile.personal` a `judge_cv(...)`.
   - Se actualizaron `_handle_analyze` y `_handle_generate` en `src/server.py` para reenviar `analysisProvider`, `analysisModel`, `judgeProvider` y `judgeModel`.

7. **Tests y documentación**
   - Nuevo `tests/test_ollama_and_privacy.py` (8 tests cubriendo `OllamaProvider`, `detect_ollama_models` + `provider_catalog`, redacción PII en prompts y `judge_cv`, router por etapas, modo liviano automático de Ollama y `run_doctor()`).
   - Ajustes menores en `tests/test_providers.py` (`test_provider_catalog_without_keys`) y `tests/test_tailor.py` (`test_build_user_prompt_includes_profile_and_job`) para reflejar `local.ollama` y la redacción de PII.
   - Actualización de `README.md` y `AGENTS.md` con la documentación de Ollama, router por etapas y privacidad PII.

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest`: **OK** — exit code `0`, **312 passed in 11.58s**.
