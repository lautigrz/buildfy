# Fix: tope de zoom (75–125%) y fuentes oficiales en plantillas Typst

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 13:57 – 14:00 (duración aprox. 3 minutos)
- **Responsable:** Agente principal
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-template-previews`

## Qué se hizo

1. **Escala de zoom en galería (`frontend/src/components/template-gallery-dialog.tsx`)**:
   - Se limitó el zoom a `75%` → `100%` → `125%` (`MAX_ZOOM = 125`), y el clic directo sobre la hoja alterna entre `Ajustar` y `125%`.
2. **Fuentes oficiales de las plantillas Typst (`templates/*.typ` + `templates/previews/*.png`)**:
   - `basic-resume.typ`: prioriza `"New Computer Modern"` (embebida en Typst, fuente oficial del paquete).
   - `pro-academic-cv.typ`: prioriza `"Palatino"` / `"Palatino Linotype"` (fuente oficial del paquete, presente en Windows).
   - `cv-soft-and-hard.typ`: prioriza `"Libertinus Serif"` (fuente por defecto oficial de Typst).
   - `rendercv.typ`: prioriza `"XCharter"` con fallback `"Libertinus Serif"` / `"New Computer Modern"`.
   - `modern-cv.typ`: prioriza `"Source Sans 3"` / `"Source Sans Pro"` para cuerpo y `"Roboto"` para encabezado, con fallback `"Segoe UI"`.
   - Se regeneraron los 6 PNGs en `templates/previews/` a 216 PPI.

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest tests/test_templates.py -v`: **14 passed** en 2.13s.
- `npm.cmd run lint` (`oxlint`): **0 errors** (108 warnings preexistentes).
- `npm.cmd run build` (`tsc -b && vite build`): exit code `0` (`✓ built in 1.14s`).
