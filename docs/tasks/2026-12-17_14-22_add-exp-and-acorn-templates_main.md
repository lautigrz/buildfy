# [F8.2] Incorporación de plantillas oficiales `exp-resume` y `acorn-resume`

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 14:22 – 14:27 (duración aprox. 5 minutos)
- **Responsable:** Agente principal
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-template-previews`

## Qué se hizo

1. **Vendoring offline de paquetes oficiales de Typst Universe**:
   - `@preview/exp-resume:0.3.0` en `templates/vendor/typst/packages/preview/exp-resume/0.3.0/`.
   - `@preview/acorn-resume:0.1.0` en `templates/vendor/typst/packages/preview/acorn-resume/0.1.0/`.
2. **Wrappers Typst y catálogo**:
   - Creados `templates/exp-resume.typ` (fuente oficial `New Computer Modern`) y `templates/acorn-resume.typ` (fuente oficial `Calibri`), leyendo `json("data.json")` y usando las funciones oficiales de cada paquete.
   - Registradas ambas en `src/templates.py` (`TEMPLATES`, ahora 8 plantillas en total) y en `FALLBACK_TEMPLATES` de `frontend/src/App.tsx`.
   - Generadas y verificadas visualmente `templates/previews/exp-resume.png` y `templates/previews/acorn-resume.png` (216 PPI, 1 página A4).
   - Actualizado `tests/test_templates.py` para cubrir las 8 plantillas (render + `verify_ats` + PNG).

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest tests/test_templates.py -v`: **16 passed** en 2.26s (las 8 plantillas pasan 1 página A4 + `verify_ats`).
- `npm.cmd run lint` (`oxlint`): **0 errors** (108 warnings preexistentes).
- `npm.cmd run build` (`tsc -b && vite build`): exit code `0` (`✓ built in 1.22s`).
