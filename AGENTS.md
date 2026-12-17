# AGENTS.md

CV generator: `jobs/*.txt` + `data/profile.json` (or `data/profiles/*.json`) -> LLM -> `TailoredCV` -> `templates/cv.typ` -> `output/*.pdf` (single page).
A React/Electron desktop UI shells out to the Python CLI; there is no HTTP server.

## Flujo de trabajo de agentes y Git

- **Agente principal y delegación en paralelo**: Un agente principal coordina cada tarea. Debe identificar subtareas independientes que puedan ejecutarse en paralelo y delegarlas a subagentes especializados, integrando luego los resultados y validando el conjunto antes de dar la tarea por terminada.
- **Git worktrees**: Se pueden usar `git worktree` (o workspaces aislados equivalentes) para aislar el trabajo paralelo de los agentes o múltiples ramas sin interferir con el directorio de trabajo principal; limpiar los worktrees temporales al finalizar.
- **Nueva rama por cada cambio**: Todo cambio nuevo debe realizarse en una rama dedicada (ej. `feat/...`, `fix/...`, `chore/...`) creada desde la rama base actualizada. No commitear cambios directamente en `main`.
- **Commit y Pull Request al finalizar**: Al completar la tarea y verificar las pruebas/checks correspondientes, realizar commit en la rama del cambio, hacer push al remoto y crear un Pull Request describiendo los cambios y las validaciones ejecutadas.
- **Documentación por tarea (`.md`)**: Cada tarea realizada —tanto por el agente principal como por cualquier subagente delegado— debe documentarse en un archivo `.md` individual dentro de `docs/tasks/`, usando un nombre que los diferencie (ej. `YYYY-MM-DD_HH-mm_<tarea>_<agente>.md`). Cada documento debe registrar: qué se hizo, quién la realizó (agente principal o subagente y su rol), qué modelo realizó el cambio, qué cambios aplicó (archivos y acciones) y cuánto tardó (duración o marcas de inicio y fin).

## Commands (run from repo root)

- Install: `python -m venv .venv`, activate it, then `python -m pip install -e ".[dev]"`.
- Tests: `python -m pytest` (config adds `-q`). Single test: `python -m pytest tests/test_tailor.py::test_name`.
- CLI: `python -m src.main --job jobs/ejemplo.txt --out output/cv.pdf`.
- Frontend: `cd frontend; npm install; npm run dev`. `npm run build` = `tsc -b && vite build`; `npm run lint` = `oxlint`; `npm start` loads the built app.
- UI checks (after `npm run build`): `node scripts/smoke-check.cjs` (no LLM), `node scripts/visual-check.cjs` (real LLM, needs an API key). Screenshots go to `frontend/artifacts/`.

## Non-obvious rules

- Always invoke Python from the repo root with `-m src.main` / `-m pytest`. Modules import as `src.*` and default paths resolve from the repo root; `python src/main.py` breaks.
- No `.env` auto-loading. Export API keys in the shell that starts the CLI or Electron; Electron inherits its parent process env.
- DeepSeek is a first-class provider: `DEEPSEEK_API_KEY`, `--provider deepseek`, default model `deepseek-flash`, base URL `https://api.deepseek.com` (override with `DEEPSEEK_BASE_URL`); thinking is disabled in its adapter.
- OpenRouter is also first-class: `OPENROUTER_API_KEY`, `--provider openrouter`, default model `openai/gpt-4o-mini`, base URL `https://openrouter.ai/api/v1` (override with `OPENROUTER_BASE_URL`); it reuses the OpenAI-compatible adapter and accepts `vendor/model` slugs.
- Ollama is a first-class local provider (`--provider ollama`, no API key required): default URL `http://localhost:11434` (`OLLAMA_BASE_URL`), default model `qwen3:4b` (or first detected model prioritizing `qwen*`), structured output via `/api/chat` `format=schema.model_json_schema()`, `think=false` (`OLLAMA_THINK`), `num_ctx=8192` (`OLLAMA_NUM_CTX`), timeout `240s` (`OLLAMA_TIMEOUT`). `provider_catalog()` exposes `local.ollama` with detection status/models.
- Stage routing: `--analysis-provider`/`--analysis-model` (`CV_ANALYSIS_PROVIDER`/`CV_ANALYSIS_MODEL`) route JobAnalyzer and ProfileMatcher; `--provider`/`--model` drive CV generation; `--judge-provider`/`--judge-model` (`CV_JUDGE_PROVIDER`/`CV_JUDGE_MODEL`) drive CvAuditor and AtsJudge. When the effective generation provider is `ollama` and neither `--judge`/`--audit` nor `--judge-provider`/`CV_JUDGE_PROVIDER` is explicitly set, audit/judge is skipped automatically to avoid doubling CPU latency.
- PII privacy (`src/privacy.py`): `redact_profile_for_llm` / `redact_profile_json_for_llm` mask `personal.name`, `email`, `phone`, `linkedin`, `github`, `portfolio`, and `references[].name`/`contact` before sending profile JSON to any LLM (`tailor.py`, `pipeline/generator.py`, `pipeline/auditor.py`), and `redact_text_pii` masks extracted PDF text before sending it to `judge_cv` / `CvAuditor`. Real `profile.personal` is still injected by `build_payload` when rendering the Typst PDF.
- `provider_catalog()` powers `cv:get-config`: it returns all providers with keys, the initial provider/model and per-provider model suggestions. The Electron UI passes explicit `--provider`/`--model`, so multiple keys do not require `CV_PROVIDER` in the desktop app. Keep `ConfigResponse` and `frontend/src/types/cv-agent.ts` in sync.
- Feedback (`ResultNotes`, `FeedbackNotes`) belongs in the full-width app footer, not the brief sidebar; the job description textarea stays fixed-height and scrolls internally.
- `.venv` lives at the repo root and Electron expects `<root>/.venv`. Override with `CV_AGENT_PYTHON` / `CV_AGENT_ROOT` when it is elsewhere.
- Exit codes are part of the contract: `0` = ATS pass, `1` = PDF generated but ATS failed, `2` = pipeline error. Do not collapse them.
- `--progress` emits `@@PROGRESS {json}` lines on stderr; `--result-json` writes the machine-readable UI payload. `frontend/electron/main.cjs` parses both formats; keep them stable.
- Company research is optional (`--company` / `--company-url`, UI fields). `src/company.py` fetches only `http`/`https` with timeout and size limits, and failures are non-fatal: the CV still generates with the company name as context. The new `company` progress stage must stay in sync with `ProgressEvent`/`RunStage`.
- Company research is context for the summary only: never turn company facts into candidate experience, achievements, metrics, or technologies. When fetch fails, `researched=false` and the reason is shown in the footer. Keep `CompanyBrief`/`company` in sync across `schema.py`, `main.py`, `feedback.py`, and `frontend/src/types/cv-agent.ts`.
- The UI language selector sends `--lang es|en` (or nothing for auto-detect). Profiles may include optional English equivalents (`company_en`, `title_en`, `name_en`, `degree_en`, `institution_en`, `issuer_en`, `name_en`/`level_en`); the prompt uses them for `en` and the validator/feedback accept either the base or English value. Never accept a translated proper field that has no English equivalent in the profile.
- Rendering copies the template and a generated `data.json` into a temp dir, so the template must read `json("data.json")` and cannot rely on sibling files. `src/templates.py` registers 6 vendored Typst Universe templates (`silver-dev-cv` default in `templates/cv.typ`, `basic-resume`, `modern-cv`, `rendercv`, `cv-soft-and-hard`, `pro-academic-cv`) backed by `templates/vendor/typst/packages`; `render.py` passes that path as Typst's package path. `--template <id|path>` selects a template in CLI (`main` and `rerender`), `src/server.py` exposes `GET /api/templates` and forwards `template` on generate/rerender, and result JSON includes `"template"`. The Python `typst` package is preferred, CLI `typst` is the fallback.
- Render/ATS tests auto-skip when Typst is unavailable (`typst_available`). Touch rendering only with Typst installed and run the full suite.
- The `rerender` subcommand (`src/rerender.py`, `src/main.py`) recompiles an edited `TailoredCV` JSON to PDF + technical ATS verification without LLM calls; the result JSON includes `cv` (`TailoredCV`) and `manual_edit` (`None` on normal generation, or edit/warning/trim metadata on `rerender`). Keep this payload contract in sync across `src/main.py`, `src/server.py`, `frontend/electron/main.cjs`, and `frontend/src/types/cv-agent.ts`.
- Requires Python 3.11+ and Node 20.19+ or 22.12+.

## Domain invariants

- The selected profile (`data/profile.json` or `data/profiles/*.json`) is the single source of truth. The LLM may only select, reorder, and rephrase existing content.
- `summary` is generated only from `summary_base`: the prompt forbids adding technologies, achievements, metrics, projects, companies, education, or certifications that are absent there, and `validate_against_profile` rejects those terms plus percentages not present in `summary_base`. On the final attempt, `tailor_cv` drops the offending summary sentences and, if the result is too thin, rebuilds a summary from `summary_base` (role + job-relevant technologies + objective) instead of failing the whole CV.
- `src/tailor.py:validate_against_profile` is the anti-invention guard. Adding a `Profile`/`TailoredCV` field requires updating `schema.py`, the prompt, the template, this validator, and tests; `tests/test_tailor.py` asserts rejections for invented companies, titles, dates, technologies, percentages, issuers, skills, keywords, gaps, and filler adjectives (`Experto`, `Apasionado`, `Innovador`, `Líder`). Narrative text must state verifiable actions, not labels.
- Project/technology selection must follow the job description (e.g. Java + TypeScript jobs should surface projects covering each); the validator still only checks that selections exist in the profile.
- Skill items are accepted when backed by the profile's skills, tags, project technologies, or narrative prose. The first attempt rejects unsupported skills; the final attempt drops them instead of failing the whole CV. If the model omits `skills` or none of its groups survive, the final attempt fills a fallback group from the profile's skills matched to the job (it still fails if the profile has no usable skills).
- Hard limits in `src/schema.py`: summary <= 320 chars and <= 3 lines; 3-5 bullets per role; 1-4 bullets per project; max 4 projects; at least one skill group, max 4 groups and 8 items per group; max 3 certifications; keywords 1-5 words. The prompt asks the LLM for <= 2 projects, <= 3 certifications, <= 4 skill groups with <= 8 items and 3-4 bullets per role.
- Completed education must be written in the past tense. `validate_against_profile` rejects present-study markers (`cursando`, `currently pursuing`, etc.) when every education entry has a past end date.
- The rendered CV must be exactly one A4 page. `render_cv_single_page` compacts layout first, then trims projects/certs/bullets/roles; `ats.py` fails any output with more than one page.
- Profiles live in `data/profile.json` (default) plus `data/profiles/*.json`. `src/profiles.py` lists/resolves/imports them; Electron validates the selected profile id before spawning Python.
- ATS score is approximate 0-100: ATS structure 20, keywords 20, requirements covered vs gaps 20, facts/metrics 15, experience 10, technologies/tools 10, languages 5. Any non-empty `gaps` caps the score at 99. Keep `ats_score`, `score_components`, and the UI result type in sync.
- `src/feedback.py` explains selected projects, technologies and experiences, and why alternatives were left out; it also explains how the summary used the company research. The UI also shows `gaps` as "Faltantes para el puesto". Keep the `feedback` payload shape in sync across `main.py`, `frontend/src/types/cv-agent.ts`, and the feedback UI.
- Links are rendered as contextual labels (`GitHub`, `LinkedIn`, `Portfolio`, `Repo`, `Credencial`) instead of raw URLs; ATS contact checks accept those labels.
- Reported keywords must appear literally in both the job description and the generated CV; keywords that fail either check are dropped from the report, and the LLM retries only when none remain. Gaps must not appear in the CV. Violations retry the LLM once (2 attempts total); unsupported skills are filtered on that final attempt.
- User-facing copy (README, CLI errors, UI strings) is Spanish. Keep it that way.

## Layout

- `src/main.py` CLI orchestration; `providers.py` Anthropic/Gemini/OpenAI/DeepSeek/OpenRouter adapters; `company.py` optional company research; `render.py`; `ats.py`; `schema.py`.
- `frontend/electron/main.cjs` IPC and Python subprocess bridge; `frontend/src` React + shadcn/ui; `frontend/scripts` Playwright checks.
- `templates/*.typ` (`cv.typ`, `basic-resume.typ`, `modern-cv.typ`, `rendercv.typ`, `cv-soft-and-hard.typ`, `pro-academic-cv.typ`), `templates/vendor/typst/packages` (vendored Typst Universe packages), `src/templates.py`, `jobs/ejemplo.txt`, `tests/conftest.py` fixtures, `output/` (gitignored except `.gitkeep`).
