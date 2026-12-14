# CV / Atelier — interfaz

Frontend de escritorio para el pipeline de CV. React + Vite + Tailwind + shadcn/ui.
Electron lanza la CLI de Python por subprocess; no hay servidor HTTP.

Requiere Node.js 20.19+ o 22.12+ y el `.venv` de Python ya instalado en `cv-agent/`.

## Desarrollo

Desde `cv-agent/`:

```powershell
$env:GEMINI_API_KEY = "..."
cd frontend
npm install
npm run dev
```

`npm run dev` levanta Vite en `http://localhost:5173` y abre Electron. La ventana
hereda las variables de entorno de la terminal que la inicia.

## Build

```powershell
npm run build
npm start
```

`npm start` carga `dist/index.html` y usa el Python del `.venv` del proyecto.
Si el entorno está en otra ruta:

```powershell
$env:CV_AGENT_PYTHON = "C:\ruta\python.exe"
$env:CV_AGENT_ROOT = "C:\ruta\cv-agent"
```

## Verificación

Con el build hecho:

```powershell
node scripts/smoke-check.cjs   # carga la app y el ejemplo, sin llamar al LLM
node scripts/visual-check.cjs  # genera un CV real y capturas desktop/mobile
```

Las capturas quedan en `artifacts/` (ignorado por git).
