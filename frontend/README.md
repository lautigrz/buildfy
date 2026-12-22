# buildfy — interfaz web

Interfaz web local para el pipeline de generación de CVs de **buildfy**, construida con **React + Vite + TypeScript + Tailwind CSS + shadcn/ui**.

El frontend se comunica con el servidor local de Python (`python -m src.server`) a través de HTTP y eventos **SSE** (Server-Sent Events) para recibir el progreso en tiempo real.

## Requisitos

- **Node.js 20.19+ o 22.12+** (y `npm`)
- Entorno virtual `.venv` de Python instalado en la raíz del repositorio (`python -m pip install -e ".[dev]"`)

## Instalación

```powershell
cd frontend
npm install
```

## Desarrollo

Para levantar el servidor Python (`src.server`) y Vite en paralelo con recarga en caliente:

```powershell
cd frontend
npm run dev
```

Si ya tenés corriendo el servidor backend por separado y solo querés iniciar Vite:

```powershell
cd frontend
npm run dev:ui
```

## Build de producción / uso local

Compilá el bundle estático y servilo desde el servidor local de Python:

```powershell
cd frontend
npm run build
cd ..
python -m src.server --port 8000
```

Luego abrí `http://127.0.0.1:8000` en tu navegador.

## Lint

```powershell
cd frontend
npm run lint
```
