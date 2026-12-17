# Fix: matching cross-idioma de keywords, tope de keyword stuffing y guías de resumen/skills

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 15:48 – 16:02 (duración aprox. 14 minutos)
- **Responsable:** Agente principal
- **Modelo:** Gemini 4 Neon
- **Rama:** `fix/matcher-cross-lang-and-stuffing`

## Qué se hizo

1. **Resolución cross-idioma de keywords en `ProfileMatcher` (`src/pipeline/matcher.py`)**:
   - Se extendió `_SemanticMatchBatch` con `keyword_resolutions: list[_LLMKeywordResolution]` (compatible con mocks previos) y `_build_matcher_user_prompt` con `unresolved_keywords`.
   - Cuando el idioma de la oferta difiere del idioma del perfil (`_detect_profile_lang`) o ya se invoca al LLM por requisitos pendientes, el mismo LLM evalúa traducciones directas y equivalencias semánticas (válido para cualquier rubro, sin diccionarios hardcodeados), validando estrictamente que los `evidence_ids` existan en `normalized.id_index`.
   - Se agregó `"keyword_llm": True` a la clave de caché para invalidar resultados viejos sin romper `MATCHER_SCHEMA_VERSION == "1.0"`.
2. **Ajuste de `keyword stuffing`, fechas en curso y prompts (`src/tailor.py`, `src/pipeline/generator.py`)**:
   - Se elevó `MAX_TOTAL_NARRATIVE_TERM_REPETITIONS` de `5` a `7` (manteniendo estrictos `MAX_SUMMARY_TERM_REPETITIONS = 2` y `MAX_BULLET_TERM_REPETITIONS = 2`).
   - En `validate_against_profile`: si tanto el perfil como el CV generado marcan una experiencia como en curso (`Actualidad` ↔ `Present` ↔ `None`), se acepta y normaliza `end = None` para que Typst lo localice al idioma del CV.
   - Se actualizaron los prompts para priorizar un **resumen** con lenguaje más general de perfil y propuesta de valor, reservando el detalle técnico para **Experiencia / Proyectos / Habilidades**, y priorizar en **Habilidades** herramientas demostradas en las experiencias o proyectos incluidos en el CV.
3. **Tests (`tests/test_matcher.py`)**:
   - Agregado `test_matcher_resolves_cross_language_keywords_with_valid_evidence`.

## Validaciones ejecutadas

- **Suite Python completa**: `.\.venv\Scripts\python.exe -m pytest` → todos los tests en verde.
- **4 corridas E2E reales con `data/profile.json` + `deepseek` (4 ofertas y 4 plantillas)**:
  - `jobs/it-alto-encaje.txt` (`it`, `rendercv`) → `exit 0`, ATS PASS (`81/100`), Juez `93/100`.
  - `jobs/it-encaje-medio.txt` (`it`, `exp-resume`) → `exit 0`, ATS PASS (`79/100`), Juez `54/100`.
  - `jobs/ejemplo.txt` (EN, `it`, `basic-resume`) → `exit 0`, ATS PASS (`76/100`, `REST APIs` resuelto cross-idioma), Juez `36/100`.
  - `jobs/general-alto-encaje.txt` (`general`, `acorn-resume`) → `exit 0`, ATS PASS (`52/100`), Juez `30/100`.
