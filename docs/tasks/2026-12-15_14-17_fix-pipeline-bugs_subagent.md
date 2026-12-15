# Tarea: Corrección de bugs de backend/pipeline (Bugs 1, 3, 4 y 5)

- **Fecha**: 2026-12-15
- **Inicio / Fin**: 2026-12-15 14:08:15 — 2026-12-15 14:17:01 (~9 minutos)
- **Responsable**: Subagente Backend Pipeline Bugfixer
- **Modelo**: Gemini 4 Neon (Medium)
- **Rama**: `fix/pipeline-matcher-judge-stuffing-traceability`

## Qué se hizo

1. **Bug 1 (`src/pipeline/matcher.py`) — IDs internos expuestos en textos de pre-análisis**:
   - Se agregaron helpers (`_truncate_label`, `_resolve_source_labels`, `_format_evidence_summary`, `_sanitize_rationale`) para resolver IDs internos (`skill_*`, `proj_*`, `ach_*`, `resp_*`, `exp_*`, `req_*`, etc.) contra `normalized.id_index` y `req_by_id` a etiquetas legibles para humanos (resumiendo `"N evidencias del perfil (ej. ...)"` cuando hay múltiples).
   - Se actualizaron `deterministic_prematch`, `_classify_keyword` y `_merge_llm_resolutions` para emitir y sanitizar `rationale` sin IDs crudos.
   - Se actualizó `MATCHER_SYSTEM_PROMPT` para prohibir explícitamente la inclusión de IDs internos dentro de `rationale`.

2. **Bug 3 (`src/tailor.py` y `src/main.py`) — Falsos positivos de keyword stuffing y mensaje claro al usuario**:
   - Se amplió `_STUFFING_STOPWORDS` con palabras comunes de prosa técnica/profesional en español e inglés (`desarrollo`, `sistemas`, `proyectos`, `datos`, `equipos`, `aplicaciones`, `experiencia`, `soluciones`, `servicios`, `gestión`, `procesos`, `herramientas`, `tecnologías`, `plataformas`, `productos`, `clientes`, `calidad`, `código`, `diseño`, `implementación` y sus equivalentes en inglés).
   - Se actualizó `_collect_term_counts` y `detect_keyword_stuffing` para distinguir términos rastreados (`is_tracked=True`) de palabras genéricas no rastreadas (`is_tracked=False`), manteniendo `"violation"` únicamente para términos rastreados y emitiendo `"warning"` como máximo para palabras no rastreadas repetidas.
   - Se agregó `_format_tailor_error` en `src/main.py` para formatear errores de `TailorError` / `GeneratorError` en español claro indicando el modelo (`provider/model`), sugiriendo reintentar o probar otro modelo y conservando el detalle técnico debajo.

3. **Bug 4 (`src/judge.py` y `src/pipeline/auditor.py`) — `ValidationError` por exceso de ítems en listas del juez/auditor**:
   - Se agregó `@model_validator(mode="before")` en `JudgeLLMOutput` (`src/judge.py`) para deduplicar y recortar `matched_keywords` (`<= 20`), `missing_keywords` (`<= 15`), `recommendations` (`<= 4`), `must_have` (`<= 8`) y `nice_to_have` (`<= 6`) antes de validar.
   - Se agregó `@model_validator(mode="before")` en `_AuditLLMOutput` (`src/pipeline/auditor.py`) para deduplicar y recortar `recommendations` (`<= 6`).

4. **Bug 5 (`src/main.py`, `src/render.py`, `src/pipeline/generator.py`) — Trazabilidad vacía en generación real**:
   - En `src/main.py`, `_generate_render_and_verify` ahora invoca `generate_cv(...)` (`CvGenerator`) cuando `tailor_cv` no fue monkeypatcheado (`tailor_cv is _DEFAULT_TAILOR_CV`) y están disponibles `job_analysis` y `match_report`, manteniendo compatibilidad con tests que monkeypatchean `src.main.tailor_cv`.
   - Se verificó y cubrió con test que `render_cv_single_page` en `src/render.py` conserva los objetos `TailoredBullet` y `source_ids` intactos en `fit.data` incluso tras compactar/recortar para 1 página A4, aplanando a `str` únicamente en `_serialize_for_typst` dentro de `_prepare_workdir`.

5. **Tests unitarios**:
   - Se agregaron tests en `tests/test_matcher.py`, `tests/test_tailor.py`, `tests/test_judge.py`, `tests/test_auditor.py`, `tests/test_cli.py` y `tests/test_generator_traceability.py`.

## Archivos modificados / creados

- `src/pipeline/matcher.py`
- `src/tailor.py`
- `src/main.py`
- `src/judge.py`
- `src/pipeline/auditor.py`
- `tests/test_matcher.py`
- `tests/test_tailor.py`
- `tests/test_judge.py`
- `tests/test_auditor.py`
- `tests/test_cli.py`
- `tests/test_generator_traceability.py`
- `docs/tasks/2026-12-15_14-17_fix-pipeline-bugs_subagent.md`

## Verificación

- `e:\workspace-python\buildfy\.venv\Scripts\python.exe -m pytest`: `284 passed in 13.86s`
