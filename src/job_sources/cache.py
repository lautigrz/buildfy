"""Caché local en disco con TTL y enfriamiento mínimo por fuente de empleos."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.job_sources.models import ExternalJobListing

DEFAULT_JOB_CACHE_ROOT = (
    Path(__file__).resolve().parent.parent.parent / ".cache" / "job_sources"
)


def _validate_segment(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned or cleaned in {".", ".."} or "/" in cleaned or "\\" in cleaned:
        raise ValueError(f"{label} inválido: {value!r}")
    return cleaned


def _write_json_atomic(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.stem}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"{serialized}\n")
            handle.flush()
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


def _epoch_to_iso(epoch: float) -> str:
    return (
        datetime.fromtimestamp(epoch, tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


@dataclass(frozen=True)
class CachedListings:
    """Entrada recuperada del caché de una fuente."""

    listings: list[ExternalJobListing]
    fetched_at: str
    fetched_epoch: float
    ttl_seconds: int
    expired: bool


class JobSourceCache:
    """Persiste resultados por fuente bajo `.cache/job_sources/<source>/<sha256>.json`."""

    def __init__(
        self,
        root: Path | str | None = None,
        *,
        now_fn: Callable[[], float] | None = None,
    ) -> None:
        self.root = Path(root) if root is not None else DEFAULT_JOB_CACHE_ROOT
        self._now = now_fn or time.time

    @staticmethod
    def make_key(payload: Any) -> str:
        """Genera una clave SHA-256 determinística a partir del payload de consulta."""
        canonical = json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _source_dir(self, source: str) -> Path:
        return self.root / _validate_segment(source, "source")

    def _entry_path(self, source: str, key: str) -> Path:
        return self._source_dir(source) / f"{_validate_segment(key, 'key')}.json"

    def _meta_path(self, source: str) -> Path:
        return self._source_dir(source) / "_meta.json"

    def get(
        self,
        source: str,
        key: str,
        *,
        allow_expired: bool = False,
    ) -> CachedListings | None:
        """Recupera ofertas cacheadas; devuelve None si no existen, son inválidas o expiraron."""
        path = self._entry_path(source, key)
        if not path.is_file():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return None
            fetched_epoch = float(raw["fetched_epoch"])
            fetched_at = str(raw.get("fetched_at") or _epoch_to_iso(fetched_epoch))
            ttl_seconds = max(0, int(raw.get("ttl_seconds", 0)))
            raw_listings = raw.get("listings")
            if not isinstance(raw_listings, list):
                return None
            listings = [
                ExternalJobListing.model_validate(item) for item in raw_listings
            ]
        except (
            OSError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            KeyError,
            TypeError,
            ValueError,
            ValidationError,
        ):
            return None

        expired = (self._now() - fetched_epoch) > ttl_seconds
        if expired and not allow_expired:
            return None
        return CachedListings(
            listings=listings,
            fetched_at=fetched_at,
            fetched_epoch=fetched_epoch,
            ttl_seconds=ttl_seconds,
            expired=expired,
        )

    def set(
        self,
        source: str,
        key: str,
        listings: list[ExternalJobListing],
        ttl_seconds: int,
    ) -> str:
        """Guarda atómicamente las ofertas y registra el último fetch real de la fuente."""
        now_epoch = self._now()
        fetched_at = _epoch_to_iso(now_epoch)
        payload = {
            "fetched_at": fetched_at,
            "fetched_epoch": now_epoch,
            "ttl_seconds": max(0, int(ttl_seconds)),
            "listings": [item.model_dump(mode="json") for item in listings],
        }
        _write_json_atomic(self._entry_path(source, key), payload)
        self.record_fetch(source, now_epoch=now_epoch)
        return fetched_at

    def record_fetch(self, source: str, *, now_epoch: float | None = None) -> None:
        """Actualiza `_meta.json` con el instante del último pedido real a la fuente."""
        epoch = self._now() if now_epoch is None else now_epoch
        meta = {
            "last_fetch_epoch": epoch,
            "last_fetch_at": _epoch_to_iso(epoch),
        }
        _write_json_atomic(self._meta_path(source), meta)

    def cooldown_remaining(self, source: str, min_interval_seconds: int) -> float:
        """Devuelve segundos restantes de enfriamiento antes de permitir un fetch real."""
        if min_interval_seconds <= 0:
            return 0.0
        meta_path = self._meta_path(source)
        if not meta_path.is_file():
            return 0.0
        try:
            raw = json.loads(meta_path.read_text(encoding="utf-8"))
            last_epoch = float(raw["last_fetch_epoch"])
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            return 0.0
        elapsed = self._now() - last_epoch
        remaining = float(min_interval_seconds) - elapsed
        return remaining if remaining > 0 else 0.0

    def clear(self, source: str | None = None) -> int:
        """Elimina archivos de caché (de una fuente o de todas) y devuelve la cantidad borrada."""
        target = self._source_dir(source) if source is not None else self.root
        if not target.is_dir():
            return 0
        removed = 0
        for entry in target.rglob("*.json"):
            if entry.is_file():
                entry.unlink()
                removed += 1
        return removed
