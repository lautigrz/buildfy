"""Clase base extensible para adaptadores de ofertas y utilidades de normalización."""

from __future__ import annotations

import html
import os
import re
import unicodedata
from abc import ABC, abstractmethod
from html.parser import HTMLParser
from typing import Any, Literal
from urllib.parse import urlparse

from src.job_sources.http import HttpClient, PRIVATE_HOSTS
from src.job_sources.models import (
    ExternalJobListing,
    JobModality,
    JobSearchQuery,
    JobSourceAuthType,
    JobSourceDescriptor,
)

_SKIP_TAGS = {
    "script",
    "style",
    "noscript",
    "template",
    "svg",
    "iframe",
    "canvas",
}
_BLOCK_TAGS = {
    "address",
    "article",
    "aside",
    "blockquote",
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
    "main",
    "nav",
    "ol",
    "p",
    "pre",
    "section",
    "table",
    "tr",
    "ul",
}


class _RichTextExtractor(HTMLParser):
    """Extrae texto limpio preservando saltos de párrafo y viñetas de listas."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _SKIP_TAGS:
            self._skip_depth += 1
        elif self._skip_depth:
            return
        elif lower == "li":
            self._parts.append("\n- ")
        elif lower == "br":
            self._parts.append("\n")
        elif lower in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skip_depth:
            return
        lower = tag.lower()
        if lower in {"br", "hr"} or lower in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in _SKIP_TAGS:
            if self._skip_depth:
                self._skip_depth -= 1
        elif self._skip_depth:
            return
        elif lower in _BLOCK_TAGS or lower == "li":
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    def text(self) -> str:
        raw = "".join(self._parts)
        raw = raw.replace("\r\n", "\n").replace("\r", "\n")
        raw = raw.replace("\xa0", " ")
        lines = []
        for line in raw.split("\n"):
            cleaned = re.sub(r"[ \t]+", " ", line).strip()
            if cleaned == "-":
                continue
            lines.append(cleaned)
        joined = "\n".join(lines)
        joined = re.sub(r"\n{3,}", "\n\n", joined)
        return joined.strip()


def html_to_clean_text(raw: str | None) -> str:
    """Convierte HTML (incluso doblemente escapado) en texto plano legible."""
    if not raw:
        return ""
    text = str(raw)
    if "&lt;" in text and ("&gt;" in text or "&amp;" in text):
        text = html.unescape(text)
    parser = _RichTextExtractor()
    parser.feed(text)
    parser.close()
    return html.unescape(parser.text()).strip()


def sanitize_public_url(url: str | None) -> str | None:
    """Devuelve una URL http(s) pública limpia o None si es inválida."""
    if not url:
        return None
    text = str(url).strip()
    if not text:
        return None
    if text.startswith("//"):
        text = f"https:{text}"
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"}:
        return None
    host = (parsed.hostname or "").strip().casefold()
    if not host or "." not in host:
        return None
    if host in PRIVATE_HOSTS or host.endswith(".localhost"):
        return None
    return text


def _fold_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    without_accents = "".join(
        ch for ch in normalized if not unicodedata.combining(ch)
    )
    return without_accents.casefold()


_ARGENTINA_PATTERNS = (
    r"\bargentina\b",
    r"\bbuenos aires\b",
    r"\bcaba\b",
    r"\bcordoba\b",
    r"\brosario\b",
    r"\bmendoza\b",
    r"\bla plata\b",
    r"\btucuman\b",
    r"\bmar del plata\b",
    r"\barg\b",
    r"(?:,\s*|-\s*|\(\s*)ar(?:\s*\)|\b)",
)

_LATAM_PATTERNS = (
    r"\blatam\b",
    r"\blatin america\b",
    r"\blatinoamerica\b",
    r"\bsouth america\b",
    r"\bsudamerica\b",
    r"\bamerica latina\b",
    r"\bamericas\b",
    r"\butc-?3\b",
    r"\bgmt-?3\b",
    r"\buruguay\b",
    r"\bmontevideo\b",
    r"\bchile\b",
    r"\bsantiago\b",
    r"\bcolombia\b",
    r"\bbogota\b",
    r"\bmedellin\b",
    r"\bmexico\b",
    r"\bcdmx\b",
    r"\bperu\b",
    r"\blima\b",
    r"\bbrasil\b",
    r"\bbrazil\b",
    r"\bsao paulo\b",
    r"\becuador\b",
    r"\bparaguay\b",
    r"\bbolivia\b",
    r"\bvenezuela\b",
    r"\bcosta rica\b",
    r"\bpanama\b",
)

_REMOTE_GLOBAL_PATTERNS = (
    r"\bworldwide\b",
    r"\banywhere\b",
    r"\bglobal\b",
    r"\beverywhere\b",
    r"\binternational\b",
    r"\bwork from anywhere\b",
    r"\bwfa\b",
    r"\ball regions\b",
    r"\bany location\b",
    r"\bremote\b",
    r"\bremoto\b",
)

_ARGENTINA_RE = re.compile("|".join(_ARGENTINA_PATTERNS))
_LATAM_RE = re.compile("|".join(_LATAM_PATTERNS))
_REMOTE_GLOBAL_RE = re.compile("|".join(_REMOTE_GLOBAL_PATTERNS))


def infer_regions(location: str, extra: str = "") -> list[str]:
    """Detecta etiquetas regionales (`argentina`, `latam`, `remote_global`)."""
    haystack = _fold_text(f"{location or ''} {extra or ''}")
    regions: list[str] = []
    if _ARGENTINA_RE.search(haystack):
        regions.append("argentina")
    if "argentina" in regions or _LATAM_RE.search(haystack):
        if "latam" not in regions:
            regions.append("latam")
    if _REMOTE_GLOBAL_RE.search(haystack):
        regions.append("remote_global")
    return regions


def infer_modality(
    location: str,
    title: str = "",
    *,
    remote_flag: bool | None = None,
) -> JobModality:
    """Infiere la modalidad de trabajo a partir de ubicación, título y flag remoto."""
    haystack = _fold_text(f"{location or ''} {title or ''}")
    if re.search(r"\b(hybrid|hibrido|hibrida|semi[- ]?presencial)\b", haystack):
        return "hybrid"
    if re.search(
        r"\b(on[- ]?site|onsite|presencial|in[- ]?office|in person)\b", haystack
    ):
        return "onsite"
    if remote_flag is True or re.search(
        r"\b(remote|remoto|remota|teletrabajo|work from home|wfh|anywhere|worldwide)\b",
        haystack,
    ):
        return "remote"
    if remote_flag is False:
        return "onsite" if (location or "").strip() else "unknown"
    return "unknown"


def matches_query(listing: ExternalJobListing, query: JobSearchQuery) -> bool:
    """Evalúa si una oferta normalizada cumple región, modalidad y keywords."""
    regions = set(listing.regions)

    if query.region == "argentina":
        is_ar = "argentina" in regions
        is_remote_eligible = listing.modality == "remote" and (
            "latam" in regions or "remote_global" in regions
        )
        if not (is_ar or is_remote_eligible):
            return False
    elif query.region == "latam":
        is_latam = "argentina" in regions or "latam" in regions
        is_remote_global = (
            listing.modality == "remote" and "remote_global" in regions
        )
        if not (is_latam or is_remote_global):
            return False
    elif query.region == "remote_global":
        if not (listing.modality == "remote" or "remote_global" in regions):
            return False

    if query.modality != "all" and listing.modality != query.modality:
        return False

    raw_keywords = (query.keywords or "").strip()
    if raw_keywords:
        tokens = [
            token
            for token in re.split(r"[\s,;]+", _fold_text(raw_keywords))
            if token
        ]
        if tokens:
            searchable = _fold_text(
                " ".join(
                    [
                        listing.title,
                        listing.company,
                        listing.location,
                        " ".join(listing.tags),
                        listing.description_text,
                    ]
                )
            )
            if not all(token in searchable for token in tokens):
                return False

    return True


class JobSourceAdapter(ABC):
    """Contrato base para cualquier fuente de ofertas (pública o con API key)."""

    source_id: str
    name: str
    description: str
    auth_type: JobSourceAuthType = "public"
    required_env_vars: tuple[str, ...] = ()
    optional_env_vars: tuple[str, ...] = ()
    supports_company_boards: bool = False
    default_enabled: bool = True
    description_quality: Literal["full", "snippet"] = "full"
    rate_limit_note: str = ""
    default_ttl_seconds: int = 1800
    min_interval_seconds: int = 0
    attribution_label: str = ""
    attribution_url: str = ""

    def missing_env_vars(self) -> list[str]:
        """Devuelve las variables de entorno requeridas que no están definidas."""
        return [
            var
            for var in self.required_env_vars
            if not os.environ.get(var, "").strip()
        ]

    def is_configured(self) -> bool:
        """Indica si la fuente tiene las credenciales requeridas disponibles."""
        return len(self.missing_env_vars()) == 0

    def descriptor(self) -> JobSourceDescriptor:
        """Devuelve la representación pública de la fuente para CLI y API."""
        return JobSourceDescriptor(
            id=self.source_id,
            name=self.name,
            description=self.description,
            auth_type=self.auth_type,
            configured=self.is_configured(),
            required_env_vars=list(self.required_env_vars),
            optional_env_vars=list(self.optional_env_vars),
            supports_company_boards=self.supports_company_boards,
            default_enabled=self.default_enabled,
            description_quality=self.description_quality,
            rate_limit_note=self.rate_limit_note,
            default_ttl_seconds=self.default_ttl_seconds,
            attribution_label=self.attribution_label or self.name,
            attribution_url=self.attribution_url,
        )

    def cache_key_payload(self, query: JobSearchQuery) -> dict[str, Any]:
        """Payload canónico usado para calcular la clave de caché de esta fuente."""
        return {"source": self.source_id}

    @abstractmethod
    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        """Consulta la API externa y devuelve ofertas normalizadas."""
