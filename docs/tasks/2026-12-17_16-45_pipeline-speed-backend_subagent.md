# Optimización de velocidad del pipeline backend (OpenRouter sin reasoning + auditoría y juez en paralelo)

- **Responsable:** Subagente F8.x Pipeline Speed Engineer
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/pipeline-speed-and-stage-tooltips`
- **Inicio:** `2026-12-17 16:45`
- **Fin:** `2026-12-17 16:49`
- **Duración:** ~4 minutos

## Qué se hizo

1. **Desactivación de reasoning/thinking por defecto en OpenRouter (`src/providers.py`)**:
   - Se agregó el helper `_openrouter_think_enabled() -> bool` apoyado en `_bool_from_env("OPENROUTER_THINK", False)` (default `False`, acepta `"1"`, `"true"`, `"yes"`, `"on"`).
   - En `OpenRouterProvider.generate(...)`, cuando `not _openrouter_think_enabled()`, se envía `extra_body={"reasoning": {"enabled": False}}` a `_openai_compatible_generate(...)`.
   - En `_openai_compatible_generate(...)`, se reemplazó el fallback simple por un bucle de reintento limpio que elimina la clave rechazada cuando el error menciona `response_format` o `reasoning`/`extra_body`/`unknown` (si `extra_body` está presente), manteniendo el fallback de `response_format` intacto y soportando incluso rechazos combinados.

2. **Paralelización de `CvAuditor` y `AtsJudge` (`src/main.py`)**:
   - Se agregó el parámetro opcional `pdf_text: str | None = None` a `_run_audit_step(...)` para reutilizar el texto extraído del PDF sin releerlo dos veces.
   - En el bloque `if audit_enabled:` de `main(...)`, se extrae `pdf_text = extract_text(args.out)` una vez y se lanzan en paralelo `_run_audit_step(...)` y `judge_cv(...)` usando `concurrent.futures.ThreadPoolExecutor(max_workers=2)`.
   - Cuando `auto_repair` no dispara correcciones, se reutiliza el `judgment` ya obtenido en paralelo y se emiten los eventos `@@PROGRESS` de `auditing` (`completed`/`cached`) y `judge` (`completed`) preservando compatibilidad con la UI y los tests.
   - Cuando `auto_repair` sí genera un PDF corregido, se re-extrae el texto del nuevo PDF y se ejecutan en paralelo la re-auditoría y `judge_cv(...)` sobre el PDF reparado para garantizar que el veredicto final corresponda siempre al documento final.

3. **Tests unitarios y de integración (`tests/test_pipeline_speed.py`)**:
   - Verificación de `extra_body={"reasoning": {"enabled": False}}` por defecto en `OpenRouterProvider`, desactivación cuando `OPENROUTER_THINK` está habilitado (`1`, `true`, `yes`, `on`, `TRUE`) y fallback limpio ante errores de `reasoning` / `extra_body` / `response_format`.
   - Verificación de concurrencia real entre `audit_cv` y `judge_cv` en `src/main.py` mediante `threading.Barrier(2)` y validación de eventos `@@PROGRESS`.
   - Verificación de que, al dispararse `auto_repair`, `judge_cv` se vuelve a ejecutar sobre el PDF reparado y su veredicto es el que se persiste en `--result-json`.

## Archivos modificados / creados

- `src/providers.py` (modificado)
- `src/main.py` (modificado)
- `tests/test_pipeline_speed.py` (creado)
- `docs/tasks/2026-12-17_16-45_pipeline-speed-backend_subagent.md` (creado)

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest`: **339 passed in 13.01s** (incluyendo `tests/test_pipeline_speed.py`, `tests/test_providers.py`, `tests/test_cli.py` y `tests/test_auto_repair.py`).
