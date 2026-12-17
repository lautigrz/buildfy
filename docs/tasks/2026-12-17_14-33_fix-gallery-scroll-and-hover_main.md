# Fix: preservar scroll al volver en galería y hover negro en "Usar diseño"

- **Fecha:** 2026-12-17
- **Hora de inicio / fin:** 14:33 – 14:35 (duración aprox. 2 minutos)
- **Responsable:** Agente principal
- **Modelo:** Gemini 4 Neon
- **Rama:** `feat/f8-2-template-previews`

## Qué se hizo

- En `frontend/src/components/template-gallery-dialog.tsx`:
  - Se guardó `scrollTop` del contenedor de la galería (`galleryScrollRef` + `savedScrollTopRef`) al abrir una vista ampliada y se restauró en `useLayoutEffect` al volver a la grilla (reseteándolo solo al cerrar el modal).
  - Se fijó el hover del botón `"Usar diseño"` a `hover:border-black! hover:bg-black! hover:text-white!` para evitar que `hover:bg-muted` de `variant="outline"` lo sobrescriba con fondo gris.

## Validaciones ejecutadas

- `npx.cmd oxlint src/components/template-gallery-dialog.tsx`: **0 warnings, 0 errors**.
- `npm.cmd run build` (`tsc -b && vite build`): exit code `0` (`✓ built in 1.11s`).
