"""Servidor HTTP local para usar buildfy desde el navegador."""

from __future__ import annotations

import argparse
import atexit
import base64
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import binascii
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from pydantic import ValidationError

from src.cv_schemas import SCHEMA_IDS, SECTION_KEYS, schemas_as_dicts
from src.doctor import run_doctor
from src.env import load_dotenv_if_present
from src.extension_bridge import (
    EXTENSION_STATE,
    build_job_brief_text,
    get_or_create_extension_token,
    is_allowed_extension_origin,
    is_local_host,
    is_local_web_origin,
    is_same_origin_web_request,
    sanitize_company_url,
    verify_extension_token,
)
from src.job_sources import (
    JobSearchQuery,
    curated_boards_as_dicts,
    list_job_sources,
    search_jobs,
)
from src.profile_importer import (
    ProfileImportError,
    draft_profile_from_text,
    extract_pdf_text_bytes,
)
from src.profiles import (
    ProfileStoreError,
    import_profile,
    list_profiles,
    read_profile_data,
    save_profile_data,
    validate_profile_data,
)
from src.providers import provider_catalog
from src.samples import load_sample_text, samples_as_dicts
from src.templates import template_preview_path, templates_as_dicts

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
SAMPLE_JOB = PROJECT_ROOT / "jobs" / "ejemplo.txt"
PROGRESS_PREFIX = "@@PROGRESS "

_PENDING_PDF_PATH: Path | None = None
_SAVED_PDF_PATH: Path | None = None


def resolve_output_dir(root: Path | None = None) -> Path:
    """Resuelve el directorio de salida desde CV_OUTPUT_DIR o <root>/output."""
    base = Path(root) if root is not None else PROJECT_ROOT
    load_dotenv_if_present(base / ".env")
    raw = os.environ.get("CV_OUTPUT_DIR", "").strip()
    if not raw:
        return (base / "output").resolve()
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        candidate = base / candidate
    return candidate.resolve()


def sanitize_pdf_filename(raw_name: str | None) -> str:
    """Normaliza el nombre de archivo PDF evitando rutas y caracteres inválidos."""
    name = (raw_name or "").strip()
    name = Path(name).name if name else ""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", name).strip(" .")
    if not name:
        raise ValueError("Ingresá un nombre válido para el archivo PDF.")
    if not name.lower().endswith(".pdf"):
        name = f"{name}.pdf"
    return name


def _cleanup_pending_pdf() -> None:
    global _PENDING_PDF_PATH
    if _PENDING_PDF_PATH is not None:
        try:
            _PENDING_PDF_PATH.unlink(missing_ok=True)
        except OSError:
            pass
        _PENDING_PDF_PATH = None


atexit.register(_cleanup_pending_pdf)


def _send_json(handler: BaseHTTPRequestHandler, status: int, payload: Any) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _get_header(handler: BaseHTTPRequestHandler, name: str) -> str:
    headers = getattr(handler, "headers", None)
    if headers is None:
        return ""
    value = headers.get(name)
    if value is None and isinstance(headers, dict):
        lower = name.lower()
        for key, item in headers.items():
            if str(key).lower() == lower:
                value = item
                break
    return str(value).strip() if value is not None else ""


def _send_extension_json(
    handler: BaseHTTPRequestHandler, status: int, payload: Any
) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Vary", "Origin")
    handler.send_header("Cache-Control", "no-store")
    origin = _get_header(handler, "Origin")
    if origin and is_allowed_extension_origin(origin):
        handler.send_header("Access-Control-Allow-Origin", origin)
    handler.end_headers()
    handler.wfile.write(body)


def _require_extension_auth(handler: BaseHTTPRequestHandler) -> bool:
    host = _get_header(handler, "Host")
    if not is_local_host(host):
        _send_extension_json(
            handler,
            HTTPStatus.FORBIDDEN,
            {"ok": False, "error": "Solo se permiten solicitudes locales."},
        )
        return False

    origin = _get_header(handler, "Origin")
    if origin and not is_allowed_extension_origin(origin):
        _send_extension_json(
            handler,
            HTTPStatus.FORBIDDEN,
            {"ok": False, "error": "Origen no permitido para la extensión."},
        )
        return False

    if not os.environ.get("PYTEST_CURRENT_TEST"):
        load_dotenv_if_present(PROJECT_ROOT / ".env")

    expected = get_or_create_extension_token(PROJECT_ROOT)
    candidate = _get_header(handler, "X-Buildfy-Token")
    if not verify_extension_token(candidate, expected):
        _send_extension_json(
            handler,
            HTTPStatus.UNAUTHORIZED,
            {
                "ok": False,
                "auth_required": True,
                "error": "Token de extensión inválido o faltante.",
            },
        )
        return False
    return True


def _require_same_origin_web(handler: BaseHTTPRequestHandler) -> bool:
    host = _get_header(handler, "Host")
    origin = _get_header(handler, "Origin")
    if not is_same_origin_web_request(origin or None, host or None):
        _send_extension_json(
            handler,
            HTTPStatus.FORBIDDEN,
            {
                "ok": False,
                "error": "Acceso restringido a la aplicación web local de buildfy.",
            },
        )
        return False
    return True


def _resolve_active_profile_id() -> str | None:
    active = EXTENSION_STATE.get_active_profile()
    if active:
        return active
    try:
        entries = list_profiles()
    except ProfileStoreError:
        return None
    for entry in entries:
        if entry.default:
            return entry.id
    return entries[0].id if entries else None


def _read_json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length", "0") or "0")
    raw = handler.rfile.read(length) if length > 0 else b"{}"
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("El cuerpo JSON debe ser un objeto.")
    return data


def _send_sse(handler: BaseHTTPRequestHandler, event: str, data: Any) -> None:
    payload = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    handler.wfile.write(payload.encode("utf-8"))
    handler.wfile.flush()


def _begin_sse(handler: BaseHTTPRequestHandler) -> None:
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-cache")
    handler.send_header("Connection", "close")
    handler.end_headers()


def _run_cli_with_sse(
    handler: BaseHTTPRequestHandler,
    cmd: list[str],
    result_file: Path,
) -> tuple[int, dict[str, Any] | None, str] | None:
    """Ejecuta un subproceso CLI emitiendo eventos SSE `progress`; devuelve None si se cerró el pipe."""
    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    stderr_lines: list[str] = []
    try:
        assert proc.stderr is not None
        for raw_line in proc.stderr:
            line = raw_line.rstrip("\r\n")
            if line.startswith(PROGRESS_PREFIX):
                try:
                    event = json.loads(line[len(PROGRESS_PREFIX):])
                    _send_sse(handler, "progress", event)
                except json.JSONDecodeError:
                    pass
            elif line.strip():
                stderr_lines.append(line)

        code = proc.wait()
    except BrokenPipeError:
        proc.kill()
        return None

    result_payload: dict[str, Any] | None = None
    if result_file.is_file():
        try:
            result_payload = json.loads(result_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            result_payload = None

    return code, result_payload, "\n".join(stderr_lines).strip()


def _append_schema_and_profile_flags(cmd: list[str], body: dict[str, Any]) -> None:
    if body.get("profile"):
        cmd.extend(["--profile", str(body["profile"])])
    if body.get("schema") in SCHEMA_IDS:
        cmd.extend(["--schema", str(body["schema"])])
    raw_sections = body.get("sections")
    if isinstance(raw_sections, list):
        valid_sections = [
            str(item).strip().lower()
            for item in raw_sections
            if str(item).strip().lower() in SECTION_KEYS
        ]
        if valid_sections:
            cmd.extend(["--sections", ",".join(valid_sections)])
    if isinstance(body.get("includeTechLinks"), bool):
        cmd.append(
            "--tech-links" if body["includeTechLinks"] else "--no-tech-links"
        )


class CvAgentHandler(BaseHTTPRequestHandler):
    """Manejador HTTP para la API y archivos estáticos del frontend."""

    server_version = "BuildfyHTTP/0.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Mantener la consola limpia salvo errores explícitos.
        return

    def do_OPTIONS(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/extension/"):
            host = _get_header(self, "Host")
            origin = _get_header(self, "Origin")
            if is_local_host(host) and is_allowed_extension_origin(origin):
                self.send_response(HTTPStatus.NO_CONTENT)
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header(
                    "Access-Control-Allow-Headers",
                    "Content-Type, X-Buildfy-Token",
                )
                self.send_header("Access-Control-Max-Age", "600")
                self.end_headers()
                return
            _send_json(
                self,
                HTTPStatus.FORBIDDEN,
                {"ok": False, "error": "Origen o host no permitido."},
            )
            return

        _send_json(
            self,
            HTTPStatus.FORBIDDEN,
            {"ok": False, "error": "Método OPTIONS no permitido en esta ruta."},
        )

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/extension/health":
            self._handle_extension_health()
            return

        if path == "/api/extension/profiles":
            self._handle_extension_profiles()
            return

        if path == "/api/extension/config":
            self._handle_extension_config()
            return

        if path == "/api/extension/handoff":
            self._handle_extension_handoff(parsed.query)
            return

        if path == "/api/config":
            load_dotenv_if_present(PROJECT_ROOT / ".env")
            _send_json(self, HTTPStatus.OK, {"ok": True, **provider_catalog()})
            return

        if path == "/api/doctor":
            load_dotenv_if_present(PROJECT_ROOT / ".env")
            _send_json(self, HTTPStatus.OK, run_doctor())
            return

        if path == "/api/profiles":
            try:
                profiles = [entry.to_dict() for entry in list_profiles()]
                _send_json(self, HTTPStatus.OK, {"ok": True, "profiles": profiles})
            except ProfileStoreError as exc:
                _send_json(self, HTTPStatus.OK, {"ok": False, "profiles": [], "error": str(exc)})
            return

        if path == "/api/profiles/detail":
            query = parse_qs(parsed.query)
            profile_id = (query.get("id") or [None])[0]
            try:
                entry, profile_data = read_profile_data(profile_id)
                _send_json(
                    self,
                    HTTPStatus.OK,
                    {"ok": True, "entry": entry.to_dict(), "profile": profile_data},
                )
            except ProfileStoreError as exc:
                _send_json(self, HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
            return

        if path == "/api/schemas":
            _send_json(self, HTTPStatus.OK, {"ok": True, "schemas": schemas_as_dicts()})
            return

        if path == "/api/templates":
            _send_json(self, HTTPStatus.OK, {"ok": True, "templates": templates_as_dicts()})
            return

        if path == "/api/templates/preview":
            self._handle_template_preview(parsed.query)
            return

        if path == "/api/samples":
            _send_json(self, HTTPStatus.OK, {"ok": True, "samples": samples_as_dicts()})
            return

        if path == "/api/jobs/sources":
            if not os.environ.get("PYTEST_CURRENT_TEST"):
                load_dotenv_if_present(PROJECT_ROOT / ".env")
            _send_json(
                self,
                HTTPStatus.OK,
                {
                    "ok": True,
                    "sources": [
                        source.model_dump(mode="json")
                        for source in list_job_sources()
                    ],
                    "curated_boards": curated_boards_as_dicts(),
                },
            )
            return

        if path == "/api/sample":
            query = parse_qs(parsed.query)
            sample_id = (query.get("id") or [None])[0]
            text = load_sample_text(sample_id)
            if text:
                _send_json(self, HTTPStatus.OK, {"ok": True, "text": text})
            else:
                _send_json(
                    self,
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "text": "", "error": "No se encontró el ejemplo solicitado."},
                )
            return

        if path == "/api/pdf/latest":
            pdf_path = (
                _SAVED_PDF_PATH
                if (_SAVED_PDF_PATH and _SAVED_PDF_PATH.is_file())
                else _PENDING_PDF_PATH
            )
            if not pdf_path or not pdf_path.is_file():
                _send_json(self, HTTPStatus.NOT_FOUND, {"ok": False, "error": "Todavía no hay un PDF generado."})
                return
            data = pdf_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'inline; filename="{pdf_path.name}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/profiles/import":
            self._handle_import_profile()
            return

        if path == "/api/profiles/validate":
            self._handle_validate_profile()
            return

        if path == "/api/profiles/save":
            self._handle_save_profile()
            return

        if path == "/api/profiles/import-draft":
            self._handle_import_profile_draft()
            return

        if path == "/api/analyze":
            self._handle_analyze()
            return

        if path == "/api/generate":
            self._handle_generate()
            return

        if path == "/api/rerender":
            self._handle_rerender()
            return

        if path == "/api/pdf/save":
            self._handle_save_pdf()
            return

        if path == "/api/pdf/discard":
            _cleanup_pending_pdf()
            _send_json(self, HTTPStatus.OK, {"ok": True})
            return

        if path == "/api/jobs/search":
            self._handle_jobs_search()
            return

        if path == "/api/extension/analyze":
            self._handle_extension_analyze()
            return

        if path == "/api/extension/send-to-generator":
            self._handle_extension_send_to_generator()
            return

        if path == "/api/extension/active-profile":
            self._handle_extension_active_profile()
            return

        _send_json(self, HTTPStatus.NOT_FOUND, {"ok": False, "error": "Ruta no encontrada."})

    def _handle_template_preview(self, raw_query: str) -> None:
        template_id = parse_qs(raw_query).get("id", [""])[0].strip()
        try:
            preview_path = template_preview_path(template_id)
        except ValueError:
            _send_json(
                self,
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": "Plantilla no encontrada."},
            )
            return

        if not preview_path.is_file():
            _send_json(
                self,
                HTTPStatus.NOT_FOUND,
                {"ok": False, "error": "Vista previa no disponible."},
            )
            return

        data = preview_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(data)

    def _handle_jobs_search(self) -> None:
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if not os.environ.get("PYTEST_CURRENT_TEST"):
            load_dotenv_if_present(PROJECT_ROOT / ".env")

        raw_sources = body.get("sources")
        sources: list[str] | None = None
        if isinstance(raw_sources, list):
            sources = [str(item).strip() for item in raw_sources if str(item).strip()]
        elif isinstance(raw_sources, str):
            sources = [item.strip() for item in raw_sources.split(",") if item.strip()]

        raw_boards = body.get("ats_boards")
        if raw_boards is None:
            raw_boards = body.get("atsBoards")
        ats_boards: list[str] = []
        if isinstance(raw_boards, list):
            ats_boards = [str(item).strip() for item in raw_boards if str(item).strip()]
        elif isinstance(raw_boards, str):
            ats_boards = [item.strip() for item in raw_boards.split(",") if item.strip()]

        raw_force = body.get("force_refresh")
        if raw_force is None:
            raw_force = body.get("forceRefresh", False)

        raw_keywords = body.get("keywords")
        if raw_keywords is None:
            raw_keywords = body.get("query", "")

        payload: dict[str, Any] = {
            "keywords": str(raw_keywords or ""),
            "region": body.get("region", "argentina"),
            "modality": body.get("modality", "all"),
            "sources": sources,
            "ats_boards": ats_boards,
            "limit": body.get("limit", 40),
            "force_refresh": bool(raw_force),
        }

        try:
            query = JobSearchQuery.model_validate(payload)
        except ValidationError as exc:
            _send_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": f"Parámetros de búsqueda inválidos: {exc}"},
            )
            return

        response = search_jobs(query)
        _send_json(self, HTTPStatus.OK, response.model_dump(mode="json"))

    def _handle_extension_health(self) -> None:
        if not _require_extension_auth(self):
            return
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            load_dotenv_if_present(PROJECT_ROOT / ".env")
        catalog = provider_catalog()
        _send_extension_json(
            self,
            HTTPStatus.OK,
            {
                "ok": True,
                "version": "0.1.0",
                "active_profile": _resolve_active_profile_id(),
                "provider": catalog.get("provider"),
                "model": catalog.get("model"),
                "available": catalog.get("available", []),
            },
        )

    def _handle_extension_profiles(self) -> None:
        if not _require_extension_auth(self):
            return
        try:
            profiles = [entry.to_dict() for entry in list_profiles()]
        except ProfileStoreError as exc:
            _send_extension_json(
                self,
                HTTPStatus.OK,
                {
                    "ok": False,
                    "profiles": [],
                    "active_profile": _resolve_active_profile_id(),
                    "error": str(exc),
                },
            )
            return
        _send_extension_json(
            self,
            HTTPStatus.OK,
            {
                "ok": True,
                "profiles": profiles,
                "active_profile": _resolve_active_profile_id(),
            },
        )

    def _handle_extension_analyze(self) -> None:
        if not _require_extension_auth(self):
            return
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_extension_json(
                self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)}
            )
            return

        job_text = build_job_brief_text(
            title=str(body.get("title") or ""),
            company=str(body.get("company") or ""),
            location=str(body.get("location") or ""),
            description=str(body.get("description") or ""),
            job_text=str(body.get("job_text") or body.get("jobText") or ""),
        )
        if not job_text:
            _send_extension_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "error": "Enviá la descripción del puesto antes de analizar.",
                },
            )
            return

        if not os.environ.get("PYTEST_CURRENT_TEST"):
            load_dotenv_if_present(PROJECT_ROOT / ".env")

        effective_profile = (
            str(body.get("profile") or "").strip() or _resolve_active_profile_id()
        )
        analysis_provider = body.get("analysisProvider") or body.get("analysis_provider")
        analysis_model = body.get("analysisModel") or body.get("analysis_model")

        with tempfile.TemporaryDirectory(prefix="cv-ext-analyze-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            job_file = tmp_path / "job.txt"
            result_file = tmp_path / "analyze-result.json"
            job_file.write_text(job_text, encoding="utf-8")

            cmd = [
                sys.executable,
                "-m",
                "src.main",
                "--analyze-only",
                "--job",
                str(job_file),
                "--result-json",
                str(result_file),
            ]
            if body.get("provider"):
                cmd.extend(["--provider", str(body["provider"])])
            if body.get("model"):
                cmd.extend(["--model", str(body["model"])])
            if analysis_provider:
                cmd.extend(["--analysis-provider", str(analysis_provider)])
            if analysis_model:
                cmd.extend(["--analysis-model", str(analysis_model)])
            if effective_profile:
                cmd.extend(["--profile", effective_profile])

            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(PROJECT_ROOT),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=180,
                )
            except subprocess.TimeoutExpired:
                _send_extension_json(
                    self,
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {
                        "ok": False,
                        "error": "El análisis excedió el tiempo máximo de espera (180s).",
                    },
                )
                return

            result_payload: dict[str, Any] | None = None
            if result_file.is_file():
                try:
                    loaded = json.loads(result_file.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        result_payload = loaded
                except json.JSONDecodeError:
                    result_payload = None

            if proc.returncode == 0 and result_payload is not None:
                _send_extension_json(
                    self,
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "job_text": job_text,
                        "profile": effective_profile,
                        "analysis": result_payload,
                    },
                )
                return

            error_msg = (
                (proc.stderr or "").strip()
                or (proc.stdout or "").strip()
                or f"Error al analizar la compatibilidad (código {proc.returncode})."
            )
            _send_extension_json(
                self,
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": error_msg},
            )

    def _handle_extension_send_to_generator(self) -> None:
        if not _require_extension_auth(self):
            return
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_extension_json(
                self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)}
            )
            return

        job_text = build_job_brief_text(
            title=str(body.get("title") or ""),
            company=str(body.get("company") or ""),
            location=str(body.get("location") or ""),
            description=str(body.get("description") or ""),
            job_text=str(body.get("job_text") or body.get("jobText") or ""),
        )
        if not job_text:
            _send_extension_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "error": "Enviá la descripción del puesto antes de abrir el generador.",
                },
            )
            return

        company_url = sanitize_company_url(
            body.get("company_url") if "company_url" in body else body.get("companyUrl")
        )
        effective_profile = (
            str(body.get("profile") or "").strip() or _resolve_active_profile_id()
        )
        raw_analysis = body.get("analysis")
        handoff = EXTENSION_STATE.create_handoff(
            job_text=job_text,
            title=str(body.get("title") or ""),
            company=str(body.get("company") or ""),
            company_url=company_url,
            location=str(body.get("location") or ""),
            source_url=str(body.get("source_url") or body.get("sourceUrl") or ""),
            source_portal=str(
                body.get("source_portal") or body.get("sourcePortal") or ""
            ),
            profile=effective_profile,
            analysis=raw_analysis if isinstance(raw_analysis, dict) else None,
        )

        raw_web_url = str(body.get("web_url") or body.get("webUrl") or "").strip().rstrip("/")
        if raw_web_url and is_local_web_origin(raw_web_url):
            base_url = raw_web_url
        else:
            host = _get_header(self, "Host") or "127.0.0.1:8000"
            base_url = f"http://{host}"

        app_url = f"{base_url}/?handoff={handoff['id']}"
        _send_extension_json(
            self,
            HTTPStatus.OK,
            {
                "ok": True,
                "handoff_id": handoff["id"],
                "app_url": app_url,
            },
        )

    def _handle_extension_config(self) -> None:
        if not _require_same_origin_web(self):
            return
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            load_dotenv_if_present(PROJECT_ROOT / ".env")
        token = get_or_create_extension_token(PROJECT_ROOT)
        host = _get_header(self, "Host") or "127.0.0.1:8000"
        _send_extension_json(
            self,
            HTTPStatus.OK,
            {
                "ok": True,
                "token": token,
                "server_url": f"http://{host}",
                "active_profile": _resolve_active_profile_id(),
            },
        )

    def _handle_extension_active_profile(self) -> None:
        if not _require_same_origin_web(self):
            return
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_extension_json(
                self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)}
            )
            return
        raw_profile = body.get("profile")
        updated = EXTENSION_STATE.set_active_profile(
            str(raw_profile) if raw_profile is not None else None
        )
        _send_extension_json(
            self,
            HTTPStatus.OK,
            {
                "ok": True,
                "active_profile": updated or _resolve_active_profile_id(),
            },
        )

    def _handle_extension_handoff(self, raw_query: str) -> None:
        if not _require_same_origin_web(self):
            return
        query = parse_qs(raw_query)
        handoff_id = (query.get("id") or [None])[0]
        latest_raw = (query.get("latest") or ["0"])[0].strip().lower()
        latest = latest_raw in ("1", "true", "yes")
        consume_raw = (query.get("consume") or ["1"])[0].strip().lower()
        consume = consume_raw not in ("0", "false", "no")

        handoff = EXTENSION_STATE.get_handoff(
            handoff_id=handoff_id,
            latest=latest,
            consume=consume,
        )
        _send_extension_json(
            self,
            HTTPStatus.OK,
            {"ok": True, "handoff": handoff},
        )

    def _handle_save_pdf(self) -> None:
        global _SAVED_PDF_PATH
        source = _PENDING_PDF_PATH or _SAVED_PDF_PATH
        if not source or not source.is_file():
            _send_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "Todavía no hay un PDF generado."},
            )
            return
        try:
            body = _read_json_body(self)
            safe_name = sanitize_pdf_filename(str(body.get("fileName") or ""))
        except (ValueError, json.JSONDecodeError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        overwrite = bool(body.get("overwrite", False))
        target_dir = resolve_output_dir()
        target_path = target_dir / safe_name
        if target_path.exists() and not overwrite:
            _send_json(
                self,
                HTTPStatus.OK,
                {
                    "ok": False,
                    "exists": True,
                    "fileName": safe_name,
                    "path": str(target_path),
                },
            )
            return

        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target_path)
            _SAVED_PDF_PATH = target_path
            _cleanup_pending_pdf()
        except OSError as exc:
            _send_json(
                self,
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": f"No se pudo guardar el PDF: {exc}"},
            )
            return

        _send_json(
            self,
            HTTPStatus.OK,
            {
                "ok": True,
                "fileName": safe_name,
                "path": str(target_path),
            },
        )

    def _handle_import_profile(self) -> None:
        try:
            body = _read_json_body(self)
            filename = str(body.get("filename") or "perfil.json")
            content = body.get("content")
            if not isinstance(content, str) or not content.strip():
                _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Contenido de perfil vacío."})
                return

            with tempfile.TemporaryDirectory(prefix="cv-profile-") as tmp_dir:
                tmp_file = Path(tmp_dir) / Path(filename).name
                tmp_file.write_text(content, encoding="utf-8")
                summary = import_profile(tmp_file)
            _send_json(self, HTTPStatus.OK, {"ok": True, "profile": summary.to_dict()})
        except (ValueError, json.JSONDecodeError, ProfileStoreError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_validate_profile(self) -> None:
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "errors": [{"field": "", "message": str(exc)}],
                    "profile": None,
                },
            )
            return

        profile_payload = body.get("profile")
        if not isinstance(profile_payload, dict):
            _send_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "errors": [
                        {
                            "field": "profile",
                            "message": "El campo 'profile' debe ser un objeto JSON.",
                        }
                    ],
                    "profile": None,
                },
            )
            return

        _send_json(self, HTTPStatus.OK, validate_profile_data(profile_payload))

    def _handle_save_profile(self) -> None:
        try:
            body = _read_json_body(self)
            profile_payload = body.get("profile")
            if not isinstance(profile_payload, dict):
                raise ValueError("El campo 'profile' debe ser un objeto JSON.")
            profile_id = body.get("id")
            filename = body.get("filename")
            entry, saved_profile = save_profile_data(
                profile_payload,
                identifier=str(profile_id) if profile_id is not None else None,
                filename=str(filename) if filename is not None else None,
            )
            _send_json(
                self,
                HTTPStatus.OK,
                {"ok": True, "entry": entry.to_dict(), "profile": saved_profile},
            )
        except (ValueError, ValidationError, json.JSONDecodeError, ProfileStoreError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_import_profile_draft(self) -> None:
        try:
            body = _read_json_body(self)
            load_dotenv_if_present(PROJECT_ROOT / ".env")

            raw_pdf_b64 = body.get("pdfBase64")
            raw_text = body.get("text")
            if isinstance(raw_pdf_b64, str) and raw_pdf_b64.strip():
                encoded = raw_pdf_b64.strip()
                if "," in encoded and encoded.lower().startswith("data:"):
                    encoded = encoded.split(",", 1)[1]
                try:
                    pdf_bytes = base64.b64decode(encoded, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise ValueError(f"El PDF en base64 no es válido: {exc}") from exc
                extracted_text = extract_pdf_text_bytes(pdf_bytes)
            elif isinstance(raw_text, str) and raw_text.strip():
                extracted_text = raw_text
            else:
                raise ValueError(
                    "Enviá texto o un archivo PDF en base64 para importar el perfil."
                )

            provider = body.get("provider")
            model = body.get("model")
            draft = draft_profile_from_text(
                extracted_text,
                provider=str(provider) if provider else None,
                model=str(model) if model else None,
            )
            _send_json(self, HTTPStatus.OK, draft)
        except (ValueError, json.JSONDecodeError, ProfileImportError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})

    def _handle_analyze(self) -> None:
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        job_text = str(body.get("jobText") or "").strip()
        if not job_text:
            _send_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "Pegá una descripción de puesto antes de analizar."},
            )
            return

        _begin_sse(self)
        load_dotenv_if_present(PROJECT_ROOT / ".env")

        with tempfile.TemporaryDirectory(prefix="cv-web-analyze-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            job_file = tmp_path / "job.txt"
            result_file = tmp_path / "analyze-result.json"
            job_file.write_text(job_text, encoding="utf-8")

            cmd = [
                sys.executable,
                "-m",
                "src.main",
                "--analyze-only",
                "--job",
                str(job_file),
                "--result-json",
                str(result_file),
                "--progress",
            ]
            if body.get("provider"):
                cmd.extend(["--provider", str(body["provider"])])
            if body.get("model"):
                cmd.extend(["--model", str(body["model"])])
            if body.get("analysisProvider"):
                cmd.extend(["--analysis-provider", str(body["analysisProvider"])])
            if body.get("analysisModel"):
                cmd.extend(["--analysis-model", str(body["analysisModel"])])
            if body.get("profile"):
                cmd.extend(["--profile", str(body["profile"])])

            outcome = _run_cli_with_sse(self, cmd, result_file)
            if outcome is None:
                return
            code, result_payload, stderr_text = outcome

            if code == 0 and result_payload is not None:
                _send_sse(
                    self,
                    "result",
                    {
                        "ok": True,
                        "code": code,
                        "analysis": result_payload,
                    },
                )
                return

            error_msg = stderr_text or f"Error al analizar la compatibilidad (código {code})."
            _send_sse(
                self,
                "result",
                {
                    "ok": False,
                    "code": code,
                    "analysis": result_payload,
                    "error": error_msg,
                },
            )

    def _handle_generate(self) -> None:
        global _PENDING_PDF_PATH, _SAVED_PDF_PATH
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        job_text = str(body.get("jobText") or "").strip()
        if not job_text:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Pegá una descripción de puesto antes de generar."})
            return

        _cleanup_pending_pdf()
        _SAVED_PDF_PATH = None

        _begin_sse(self)
        load_dotenv_if_present(PROJECT_ROOT / ".env")

        with tempfile.TemporaryDirectory(prefix="cv-web-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            job_file = tmp_path / "job.txt"
            result_file = tmp_path / "result.json"
            staged_fd, staged_name = tempfile.mkstemp(prefix="cv-preview-", suffix=".pdf")
            os.close(staged_fd)
            staged_pdf = Path(staged_name)
            staged_pdf.unlink(missing_ok=True)
            job_file.write_text(job_text, encoding="utf-8")

            cmd = [
                sys.executable,
                "-m",
                "src.main",
                "--job",
                str(job_file),
                "--out",
                str(staged_pdf),
                "--result-json",
                str(result_file),
                "--progress",
            ]
            if body.get("provider"):
                cmd.extend(["--provider", str(body["provider"])])
            if body.get("model"):
                cmd.extend(["--model", str(body["model"])])
            if body.get("analysisProvider"):
                cmd.extend(["--analysis-provider", str(body["analysisProvider"])])
            if body.get("analysisModel"):
                cmd.extend(["--analysis-model", str(body["analysisModel"])])
            if body.get("judgeProvider"):
                cmd.extend(["--judge-provider", str(body["judgeProvider"])])
            if body.get("judgeModel"):
                cmd.extend(["--judge-model", str(body["judgeModel"])])
            if body.get("company"):
                cmd.extend(["--company", str(body["company"])])
            if body.get("companyUrl"):
                cmd.extend(["--company-url", str(body["companyUrl"])])
            if body.get("lang") in ("es", "en"):
                cmd.extend(["--lang", str(body["lang"])])
            _append_schema_and_profile_flags(cmd, body)
            if str(body.get("template") or "").strip():
                cmd.extend(["--template", str(body["template"]).strip()])
            if isinstance(body.get("useJudge"), bool):
                cmd.append("--judge" if body["useJudge"] else "--no-judge")
            if isinstance(body.get("autoRepair"), bool):
                cmd.append(
                    "--auto-repair" if body["autoRepair"] else "--no-auto-repair"
                )

            outcome = _run_cli_with_sse(self, cmd, result_file)
            if outcome is None:
                return
            code, result_payload, stderr_text = outcome

            if code in (0, 1) and staged_pdf.is_file():
                _PENDING_PDF_PATH = staged_pdf
                pdf_b64 = base64.b64encode(staged_pdf.read_bytes()).decode("ascii")
                _send_sse(
                    self,
                    "result",
                    {
                        "ok": True,
                        "code": code,
                        "pdfBase64": pdf_b64,
                        "fileName": "cv.pdf",
                        "result": result_payload,
                    },
                )
                return

            staged_pdf.unlink(missing_ok=True)
            error_msg = stderr_text or f"Error al generar el CV (código {code})."
            _send_sse(
                self,
                "result",
                {
                    "ok": False,
                    "code": code,
                    "result": result_payload,
                    "error": error_msg,
                },
            )

    def _handle_rerender(self) -> None:
        global _PENDING_PDF_PATH, _SAVED_PDF_PATH
        try:
            body = _read_json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            _send_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        cv_payload = body.get("cv")
        job_text = str(body.get("jobText") or "").strip()
        if not isinstance(cv_payload, dict) or not job_text:
            _send_json(
                self,
                HTTPStatus.BAD_REQUEST,
                {
                    "ok": False,
                    "error": "Enviá el objeto 'cv' editado y la descripción del puesto para recompilar.",
                },
            )
            return

        _begin_sse(self)
        load_dotenv_if_present(PROJECT_ROOT / ".env")

        with tempfile.TemporaryDirectory(prefix="cv-web-rerender-") as tmp_dir:
            tmp_path = Path(tmp_dir)
            cv_file = tmp_path / "cv.json"
            job_file = tmp_path / "job.txt"
            result_file = tmp_path / "result.json"
            cv_file.write_text(
                json.dumps(cv_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            job_file.write_text(job_text, encoding="utf-8")

            company_file: Path | None = None
            if isinstance(body.get("company"), dict):
                company_file = tmp_path / "company.json"
                company_file.write_text(
                    json.dumps(body["company"], ensure_ascii=False),
                    encoding="utf-8",
                )

            base_result_file: Path | None = None
            if isinstance(body.get("baseResult"), dict):
                base_result_file = tmp_path / "base-result.json"
                base_result_file.write_text(
                    json.dumps(body["baseResult"], ensure_ascii=False),
                    encoding="utf-8",
                )

            staged_fd, staged_name = tempfile.mkstemp(prefix="cv-preview-", suffix=".pdf")
            os.close(staged_fd)
            staged_pdf = Path(staged_name)
            staged_pdf.unlink(missing_ok=True)

            cmd = [
                sys.executable,
                "-m",
                "src.main",
                "rerender",
                "--cv",
                str(cv_file),
                "--job",
                str(job_file),
                "--out",
                str(staged_pdf),
                "--result-json",
                str(result_file),
                "--progress",
            ]
            _append_schema_and_profile_flags(cmd, body)
            if str(body.get("template") or "").strip():
                cmd.extend(["--template", str(body["template"]).strip()])
            if company_file is not None:
                cmd.extend(["--company-json", str(company_file)])
            if base_result_file is not None:
                cmd.extend(["--base-result", str(base_result_file)])

            outcome = _run_cli_with_sse(self, cmd, result_file)
            if outcome is None:
                staged_pdf.unlink(missing_ok=True)
                return
            code, result_payload, stderr_text = outcome

            if code in (0, 1) and staged_pdf.is_file():
                _cleanup_pending_pdf()
                _SAVED_PDF_PATH = None
                _PENDING_PDF_PATH = staged_pdf
                pdf_b64 = base64.b64encode(staged_pdf.read_bytes()).decode("ascii")
                _send_sse(
                    self,
                    "result",
                    {
                        "ok": True,
                        "code": code,
                        "pdfBase64": pdf_b64,
                        "fileName": "cv.pdf",
                        "result": result_payload,
                    },
                )
                return

            staged_pdf.unlink(missing_ok=True)
            error_msg = stderr_text or f"Error al recompilar el CV editado (código {code})."
            _send_sse(
                self,
                "result",
                {
                    "ok": False,
                    "code": code,
                    "result": result_payload,
                    "error": error_msg,
                },
            )

    def _serve_static(self, req_path: str) -> None:
        if not FRONTEND_DIST.is_dir():
            _send_json(
                self,
                HTTPStatus.NOT_FOUND,
                {
                    "ok": False,
                    "error": "No se encontró frontend/dist. Ejecutá `cd frontend; npm run build` o usá `npm run dev`.",
                },
            )
            return

        rel = unquote(req_path.lstrip("/")) or "index.html"
        target = (FRONTEND_DIST / rel).resolve()
        if not str(target).startswith(str(FRONTEND_DIST.resolve())) or not target.is_file():
            target = FRONTEND_DIST / "index.html"

        content_type, _ = mimetypes.guess_type(str(target))
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor web local para cv-agent.")
    parser.add_argument("--host", default="127.0.0.1", help="Host de escucha (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Puerto HTTP (default: 8000)")
    args = parser.parse_args()

    load_dotenv_if_present(PROJECT_ROOT / ".env")
    server = ThreadingHTTPServer((args.host, args.port), CvAgentHandler)
    print(f"cv-agent web disponible en http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _cleanup_pending_pdf()
        server.server_close()


if __name__ == "__main__":
    main()
