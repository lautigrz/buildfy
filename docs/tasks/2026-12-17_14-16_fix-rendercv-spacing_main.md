# Fix: espaciado en Skills/Languages y ancho de ubicación en RenderCV

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 14:16 – 14:19 (duración aprox. 3 minutos)
- **Responsable:** Agente principal
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-template-previews`

## Qué se hizo

- En `templates/rendercv.typ`:
  - Se amplió `entries-date-and-location-width` de `4.4cm` a `5.8cm` para que ubicaciones largas como `"Buenos Aires, Argentina (Remote)"` entren en una sola línea sin partirse.
  - Se reemplazó `#parbreak()` por `#block(below: ...)` con espaciado limpio en las secciones `skills`, `languages` y `references` (evitando solapamiento vertical) y se aumentó `sections-space-between-text-based-entries` a `0.22cm`.
  - Se desactivó la justificación (`#set par(justify: false)`) en la columna derecha de tecnologías de `projects` para evitar espacios irregulares.
- Se regeneró `templates/previews/rendercv.png` (216 PPI) y se verificó visualmente.

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest tests/test_templates.py -v`: **14 passed** en 1.85s.
