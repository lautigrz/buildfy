"""Cliente HTTP seguro basado en stdlib para consultar APIs públicas de empleo."""

from __future__ import annotations

import ipaddress
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.request import Request, urlopen

USER_AGENT = "buildfy/0.1 (local desktop)"
MAX_DOWNLOAD_BYTES = 4 * 1024 * 1024  # 4 MB
DEFAULT_TIMEOUT = 12.0
PRIVATE_HOSTS = {"localhost", "0.0.0.0", "::1", "::"}


class SourceHttpError(RuntimeError):
    """Error al consultar o decodificar la respuesta de una fuente externa."""


class SourceRateLimitError(SourceHttpError):
    """La fuente externa devolvió HTTP 429 (límite de frecuencia)."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def validate_public_url(url: str) -> str:
    """Valida que la URL use http/https y no apunte a direcciones locales o privadas."""
    text = (url or "").strip()
    if not text:
        raise SourceHttpError("La URL de la fuente está vacía.")
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"}:
        raise SourceHttpError("La URL debe empezar con http:// o https://.")
    host = (parsed.hostname or "").strip().casefold()
    if not host:
        raise SourceHttpError("La URL no tiene un host válido.")
    if host in PRIVATE_HOSTS or host.endswith(".localhost"):
        raise SourceHttpError("No se permiten direcciones locales o privadas.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return text
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    ):
        raise SourceHttpError("No se permiten direcciones locales o privadas.")
    return text


def _append_query_params(url: str, params: dict[str, Any] | None) -> str:
    if not params:
        return url
    parsed = urlparse(url)
    existing = parse_qsl(parsed.query, keep_blank_values=True)
    extra = [(str(k), str(v)) for k, v in params.items() if v is not None]
    merged_query = urlencode(existing + extra)
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            parsed.params,
            merged_query,
            parsed.fragment,
        )
    )


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        parsed = float(value.strip())
        return parsed if parsed >= 0 else None
    except ValueError:
        return None


class HttpClient:
    """Cliente HTTP minimalista con validación de host, límite de tamaño y JSON."""

    def __init__(
        self,
        *,
        user_agent: str = USER_AGENT,
        max_bytes: int = MAX_DOWNLOAD_BYTES,
        default_timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.user_agent = user_agent
        self.max_bytes = max_bytes
        self.default_timeout = default_timeout

    def get_json(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        target = validate_public_url(_append_query_params(url, params))
        req_headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, text/plain;q=0.8",
        }
        if headers:
            req_headers.update(headers)
        request = Request(target, headers=req_headers, method="GET")
        return self._execute_json(request, timeout=timeout or self.default_timeout)

    def post_json(
        self,
        url: str,
        payload: Any,
        *,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> Any:
        target = validate_public_url(url)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json, text/plain;q=0.8",
            "Content-Type": "application/json; charset=utf-8",
        }
        if headers:
            req_headers.update(headers)
        request = Request(target, data=body, headers=req_headers, method="POST")
        return self._execute_json(request, timeout=timeout or self.default_timeout)

    def _execute_json(self, request: Request, *, timeout: float) -> Any:
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(self.max_bytes + 1)
                resp_headers = getattr(response, "headers", None)
                charset = (
                    resp_headers.get_content_charset()
                    if resp_headers is not None
                    else None
                )
        except HTTPError as exc:
            if exc.code == 429:
                retry_after = _parse_retry_after(
                    exc.headers.get("Retry-After") if exc.headers else None
                )
                raise SourceRateLimitError(
                    "La fuente alcanzó el límite de consultas (HTTP 429).",
                    retry_after=retry_after,
                ) from exc
            raise SourceHttpError(
                f"La fuente respondió con error HTTP {exc.code}."
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise SourceHttpError(
                f"No se pudo conectar con la fuente externa: {exc}"
            ) from exc

        if len(raw) > self.max_bytes:
            raise SourceHttpError(
                f"La respuesta superó el límite permitido de {self.max_bytes} bytes."
            )

        try:
            text = raw.decode(charset or "utf-8", errors="replace")
        except LookupError:
            text = raw.decode("utf-8", errors="replace")

        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise SourceHttpError(
                f"La fuente devolvió JSON inválido: {exc.msg}"
            ) from exc
