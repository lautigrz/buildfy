# Registro de tarea: [F5.2] Etapa 4: Auditor LLM de fidelidad y calidad (CvAuditor) + document_ats_score

- **Qué se hizo:**
  - Se creó `src/pipeline/auditor.py` implementando la Etapa 4 (`cv_auditing`):
    - Modelos Pydantic estrictos (`_StrictModel`): `AuditSeverity`, `AuditCategory`, `AuditIssue`, `AuditRubric`, `_AuditLLMOutput` y `AuditReport` (`evaluated`, `document_ats_score`, `passed`, `issues`, `summary`, `recommendations`, `provider`, `model`, `cached`, `error`, `caps_applied`).
    - Clase `CvAuditor` y función `audit_cv(...)` que comparan `TailoredCV` (+ `TraceabilityReport` opcional o derivado) contra `Profile` normalizado (`source_ids`), `JobAnalysis`, `MatchReport`, `AtsReport` y texto extraído del PDF.
    - Chequeos determinísticos integrados:
      1. Trazabilidad/procedencia e información inventada (`_check_provenance_and_fabrication` apoyado en `_collect_provenance_violations`, entidades/porcentajes/resumen/gaps/keywords).
      2. Exageraciones de skills con `proficiency == "basic"` (`_check_basic_skill_exaggerations` sobre `_basic_skill_violations` y frases de sobreafirmación).
      3. Contradicciones temporales de fechas entre `TailoredCV` y `Profile` o rangos invertidos / estudios finalizados en presente (`_check_temporal_contradictions`).
      4. Omisión de experiencia relevante respecto a `MatchReport.selection_plan` / `JobAnalysis` para requisitos `must_have` (`_check_relevant_omissions`).
      5. Keyword stuffing (`detect_keyword_stuffing`) y fallas duras/blandas de `ats.py` (`_check_stuffing_and_ats`).
    - Evaluación LLM estructurada vía `run_structured_stage` (`StageCache`, `StageModelConfig` / `resolve_stage_model`, etapa `"cv_auditing"`), con modo determinístico/offline (`use_llm=False`, ausencia de API key o error controlado del proveedor).
    - Calibración determinística `calibrate_document_ats_score` (0–100, independiente de `profile_fit_score`) con topes explícitos en `caps_applied` ante fallas duras de `ats.py` o issues `severity="critical"`, forzando `passed=False`.
  - Se exportaron `CvAuditor`, `audit_cv`, `AuditIssue`, `AuditReport`, `AuditRubric`, `AuditSeverity`, `AuditCategory`, `AUDITOR_STAGE`, `AUDITOR_SCHEMA_VERSION`, `AUDITOR_SYSTEM_PROMPT`, `AUDITOR_TOOL_NAME`, `build_auditor_user_prompt` y `calibrate_document_ats_score` en `src/pipeline/__init__.py`.
  - Se añadió nota de deprecación en `src/judge.py` y el helper de compatibilidad `judgment_to_audit_report(...)` manteniendo intactos los modelos, funciones y tests existentes de `tests/test_judge.py`.
  - Se creó `tests/test_auditor.py` cubriendo exageración de skills `basic`, omisión de experiencia relevante, contradicción de fechas, información inventada / `source_id` inválido / contaminación cruzada / keyword stuffing, calibración con topes en `caps_applied`, flujo limpio con LLM mockeado y `StageCache`, fallback offline/error controlado y conversión `judgment_to_audit_report`.
- **Quién la realizó:** Subagente `F5.2 CvAuditor Engineer`.
- **Qué modelo realizó el cambio:** `Gemini 4 Neon (Medium)`.
- **Qué cambios aplicó:**
  - Creado: `src/pipeline/auditor.py`
  - Modificado: `src/pipeline/__init__.py`
  - Modificado: `src/judge.py`
  - Creado: `tests/test_auditor.py`
  - Creado: `docs/tasks/2026-12-15_13-28_f5-2-cv-auditor_subagent.md`
  - Verificación ejecutada: `e:\workspace-python\buildfy\.venv\Scripts\python.exe -m pytest` (`269 passed in 11.25s`).
- **Cuánto tardó:** ~7 minutos (2026-12-15 13:21 - 13:28 -03:00).
