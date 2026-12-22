"""Puente local seguro entre la extensión de navegador y el servidor web de buildfy."""

from __future__ import annotations

import hmac
import os
import re
import secrets
import threading
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TOKEN_ENV_VAR = "BUILDFY_EXTENSION_TOKEN"
TOKEN_RELATIVE_PATH = Path(".cache") / "extension_token"

DEFAULT_HANDOFF_TTL_SECONDS = 1800.0
DEFAULT_HANDOFF_MAX_ITEMS = 20

_LOCAL_HOST_RE = re.compile(
    r"^(?:127\.0\.0\.1|localhost|\[::1\])(?::(\d{1,5}))?$",
    re.IGNORECASE,
)
_EXTENSION_SCHEMES = frozenset({"chrome-extension", "edge-extension", "moz-extension"})
_EXTENSION_HOST_RE = re.compile(r"^[a-z0-9._-]+$", re.IGNORECASE)

_EXACT_JOB_BOARD_DOMAINS = frozenset(
    {
        "linkedin.com",
        "getonbrd.com",
        "remotive.com",
        "himalayas.app",
        "remoteok.com",
        "boards.greenhouse.io",
        "jobs.lever.co",
    }
)
_PATTERN_JOB_BOARD_RES = (
    re.compile(r"(^|\.)computrabajo\.com(\.[a-z]{2,3})?$", re.IGNORECASE),
    re.compile(r"(^|\.)bumeran\.com(\.[a-z]{2,3})?$", re.IGNORECASE),
    re.compile(r"(^|\.)zonajobs\.com(\.[a-z]{2,3})?$", re.IGNORECASE),
    re.compile(r"(^|\.)indeed\.com(\.[a-z]{2,3})?$", re.IGNORECASE),
    re.compile(r"(^|\.)glassdoor\.[a-z]{2,}(\.[a-z]{2,3})?$", re.IGNORECASE),
)


def get_or_create_extension_token(root: Path | None = None) -> str:
    """Obtiene el token local de la extensión desde env, .cache/extension_token o genera uno nuevo."""
    env_token = os.environ.get(TOKEN_ENV_VAR, "").strip()
    if env_token:
        return env_token

    base = Path(root) if root is not None else PROJECT_ROOT
    token_path = base / TOKEN_RELATIVE_PATH
    if token_path.is_file():
        try:
            existing = token_path.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        except OSError:
            pass

    token = secrets.token_urlsafe(32)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(token, encoding="utf-8")
    return token


def verify_extension_token(candidate: str | None, expected: str) -> bool:
    """Verifica el token de extensión usando comparación en tiempo constante."""
    if not isinstance(candidate, str) or not isinstance(expected, str):
        return False
    cand = candidate.strip()
    exp = expected.strip()
    if not cand or not exp:
        return False
    return hmac.compare_digest(cand, exp)


def is_local_host(host_header: str | None) -> bool:
    """Devuelve True solo si el header Host corresponde a localhost, 127.0.0.1 o [::1]."""
    if not isinstance(host_header, str):
        return False
    raw = host_header.strip()
    if not raw:
        return False
    match = _LOCAL_HOST_RE.match(raw)
    if not match:
        return False
    port_str = match.group(1)
    if port_str is not None:
        port = int(port_str)
        if port < 1 or port > 65535:
            return False
    return True


def is_local_web_origin(origin: str | None) -> bool:
    """Devuelve True solo para orígenes HTTP locales (127.0.0.1, localhost o [::1])."""
    if not isinstance(origin, str):
        return False
    raw = origin.strip()
    if not raw or any(ch.isspace() for ch in raw):
        return False
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "http":
        return False
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        return False
    if parsed.path not in ("", "/"):
        return False
    return is_local_host(parsed.netloc)


def is_allowed_extension_origin(origin: str | None) -> bool:
    """Permite únicamente orígenes de extensión del navegador o del servidor local."""
    if not isinstance(origin, str):
        return False
    raw = origin.strip()
    if not raw or raw == "*" or any(ch.isspace() for ch in raw):
        return False
    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme in _EXTENSION_SCHEMES:
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            return False
        if parsed.path not in ("", "/"):
            return False
        return bool(parsed.netloc and _EXTENSION_HOST_RE.match(parsed.netloc))
    return is_local_web_origin(raw)


def is_same_origin_web_request(origin: str | None, host_header: str | None) -> bool:
    """Valida que una solicitud provenga de la app web local y no de orígenes externos."""
    if not is_local_host(host_header):
        return False
    if origin is None or not str(origin).strip():
        return True
    return is_local_web_origin(origin)


def _is_job_board_host(hostname: str) -> bool:
    host = hostname.lower().rstrip(".")
    for domain in _EXACT_JOB_BOARD_DOMAINS:
        if host == domain or host.endswith(f".{domain}"):
            return True
    for pattern in _PATTERN_JOB_BOARD_RES:
        if pattern.search(host):
            return True
    return False


def sanitize_company_url(url: str | None) -> str | None:
    """Acepta solo URLs http/https oficiales de empresa, descartando portales de empleo."""
    if not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https"):
        return None
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname or "." not in hostname:
        return None
    if _is_job_board_host(hostname):
        return None
    return cleaned


def build_job_brief_text(
    title: str = "",
    company: str = "",
    location: str = "",
    description: str = "",
    job_text: str = "",
) -> str:
    """Normaliza el texto de oferta priorizando job_text o combinando encabezado y descripción."""
    direct = (job_text or "").strip()
    if direct:
        return direct

    title_clean = (title or "").strip()
    company_clean = (company or "").strip()
    location_clean = (location or "").strip()
    desc_clean = (description or "").strip()

    header = ""
    if title_clean and company_clean:
        header = f"{title_clean} - {company_clean}"
    elif title_clean or company_clean:
        header = title_clean or company_clean

    if location_clean:
        header = f"{header} ({location_clean})" if header else location_clean

    parts = [part for part in (header, desc_clean) if part]
    return "\n\n".join(parts).strip()


class ExtensionBridgeState:
    """Estado en memoria (thread-safe) para perfil activo y handoffs de la extensión."""

    def __init__(
        self,
        *,
        ttl_seconds: float = DEFAULT_HANDOFF_TTL_SECONDS,
        max_items: int = DEFAULT_HANDOFF_MAX_ITEMS,
    ) -> None:
        self._lock = threading.Lock()
        self._ttl_seconds = float(ttl_seconds)
        self._max_items = int(max_items)
        self._active_profile_id: str | None = None
        self._handoffs: list[tuple[float, dict[str, Any]]] = []

    def _prune_locked(self, now: float) -> None:
        cutoff = now - self._ttl_seconds
        self._handoffs = [
            (ts, item) for ts, item in self._handoffs if ts >= cutoff
        ]
        if len(self._handoffs) > self._max_items:
            self._handoffs = self._handoffs[-self._max_items :]

    def get_active_profile(self) -> str | None:
        with self._lock:
            return self._active_profile_id

    def set_active_profile(self, profile_id: str | None) -> str | None:
        cleaned = (profile_id or "").strip() or None
        with self._lock:
            self._active_profile_id = cleaned
            return self._active_profile_id

    def create_handoff(
        self,
        *,
        job_text: str,
        title: str = "",
        company: str = "",
        company_url: str | None = None,
        location: str = "",
        source_url: str = "",
        source_portal: str = "",
        profile: str | None = None,
        analysis: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = time.monotonic()
        handoff_id = secrets.token_urlsafe(12)
        created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        entry: dict[str, Any] = {
            "id": handoff_id,
            "created_at": created_at,
            "job_text": job_text,
            "title": (title or "").strip(),
            "company": (company or "").strip(),
            "company_url": sanitize_company_url(company_url),
            "location": (location or "").strip(),
            "source_url": (source_url or "").strip(),
            "source_portal": (source_portal or "").strip(),
            "profile": (profile or "").strip() or None,
            "analysis": deepcopy(analysis) if isinstance(analysis, dict) else None,
        }
        with self._lock:
            self._prune_locked(now)
            self._handoffs.append((now, entry))
            if len(self._handoffs) > self._max_items:
                self._handoffs = self._handoffs[-self._max_items :]
            return deepcopy(entry)

    def get_handoff(
        self,
        handoff_id: str | None = None,
        *,
        latest: bool = False,
        consume: bool = True,
    ) -> dict[str, Any] | None:
        now = time.monotonic()
        target_id = (handoff_id or "").strip() or None
        with self._lock:
            self._prune_locked(now)
            match_index: int | None = None
            if target_id is not None:
                for idx, (_, item) in enumerate(self._handoffs):
                    if item["id"] == target_id:
                        match_index = idx
                        break
            elif latest and self._handoffs:
                match_index = len(self._handoffs) - 1

            if match_index is None:
                return None

            _, found = self._handoffs[match_index]
            if consume:
                self._handoffs.pop(match_index)
            return deepcopy(found)

    def reset(self) -> None:
        with self._lock:
            self._active_profile_id = None
            self._handoffs.clear()


EXTENSION_STATE = ExtensionBridgeState()


def reset_extension_state() -> None:
    """Reinicia el estado global del puente de extensión (útil para tests)."""
    EXTENSION_STATE.reset()
