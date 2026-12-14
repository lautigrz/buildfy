"""Investigación opcional de la empresa para orientar el resumen del CV."""

from __future__ import annotations

import ipaddress
import re
from html.parser import HTMLParser
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field

from src.providers import (
    DEFAULT_MODELS,
    LLMProvider,
    ProviderError,
    create_provider,
    resolve_provider,
)
from src.schema import CompanyBrief

MAX_DOWNLOAD_BYTES = 600_000
MAX_CONTENT_CHARS = 15_000
MIN_CONTENT_CHARS = 200
FETCH_TIMEOUT = 10
MAX_FACTS = 8
MAX_FACT_CHARS = 240
MAX_ANGLE_CHARS = 400
USER_AGENT = "cv-agent/0.1 (local desktop)"

SKIP_TAGS = {
    "script",
    "style",
    "noscript",
    "template",
    "svg",
    "iframe",
    "canvas",
}
BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
    "br",
    "dd",
    "div",
    "dl",
    "dt",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hr",
    "li",
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "td",
    "th",
    "tr",
    "ul",
}
PRIVATE_HOSTS = {"localhost", "0.0.0.0", "::1", "::"}

RESEARCH_SYSTEM_PROMPT = """Sos un analista que investiga empresas para adaptar un CV.

Regla absoluta: usá únicamente el texto del sitio oficial incluido en el prompt.
No completes datos con conocimiento previo ni inventes información.

Extraé solo lo que ayude a orientar un resumen profesional:
- sector o industria,
- producto o servicio principal,
- clientes o mercado,
- cultura, valores o prioridades,
- desafíos o temas que la empresa comunique.

Cada hecho debe estar respaldado por el texto. Si un dato no aparece, omitilo.
No incluyas datos personales, precios, métricas financieras ni afirmaciones
dudosas. Evitá adjetivos de marketing como "innovador", "líder", "apasionado"
o "experto": describí qué hace la empresa con hechos concretos. Devolvé
exclusivamente el objeto JSON pedido."""


class CompanyResearchError(RuntimeError):
    """No se pudo descargar o interpretar el sitio de la empresa."""


class _CompanyResearchOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facts: list[str] = Field(default_factory=list)
    summary_angle: str | None = None


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_TAGS:
            self._skip_depth += 1
        elif tag in BLOCK_TAGS:
            self._parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in BLOCK_TAGS:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
        elif tag in BLOCK_TAGS:
            self._parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    def text(self) -> str:
        joined = " ".join(self._parts)
        return re.sub(r"\s+", " ", joined).strip()


def _validate_url(url: str) -> str:
    text = url.strip()
    if not text:
        raise CompanyResearchError("La URL de la empresa está vacía.")
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"}:
        raise CompanyResearchError(
            "La URL de la empresa debe empezar con http:// o https://."
        )
    host = (parsed.hostname or "").strip().casefold()
    if not host:
        raise CompanyResearchError("La URL de la empresa no tiene un host válido.")
    if host in PRIVATE_HOSTS or host.endswith(".localhost"):
        raise CompanyResearchError("No se permiten direcciones locales o privadas.")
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
        raise CompanyResearchError("No se permiten direcciones locales o privadas.")
    return text


def fetch_company_page(url: str) -> tuple[str, str]:
    """Descarga el sitio y devuelve (texto visible, URL final)."""
    target = _validate_url(url)
    request = Request(
        target,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8",
        },
    )
    try:
        with urlopen(request, timeout=FETCH_TIMEOUT) as response:
            raw = response.read(MAX_DOWNLOAD_BYTES + 1)
            headers = getattr(response, "headers", None)
            charset = (
                headers.get_content_charset() if headers is not None else None
            )
            final_url = response.geturl()
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise CompanyResearchError(
            f"No se pudo descargar el sitio de la empresa: {exc}"
        ) from exc

    if len(raw) > MAX_DOWNLOAD_BYTES:
        raw = raw[:MAX_DOWNLOAD_BYTES]

    try:
        html = raw.decode(charset or "utf-8", errors="replace")
    except LookupError:
        html = raw.decode("utf-8", errors="replace")

    parser = _TextExtractor()
    parser.feed(html)
    text = parser.text()[:MAX_CONTENT_CHARS]
    if len(text) < MIN_CONTENT_CHARS:
        raise CompanyResearchError(
            "El sitio de la empresa no devolvió texto suficiente para investigar."
        )
    return text, final_url


def build_research_prompt(name: str, url: str, text: str) -> str:
    return f"""Investigá la empresa para orientar el resumen de un CV.

<empresa>
Nombre: {name.strip()}
Sitio oficial: {url}
</empresa>

<contenido_sitio>
{text}
</contenido_sitio>

Devolvé hasta {MAX_FACTS} hechos verificables del sitio y un ángulo breve
para el resumen. No uses información que no esté en el contenido. Respondé
únicamente el objeto JSON."""


def _fallback_brief(name: str, url: str | None, error: str) -> CompanyBrief:
    return CompanyBrief(name=name, url=url, researched=False, error=error)


def _clean_facts(facts: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for fact in facts:
        text = fact.strip()[:MAX_FACT_CHARS]
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned[:MAX_FACTS]


def research_company(
    name: str,
    url: str | None = None,
    *,
    provider: str | None = None,
    model: str | None = None,
    client: LLMProvider | None = None,
) -> CompanyBrief:
    """Investiga la empresa; nunca lanza errores de red o del proveedor."""
    company_name = name.strip()
    if not company_name and url:
        company_name = (urlparse(url).hostname or "").strip()
    if not company_name:
        return _fallback_brief("", url, "Falta el nombre de la empresa.")
    if not url or not url.strip():
        return _fallback_brief(
            company_name,
            None,
            "Agregá la URL del sitio para investigar la empresa.",
        )

    try:
        text, source = fetch_company_page(url)
    except Exception as exc:
        return _fallback_brief(company_name, url, str(exc))

    try:
        if client is None:
            provider_name, model_name = resolve_provider(provider, model)
            active_client = create_provider(provider_name)
        else:
            active_client = client
            provider_name = provider or getattr(client, "name", "custom")
            model_name = model or DEFAULT_MODELS.get(provider_name, "test-model")
    except ProviderError as exc:
        return _fallback_brief(company_name, url, str(exc))

    try:
        raw: dict[str, Any] = active_client.generate(
            system_prompt=RESEARCH_SYSTEM_PROMPT,
            user_prompt=build_research_prompt(company_name, source, text),
            model=model_name,
            schema=_CompanyResearchOutput,
        )
        parsed = _CompanyResearchOutput.model_validate(raw)
    except Exception as exc:
        return _fallback_brief(company_name, url, str(exc))

    angle = (parsed.summary_angle or "").strip()[:MAX_ANGLE_CHARS] or None
    return CompanyBrief(
        name=company_name,
        url=url,
        researched=True,
        facts=_clean_facts(parsed.facts),
        summary_angle=angle,
        source=source,
    )
