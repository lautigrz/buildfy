# Contribuir a buildfy

¡Gracias por tu interés en contribuir a **buildfy**! Esta guía describe cómo configurar el entorno local, correr las verificaciones y enviar Pull Requests de forma segura.

---

## Requisitos previos

- **Python 3.11+**
- **Node.js 20.19+ o 22.12+** (y `npm`)
- **Git**

---

## Configuración del entorno local

### 1. Backend (Python)

Desde la raíz del repositorio:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

En Linux o macOS, activá el entorno con `source .venv/bin/activate`.

Si querés probar la generación con un LLM, copiá `.env.example` a `.env` y completá al menos una API key (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` u `OPENROUTER_API_KEY`).

### 2. Frontend (React / Electron)

```powershell
cd frontend
npm install
```

---

## Tests y verificaciones antes de enviar un PR

Todo cambio debe pasar las verificaciones del backend y del frontend:

```powershell
# Desde la raíz del repositorio (con .venv activado)
python -m pytest

# Desde frontend/
cd frontend
npm run lint
npm run build
```

---

## Regla estricta de privacidad y datos sensibles

**Nunca** incluyas información personal ni credenciales en tus commits o Pull Requests. Está terminantemente prohibido commitear:

- `.env` o cualquier API key / token.
- `data/profile.json` o archivos reales en `data/profiles/*.json` (solo se permiten archivos `*.example.json` con datos ficticios).
- Archivos `.pdf` generados (como salidas en `output/` o CVs personales).
- Bases de datos locales (`data/*.db`, `data/*.sqlite*`).

Antes de commitear, revisá siempre `git status` y `git diff` para asegurarte de que no se haya incluido ningún dato privado.

---

## Flujo de ramas y Pull Requests

1. Creá una rama nueva a partir de `main` con un nombre descriptivo (por ejemplo, `feat/nueva-funcion` o `fix/corregir-ats`).
2. Hacé cambios acotados y focalizados, agregando o actualizando tests cuando corresponda.
3. Ejecutá `python -m pytest`, `npm run lint` y `npm run build` y confirmá que pasen sin errores.
4. Verificá que no haya archivos privados ni credenciales en tu `git diff`.
5. Abrí un Pull Request hacia `main` explicando qué problema resuelve el cambio, cómo se probó y cualquier consideración relevante.
