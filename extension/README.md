# Extensión de navegador para buildfy (Manifest V3)

Extensión sin paso de compilación (*zero-build*) compatible con **Chrome**, **Microsoft Edge** y **Brave** para extraer ofertas laborales directamente desde portales de empleo (**LinkedIn**, **Computrabajo**, **Bumeran**, **ZonaJobs**, **Indeed** o cualquier sitio web), analizar la compatibilidad con tu perfil en tu servidor local de **buildfy** y enviar la oferta (junto con el pre-análisis) al generador de CV con un clic.

## Instalación en Chrome, Edge o Brave

1. Asegurate de tener corriendo tu servidor local de **buildfy**:
   - Producción / local: `python -m src.server --port 8000` (desde la raíz del repositorio)
   - Desarrollo: `cd frontend && npm run dev` (inicia la API en `http://127.0.0.1:8000` y Vite en `http://localhost:5173`)
2. Abrí la página de extensiones de tu navegador:
   - **Chrome**: `chrome://extensions`
   - **Edge**: `edge://extensions`
   - **Brave**: `brave://extensions`
3. Activá el **Modo de desarrollador** (*Developer mode*).
4. Hacé clic en **Cargar descomprimida** (*Load unpacked*) y seleccioná la carpeta `extension/` de este repositorio.
5. (Opcional) Fijá el ícono de **buildfy** en la barra de herramientas para acceder más rápido.

## Vincular el token local

La extensión se comunica únicamente con tu instancia local de `buildfy` (`http://127.0.0.1:8000` o `http://localhost:*`) y requiere el token local para proteger tus perfiles:

1. Abrí **buildfy** en el navegador y hacé clic en el botón **Extensión** en la barra superior.
2. Copiá el **Token local** mostrado en el modal.
3. Hacé clic en el ícono de la extensión **buildfy** y abrí la configuración (`⚙`).
4. Pegá el token en **Token local** y verificá la **URL de buildfy (API)** (por defecto `http://127.0.0.1:8000`).
   - Si estás usando el servidor de desarrollo de Vite (`npm run dev`), podés completar **URL de la app web (opcional)** con `http://localhost:5173` para que el botón de envío abra o enfoque esa pestaña.
5. Hacé clic en **Guardar y conectar**. El indicador del encabezado debería cambiar a **Conectado** y cargar tus perfiles.

## Cómo usarla

1. Navegá a una oferta laboral en LinkedIn, Computrabajo, Bumeran, ZonaJobs, Indeed o la página de carreras de cualquier empresa.
   - **Tip:** Si una página tiene un formato inusual, seleccioná con el mouse el texto de la descripción del puesto antes de abrir la extensión: la selección tiene prioridad automática.
2. Abrí la extensión **buildfy**:
   - Revisá el portal detectado, el título, la empresa y la descripción (podés expandir **Ver / editar descripción extraída** si querés ajustar algo antes de analizar).
   - Elegí el perfil a evaluar.
3. Hacé clic en **Analizar compatibilidad** para ver en el mismo popup el puntaje de ajuste (`%`), veredicto (`Alto` / `Medio` / `Bajo`), requisitos cubiertos, faltantes clave y esquema de CV recomendado.
4. Hacé clic en **Enviar a buildfy para generar CV** para abrir o enfocar tu pestaña de **buildfy** con la oferta y el pre-análisis ya cargados.

## Solución de problemas

- **Sin conexión**: verificá que `python -m src.server` esté en ejecución en el puerto configurado (por defecto `8000`) y que la URL no tenga errores de escritura.
- **Token requerido**: el token local se regenera o puede haber cambiado; copialo nuevamente desde el botón **Extensión** en buildfy y guardalo en configuración (`⚙`).
- **No se pudo leer la página**: los navegadores bloquean scripts en páginas internas (`chrome://`, `edge://`, Chrome Web Store). Abrí una pestaña con una oferta web normal y presioná **Re-escanear**.
- **Faltan detalles de la oferta**: en sitios con carga diferida (como LinkedIn), esperá a que cargue la descripción del panel derecho y presioná **Re-escanear**, o seleccioná el texto manualmente y volvé a abrir el popup.
