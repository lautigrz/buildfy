# Registro de tarea: Aceptar y resolver `summary_base` en `summary_source_ids`

- **Qué se hizo:** Se corrigió el fallo de generación donde los modelos citaban `'summary_base'` en `summary_source_ids` (inducido por el propio prompt de trazabilidad) y el validador de procedencia lo rechazaba como `source_id inexistente`.
  - `_collect_provenance_violations` (`src/tailor.py`) ahora acepta `"summary_base"` como `source_id` válido en `summary_source_ids` cuando `profile.summary_base` tiene contenido.
  - `build_traceability_report` (`src/pipeline/generator.py`) resuelve `"summary_base"` a un `TraceabilitySource(id="summary_base", kind="summary_base", text=profile.summary_base.strip())` en lugar de marcarlo como faltante.
  - Se aclaró la redacción en `_TRACEABILITY_SYSTEM_RULES` (`src/pipeline/generator.py`).
  - Se agregó el test `test_summary_base_source_id_is_accepted_and_resolved` en `tests/test_generator_traceability.py`.
- **Quién la realizó:** Agente principal (Coordinador).
- **Qué modelo realizó el cambio:** Gemini 4 Hydrogen (Medium).
- **Qué cambios aplicó:**
  - Modificado: `src/tailor.py`
  - Modificado: `src/pipeline/generator.py`
  - Modificado: `tests/test_generator_traceability.py`
  - Creado: `docs/tasks/2026-12-15_14-39_fix-summary-source-id-base_main.md`
  - Verificación: `.\.venv\Scripts\python.exe -m pytest`
- **Cuánto tardó:** ~2 minutos (2026-12-15 14:37 - 14:39 -03:00).
