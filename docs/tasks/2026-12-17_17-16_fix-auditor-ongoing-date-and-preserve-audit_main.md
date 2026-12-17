# Fix: fechas en curso en CvAuditor y conservación de auditoría/juez al cambiar plantilla

- **Fecha / Hora de inicio**: 2026-12-17 17:16 (-03:00)
- **Fecha / Hora de fin**: 2026-12-17 17:23 (-03:00)
- **Duración aproximada**: ~7 minutos
- **Rama**: `fix/auditor-ongoing-date-and-preserve-audit`
- **Responsable**: Agente principal (coordinador e implementación)
- **Modelo**: Gemini 4 Neon

## Qué se hizo

1. **Corrección de falso positivo en `CvAuditor` para fechas de fin en curso**:
   - Cuando una experiencia del perfil tenía fecha de fin como cadena en curso (ej. `"Actualidad"`) y el CV generado normalizaba `end` a `None` (que Typst renderiza como `"Actualidad"`/`"Present"`), `_check_temporal_contradictions` marcaba un hallazgo crítico falso (`Fecha de fin 'None' ... contradice la fecha del perfil ('Actualidad')`).
   - Se unificó la comparación en `src/pipeline/auditor.py` mediante `role_ongoing` e `item_ongoing`, tratando `None`, cadenas vacías y valores reconocidos por `_is_ongoing_value` como equivalentes.
2. **Conservación de auditoría y juez ATS al cambiar de plantilla sin editar contenido**:
   - En `src/main.py` (`_run_rerender_command`), cuando existe `base["cv"]`, no hubo recortes de contenido (`not trims`) y el `TailoredCV` renderizado coincide con el `baseline`, se restauran `audit` y `judge` desde `--base-result` y se marca `manual_edit.edited = False` (`llm_called = False`).
   - Si el usuario edita contenido real o la plantilla obliga a recortar contenido para entrar en 1 página A4, se mantiene el comportamiento seguro anterior (`audit = None`, `judge = None`, `manual_edit.edited = True`).
   - En el frontend (`frontend/src/types/cv-agent.ts` y `frontend/src/App.tsx`), se incluyeron `audit` y `judge` en `GenerationContext` y `RerenderPayload.baseResult` (normalizando `originalCv` con `normalizeDraftForSubmit`), de modo que los resultados de auditoría y juez se conservan tras cambios consecutivos de plantilla o al restaurar el borrador original.

## Archivos modificados

- `src/pipeline/auditor.py`: equivalencia entre `None`/vacío y marcadores en curso (`Actualidad`, `Present`, etc.) en `_check_temporal_contradictions`.
- `src/main.py`: conservación condicional de `audit` y `judge` y bandera `manual_edit.edited` en `_run_rerender_command`.
- `frontend/src/types/cv-agent.ts`: ampliación de `RerenderPayload.baseResult` con `audit` y `judge`.
- `frontend/src/App.tsx`: persistencia de `audit` y `judge` en `GenerationContext` y envío en `baseResult` al invocar `api.rerender`.
- `tests/test_auditor.py`: test unitario `test_deterministic_audit_treats_ongoing_end_strings_and_none_as_equivalent`.
- `tests/test_rerender.py`: test de integración `test_rerender_template_switch_preserves_audit_and_judge` (cubre cambio de plantilla y edición de contenido).

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest`: **341 passed** (0 failed).
- `cd frontend; npm.cmd run lint`: **0 errors** (108 warnings preexistentes).
- `cd frontend; npm.cmd run build`: `tsc -b && vite build` exitoso.
