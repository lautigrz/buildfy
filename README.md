# buildfy

Generador local de CVs en **PDF de una sola página A4** optimizados para filtros **ATS**, impulsado por LLMs con **guardia anti-invención**, **múltiples esquemas de CV (IT y General / No-IT)**, **selección granular de secciones** y un **Juez ATS independiente** que evalúa la probabilidad real de pasar el filtro.

> **Principio central:** tu perfil JSON es la única fuente de verdad. El modelo solo **selecciona, ordena y reformula** hechos que existen en tu perfil; nunca inventa empresas, fechas, tecnologías, métricas, certificaciones ni referencias.

---

## ¿Qué resuelve?

Adaptar un CV manualmente para cada aviso lleva tiempo y suele romper el formato o dejar fuera palabras clave importantes. `buildfy` automatiza el proceso manteniendo control total sobre la veracidad y el diseño:

- **Múltiples perfiles y esquemas:** usá el mismo perfil (o varios JSON en `data/profiles/`) para postularte tanto a puestos **IT** (con proyectos, stack técnico y links a GitHub/Portfolio) como a puestos **fuera de IT** (*General / Primer empleo*: comercio, logística, reposición, atención al cliente, administración), ocultando secciones irrelevantes y adaptando títulos y tono.
- **Secciones activables a medida:** elegí qué secciones incluir en cada generación (`Resumen`, `Experiencia`, `Proyectos`, `Habilidades`, `Educación`, `Certificaciones / Cursos`, `Idiomas`, `Referencias`) y si mostrar links técnicos.
- **Diseño limpio en 1 página A4 con múltiples plantillas:** compila con **Typst** usando 6 plantillas oficiales vendorizadas de Typst Universe (`silver-dev-cv`, `basic-resume`, `modern-cv`, `rendercv`, `cv-soft-and-hard` y `pro-academic-cv`), todas optimizadas para pasar el chequeo ATS en una sola columna y ajustar automáticamente tipografía/márgenes o recortar contenido secundario para no superar una página.
- **Evaluación en dos capas (Chequeo técnico + Juez ATS):**
  1. **Chequeo técnico determinístico (`src/ats.py`)**: valida texto extraíble, longitud de 1 página, contacto y orden de secciones.
  2. **Juez ATS independiente (`src/judge.py`)**: una segunda llamada al LLM evalúa **únicamente el texto extraído del PDF final** frente a la descripción original del puesto, clasifica requisitos **excluyentes** vs. **deseables**, aplica topes estrictos si falta un excluyente y entrega recomendaciones accionables.
- **Sin basura de archivos:** los PDFs de vista previa se generan en una carpeta temporal y **se borran automáticamente** si no los descargás. Al guardar, elegís el nombre del archivo, se guarda en `CV_OUTPUT_DIR` (configurable en `.env`) y te avisa antes de reemplazar un archivo existente.
- **Escenarios de prueba integrados:** incluye avisos de ejemplo de **alto, medio y bajo encaje** tanto para IT como para General para validar rápidamente el comportamiento del ATS y del Juez.

---

## Arquitectura

```mermaid
flowchart LR
    subgraph Interfaces
        CLI["CLI\npython -m src.main"]
        UI["Frontend React + Vite\n(Web)"]
        Server["Servidor local HTTP/SSE\n(src/server.py)"]
        UI --> Server
    end

    subgraph Pipeline["Pipeline Python (src/)"]
        Inputs["Perfil JSON (profiles.py)\nEsquema y Secciones (cv_schemas.py)\nEmpresa opcional (company.py)"]
        Tailor["Generación + Anti-invención\n(tailor.py + providers.py + schema.py)"]
        Render["Compilación Typst 1 pág.\n(render.py + templates/cv.typ)"]
        ATS["Chequeo técnico ATS\n(ats.py)"]
        Judge["Juez ATS independiente\n(judge.py)"]
        Feedback["Feedback de selección\n(feedback.py)"]

        Inputs --> Tailor --> Render --> ATS --> Judge --> Feedback
    end

    CLI --> Inputs
    Server --> Inputs
    Render -->|"Preview temporal\n(se borra si no se descarga)"| UI
    UI -->|"Guardar con nombre\n+ chequeo de reemplazo"| Out["CV_OUTPUT_DIR\n(default: output/)"]
```

### Capas principales

1. **Modelos y esquemas (`src/schema.py`, `src/cv_schemas.py`, `src/profiles.py`)**
   - `Profile` soporta categorías estándar de IT y **categorías dinámicas en `skills`** (ej. `reposicion_y_logistica`, `herramientas_administrativas`, `habilidades_blandas`), además de `personal.availability`, `references` y `default_schema`.
   - `cv_schemas.py` centraliza los presets (`it` y `general`), sus etiquetas en ES/EN, secciones por defecto y visibilidad de links técnicos y disponibilidad.
2. **Proveedores LLM, modo local (Ollama) y privacidad PII (`src/providers.py`, `src/privacy.py`, `src/tailor.py`, `src/company.py`)**
   - Soporta **Gemini**, **Anthropic**, **OpenAI** (y gateways compatibles), **DeepSeek**, **OpenRouter** y **Ollama** local (sin API key, usando salida estructurada nativa por JSON Schema).
   - **Router por etapas:** podés combinar un modelo local o económico para análisis/matching (`--analysis-provider`, `--analysis-model`) con otro proveedor para generación (`--provider`, `--model`) y otro para auditoría/juez (`--judge-provider`, `--judge-model`). Cuando el generador efectivo es `ollama` y no se pasa `--judge` ni `--judge-provider`, se omite automáticamente la auditoría/juez para no duplicar tiempos en CPU.
   - **Privacidad PII hacia LLMs (`src/privacy.py`):** antes de enviar el perfil o el texto extraído del PDF a cualquier LLM, se reemplazan automáticamente nombre (`[CANDIDATO]`), email (`[EMAIL]`), teléfono (`[TELEFONO]`), links personales (`linkedin`, `github`, `portfolio`) y contactos de referencias (`[REFERENCIA]`, `[CONTACTO]`). Los datos reales se inyectan únicamente al renderizar el PDF final con Typst.
   - `tailor.py` construye prompts dinámicos según el esquema y las secciones habilitadas, valida con Pydantic v2 y ejecuta `validate_against_profile` para rechazar cualquier dato inventado, porcentaje no respaldado, estudio finalizado en presente o adjetivo de relleno. Si el modelo omite links de proyectos o certificaciones presentes en el perfil, los restaura automáticamente.
   - `company.py` (opcional) descarga el sitio oficial de la empresa indicada para orientar únicamente el ángulo del resumen, sin agregar hechos al candidato.
3. **Renderizado a 1 página y catálogo de plantillas (`src/render.py`, `src/templates.py`, `templates/*.typ`)**
   - `src/templates.py` centraliza el catálogo de 6 plantillas Typst oficiales vendorizadas en `templates/vendor/typst/packages`: `silver-dev-cv` (por defecto, `templates/cv.typ`), `basic-resume`, `modern-cv`, `rendercv`, `cv-soft-and-hard` y `pro-academic-cv`. Se seleccionan con `--template <id|ruta>` en CLI o vía `GET /api/templates` y el parámetro `template` en `src/server.py`.
   - Escribe `data.json` + plantilla en un directorio temporal y compila con el paquete Python `typst` (fallback al CLI `typst`).
   - `render_cv_single_page` compacta layout y recorta gradualmente secciones secundarias si supera 1 página A4.
4. **Verificación ATS, Juez y Feedback (`src/ats.py`, `src/judge.py`, `src/feedback.py`)**
   - `ats.py` extrae el texto real del PDF (`pdftotext` o `pypdf`) y verifica legibilidad, longitud, contacto y orden de secciones según el esquema activo.
   - `judge.py` evalúa el texto del PDF contra el aviso con una rúbrica de 100 puntos (`must_have` 40, experiencia 25, keywords/herramientas 20, claridad/rubro 15) y aplica topes determinísticos (máx. 65 con 1 excluyente faltante, máx. 45 con 2+, máx. 40 si falla un chequeo técnico duro).
   - `feedback.py` explica qué proyectos, habilidades y experiencias se priorizaron y qué quedó fuera.
5. **Interfaces (`frontend/`, `extension/`, `src/server.py`, `src/extension_bridge.py`, `src/samples.py`)**
   - **Web local:** `src/server.py` expone la API por HTTP/SSE (con progreso en tiempo real vía SSE) y sirve el build estático de la interfaz React + Vite (`frontend/`).
   - **Extensión de navegador (`extension/`):** extensión Manifest V3 (Chrome / Edge / Brave) con extractores DOM para LinkedIn, Computrabajo, Bumeran, ZonaJobs, Indeed y fallback universal (selección, JSON-LD `JobPosting`, contenido principal). Analiza compatibilidad en el popup y envía ofertas al Generador reutilizando el pre-análisis cacheado, protegida con token local y CORS restringido en `127.0.0.1`.
   - **Catálogo de ejemplos:** `src/samples.py` lista y carga los escenarios de prueba de `jobs/*.txt`.

---

## Estructura del proyecto

```text
buildfy/
├── data/
│   ├── profile.json                  # perfil IT por defecto
│   └── profiles/                     # perfiles adicionales (ej. general.json)
├── jobs/
│   ├── ejemplo.txt                   # ejemplo base
│   ├── it-alto-encaje.txt            # escenarios de prueba IT (alto/medio/bajo)
│   ├── it-encaje-medio.txt
│   ├── it-bajo-encaje.txt
│   ├── general-alto-encaje.txt       # escenarios de prueba General (alto/medio/bajo)
│   ├── general-bajo-encaje.txt
│   └── general-muy-bajo-encaje.txt
├── templates/
│   ├── cv.typ                        # plantilla por defecto (silver-dev-cv)
│   ├── basic-resume.typ              # wrapper basic-resume (Jake's Resume)
│   ├── modern-cv.typ                 # wrapper modern-cv (Awesome CV)
│   ├── rendercv.typ                  # wrapper rendercv (Ingeniería)
│   ├── cv-soft-and-hard.typ          # wrapper cv-soft-and-hard (Habilidades)
│   ├── pro-academic-cv.typ           # wrapper pro-academic-cv (Académica)
│   └── vendor/typst/packages/        # paquetes Typst Universe vendorizados
├── src/
│   ├── main.py                       # CLI principal
│   ├── server.py                     # servidor HTTP/SSE local (incluye GET /api/templates)
│   ├── templates.py                  # catálogo y resolución de plantillas Typst
│   ├── cv_schemas.py                 # presets de esquemas (it, general) y secciones
│   ├── schema.py                     # modelos Pydantic (Profile, TailoredCV, etc.)
│   ├── profiles.py                   # descubrimiento, resolución e importación
│   ├── samples.py                    # catálogo de avisos de ejemplo
│   ├── providers.py                  # Gemini / Anthropic / OpenAI / DeepSeek / OpenRouter
│   ├── company.py                    # investigación opcional del sitio de la empresa
│   ├── tailor.py                     # prompts dinámicos, reintento y anti-invención
│   ├── render.py                     # Typst -> PDF + ajuste automático a 1 página
│   ├── ats.py                        # verificación técnica ATS determinística
│   ├── judge.py                      # juez ATS independiente (LLM + calibración)
│   ├── feedback.py                   # explicación de selección y omisiones
│   └── env.py                        # cargador liviano de .env
├── frontend/
│   └── src/                          # React + Vite + TypeScript + Tailwind + shadcn/ui
├── extension/                        # Extensión Manifest V3 (Chrome / Edge / Brave)
├── tests/                            # suite Pytest (370 tests)
└── output/                           # carpeta de salida por defecto (gitignored)
```

---

## Requisitos e instalación

- **Python 3.11+**
- **Node.js 20.19+ o 22.12+** (para la UI React / Vite)
- Una API key de **Gemini**, **Anthropic**, **OpenAI**, **DeepSeek** u **OpenRouter** (o `CV_BASE_URL` local compatible con OpenAI).
- **Typst** ya viene incluido mediante el paquete Python `typst` (el CLI es opcional como fallback).

```powershell
# Backend Python (desde la raíz del repo)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

# Frontend React / Vite
cd frontend
npm install
```

---

## Configuración (`.env` o variables de entorno)

Creá un archivo `.env` en la raíz del proyecto (ignorado por git) o exportá las variables en tu terminal:

| Variable | Descripción |
| --- | --- |
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | API key de Google Gemini (default: `gemini-2.5-flash`). |
| `ANTHROPIC_API_KEY` | API key de Anthropic (default: `claude-sonnet-4-5`). |
| `OPENAI_API_KEY` | API key de OpenAI o endpoint compatible (default: `gpt-4o-mini`). |
| `DEEPSEEK_API_KEY` | API key de DeepSeek (default: `deepseek-flash`). |
| `OPENROUTER_API_KEY` | API key de OpenRouter (default: `openai/gpt-4o-mini`). |
| `OLLAMA_BASE_URL` | URL de Ollama local (default: `http://localhost:11434`, sin API key). |
| `OLLAMA_NUM_CTX` | Ventana de contexto para Ollama (default: `8192`). |
| `OLLAMA_THINK` | Habilita o deshabilita el modo thinking en Ollama (default: `false`). |
| `CV_PROVIDER` / `CV_MODEL` | Proveedor y modelo por defecto para la CLI. |
| `CV_ANALYSIS_PROVIDER` / `CV_ANALYSIS_MODEL` | Proveedor y modelo opcional para análisis del puesto y matching (default: el mismo del generador). |
| `CV_JUDGE_PROVIDER` / `CV_JUDGE_MODEL` | Proveedor y modelo opcional para auditoría y Juez ATS (default: el mismo del generador). |
| `CV_OUTPUT_DIR` | Directorio donde se guardan los PDFs descargados desde la UI (default: `output`). |

---

## Uso

### 1. Interfaz web local (navegador)

Para desarrollo (levanta en paralelo el servidor Python `src.server` y Vite con recarga en caliente):

```powershell
cd frontend
npm run dev
```

Para compilar y correr el build local de producción servido directamente por Python:

```powershell
cd frontend
npm run build
cd ..
python -m src.server --port 8000
```

Abrí `http://127.0.0.1:8000` en tu navegador.

### 2. Línea de comandos (CLI)

Invocá siempre desde la raíz del repositorio con `-m src.main`:

```powershell
# CV IT (esquema por defecto + juez ATS activado)
python -m src.main --job jobs/it-alto-encaje.txt --out output/cv-it.pdf

# CV General / Primer empleo (sin proyectos ni links técnicos)
python -m src.main --job jobs/general-alto-encaje.txt --out output/cv-general.pdf `
  --profile general.json --schema general

# Personalizando secciones y omitiendo el juez ATS
python -m src.main --job jobs/general-alto-encaje.txt --out output/cv-custom.pdf `
  --profile general.json --schema general `
  --sections summary,experience,skills,education,languages --no-tech-links --no-judge
```

Flags principales: `--job`, `--out`, `--profile`, `--template <id|ruta>`, `--schema {it,general}`, `--sections`, `--tech-links` / `--no-tech-links`, `--lang {es,en}`, `--company`, `--company-url`, `--provider`, `--model`, `--analysis-provider`, `--analysis-model`, `--judge` / `--no-judge`, `--judge-provider`, `--judge-model`, `--keep-json`, `--progress`, `--result-json`.

Códigos de salida: `0` = ATS técnico pass, `1` = PDF generado con observaciones ATS, `2` = error de pipeline.

### 3. Perfiles v2 y migración (`profile-upgrade`)

`buildfy` mantiene compatibilidad con perfiles **v1**, pero recomienda el formato **`Profile` v2** (`"schema_version": 2`, ver plantilla en `data/profile.example.json`), que incorpora:

- **IDs estables** (`exp_*`, `resp_*`, `ach_*`, `proj_*`, `skill_*`, `edu_*`, `cert_*`, `lang_*`) para trazar cada afirmación del perfil.
- **Separación explícita de `responsibilities` y `achievements`** dentro de cada experiencia laboral (con soporte para `metrics`).
- **`skill_entries` estructuradas** con `category`, `concept`, `synonyms`, `proficiency` (`"proven"`, `"basic"` o `"unspecified"`) y `evidence_ids` que referencian evidencias reales del perfil.

Para migrar un perfil v1 existente a v2:

```powershell
# Guardar el perfil migrado en un archivo nuevo
python -m src.main profile-upgrade data/profile.json --out data/profile.v2.json

# Actualizar el archivo existente en el lugar
python -m src.main profile-upgrade data/profile.json --in-place

# Validar sin modificar si el archivo ya está en v2 canónico (0 = al día, 1 = requiere migración)
python -m src.main profile-upgrade data/profile.json --check
```

Si no pasás `--out`, `--in-place` ni `--check`, imprime el JSON v2 por `stdout` y el resumen en `stderr`.

### 4. Editar el CV generado

Podés ajustar manualmente el JSON del `TailoredCV` generado (por ejemplo el resumen, bullets o habilidades) y recompilar el PDF y el chequeo ATS técnico sin volver a llamar al LLM:

```powershell
python -m src.main rerender --cv output/cv-editado.json --job jobs/it-alto-encaje.txt `
  --out output/cv.pdf --base-result output/result.json --result-json output/rerender-result.json
```

El subcomando `rerender` valida la estructura básica, recopila avisos no bloqueantes respecto al perfil original, reajusta el PDF a una página A4 con Typst y actualiza el score técnico ATS.

---

## Tests y verificaciones

```powershell
# Suite completa de Python (schema, esquemas de CV, anti-invención, Typst, ATS, juez, servidor, CLI)
python -m pytest

# Build y lint del frontend
cd frontend
npm run build
npm run lint
```
