# Fix: evitar caché obsoleta del navegador en vistas previas de plantillas

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 14:40 – 14:43 (duración aprox. 3 minutos)
- **Responsable:** Agente principal
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-template-previews`

## Qué se hizo

- En `src/server.py` (`_handle_template_preview`): se cambió `Cache-Control` de `public, max-age=3600` a `no-cache, no-store, must-revalidate` para que el navegador no retenga versiones viejas de los PNGs en disco.
- En `src/templates.py` (`templates_as_dicts`): se agregó el parámetro de versionado `&v=<mtime_ns>` al `preview_url` cuando el archivo PNG existe, forzando la recarga inmediata en el navegador ante cualquier regeneración.
- Se actualizaron las aserciones correspondientes en `tests/test_templates.py`.

## Validaciones ejecutadas

- `.\.venv\Scripts\python.exe -m pytest tests/test_templates.py -v`: **16 passed** en 2.20s.
