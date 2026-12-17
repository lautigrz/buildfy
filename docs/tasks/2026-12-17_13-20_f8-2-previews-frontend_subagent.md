# F8.2 — Galería visual de vistas previas de plantillas (Frontend)

- **Inicio**: `2026-12-17 13:20`
- **Fin**: `2026-12-17 13:23`
- **Duración**: ~3 minutos
- **Responsable**: Subagente F8.2 Previews Frontend Engineer
- **Modelo**: Gemini 4 Neon
- **Rama**: `feat/f8-2-template-previews`

## Qué se hizo

Se implementó la galería visual de vistas previas de plantillas de CV en el frontend de `buildfy`, permitiendo comparar los diseños en formato A4, inspeccionar cada plantilla en vista ampliada y seleccionarla tanto antes de generar el CV como desde el visor PDF (aplicando cambio instantáneo sin volver a llamar al LLM cuando ya existe un CV generado).

## Archivos modificados y creados

1. **`frontend/src/types/cv-agent.ts`**:
   - Se agregó la propiedad opcional `preview_url?: string` en `CvTemplateOption`.
2. **`frontend/src/components/template-gallery-dialog.tsx`** *(nuevo)*:
   - Modal basado en `Dialog` (`DialogContent`, `DialogHeader`, `DialogTitle`, `DialogDescription`), `Button` y `Badge` con scroll interno `scroll-slim`.
   - **Vista Galería**: grilla responsiva (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4`) con tarjetas A4 (`aspect-[210/297]`), carga diferida (`loading="lazy"`), fallback elegante en caso de error de imagen (`onError`), badge `"Activa"`, botón de lupa (`ZoomIn`) para vista ampliada, metadatos (`name`, `style`, `description`, `package`) y botón `"Usar diseño"` / `"Seleccionada"`.
   - **Vista Ampliada**: imagen A4 grande (`max-h-[70vh]`) centrada sobre fondo neutro con sombra, metadatos, botón `"Volver a la galería"` (`ArrowLeft`) y botón `"Usar esta plantilla"`.
   - Cuando `canQuickSwitch` es `true`, informa al usuario que el cambio se aplica al CV generado al instante sin volver a llamar al LLM.
   - Resuelve `tpl.preview_url` con fallback a `/api/templates/preview?id=${encodeURIComponent(tpl.id)}`.
3. **`frontend/src/components/brief-panel.tsx`**:
   - Se agregó la prop opcional `onOpenTemplateGallery?: () => void`.
   - Se añadió el botón compacto `"Ver diseños"` (ícono `LayoutGrid`) en la fila de la etiqueta `"Plantilla"` junto al selector `#template-select`.
4. **`frontend/src/components/proof-panel.tsx`**:
   - Se agregó la prop opcional `onOpenTemplateGallery?: () => void`.
   - Se añadió el botón de ícono (`size-8`, `LayoutGrid`) con `Tooltip` `"Ver galería de plantillas"` junto al selector rápido de plantillas en la toolbar del visor PDF cuando `canEdit && onOpenTemplateGallery`.
5. **`frontend/src/App.tsx`**:
   - Se agregó `preview_url: "/api/templates/preview?id=<id>"` en cada entrada de `FALLBACK_TEMPLATES`.
   - Se incorporó el estado `templateGalleryOpen` y el handler `handleSelectTemplateFromGallery` (cierra el modal y ejecuta `handleQuickTemplateChange` si ya hay CV generado, o actualiza `templateId` en caso contrario).
   - Se conectó `onOpenTemplateGallery` en `BriefPanel` y `ProofPanel`, y se montó `<TemplateGalleryDialog />`.

## Validaciones ejecutadas

- `cd frontend; npm.cmd run lint` (`oxlint`): **0 errores** (108 warnings preexistentes en el repo; 0 warnings nuevos en los archivos creados/modificados).
- `cd frontend; npm.cmd run build` (`tsc -b && vite build`): **0 errores** de TypeScript 7 estricto y bundle de producción compilado correctamente (`built in 1.13s`).
