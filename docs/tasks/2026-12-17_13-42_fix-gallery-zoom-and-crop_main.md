# Fix: corte superior y zoom nítido en la galería de plantillas

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 13:42 – 13:45 (duración aprox. 3 minutos)
- **Responsable:** Agente principal
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-template-previews`

## Qué se hizo

1. **Mayor nitidez en las vistas previas PNG (`src/templates.py`, `templates/previews/*.png`)**:
   - Se incrementó `ppi` por defecto en `generate_template_previews()` de `144.0` a `216.0` y se regeneraron las 6 imágenes PNG (~523–582 KB c/u) para mantener lectura nítida al hacer zoom.
2. **Corrección del corte superior y controles de zoom (`frontend/src/components/template-gallery-dialog.tsx`)**:
   - Se corrigió el bug de Flexbox (`items-center` sobre contenedor scrollable) que recortaba la parte superior de la hoja al desbordar, reemplazándolo por scroll bidireccional (`overflow-auto`) con alineación superior (`items-start` / `object-top`).
   - En las tarjetas de la galería se movieron el badge `"Activa"` y el botón de lupa a la esquina inferior para que nunca tapen el encabezado del CV.
   - Se agregaron controles de zoom reales en la vista ampliada (`75%` a `250%` en pasos de `25%`, botón `Ajustar`, clic directo en la hoja para alternar entre ajustar y `175%`, y atajos de teclado `+`, `-`, `0`).

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest tests/test_templates.py`: **14 passed** en 2.10s.
- `npm.cmd run lint` (`oxlint`): **0 errors** (108 warnings preexistentes).
- `npm.cmd run build` (`tsc -b && vite build`): exit code `0` (`✓ built in 5.27s`).
