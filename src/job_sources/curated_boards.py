"""Tableros públicos curados de Greenhouse y Lever con contratación en LATAM/remoto."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from src.job_sources.models import CuratedAtsBoard

_VALID_SLUG_RE = re.compile(r"^[a-zA-Z0-9_-]{1,80}$")

CURATED_ATS_BOARDS: tuple[CuratedAtsBoard, ...] = (
    # Greenhouse
    CuratedAtsBoard(
        platform="greenhouse",
        slug="deel",
        name="Deel",
        company_url="https://www.deel.com",
        region_hint="LATAM / Remoto",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="vercel",
        name="Vercel",
        company_url="https://vercel.com",
        region_hint="Remoto Global",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="stripe",
        name="Stripe",
        company_url="https://stripe.com",
        region_hint="LATAM / Remoto",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="gitlab",
        name="GitLab",
        company_url="https://about.gitlab.com",
        region_hint="Remoto Global",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="datadog",
        name="Datadog",
        company_url="https://www.datadoghq.com",
        region_hint="LATAM / Remoto",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="sentry",
        name="Sentry",
        company_url="https://sentry.io",
        region_hint="Remoto / Américas",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="twilio",
        name="Twilio",
        company_url="https://www.twilio.com",
        region_hint="LATAM / Remoto",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="airbyte",
        name="Airbyte",
        company_url="https://airbyte.com",
        region_hint="Remoto Global",
    ),
    CuratedAtsBoard(
        platform="greenhouse",
        slug="tiendanube",
        name="Tiendanube",
        company_url="https://www.tiendanube.com",
        region_hint="Argentina / LATAM",
    ),
    # Lever
    CuratedAtsBoard(
        platform="lever",
        slug="kavak",
        name="Kavak",
        company_url="https://www.kavak.com",
        region_hint="Argentina / LATAM",
    ),
    CuratedAtsBoard(
        platform="lever",
        slug="nubank",
        name="Nubank",
        company_url="https://nubank.com.br",
        region_hint="LATAM / Remoto",
    ),
    CuratedAtsBoard(
        platform="lever",
        slug="ramp",
        name="Ramp",
        company_url="https://ramp.com",
        region_hint="Américas / Remoto",
    ),
    CuratedAtsBoard(
        platform="lever",
        slug="spotify",
        name="Spotify",
        company_url="https://www.spotify.com",
        region_hint="LATAM / Remoto",
    ),
    CuratedAtsBoard(
        platform="lever",
        slug="bairesdev",
        name="BairesDev",
        company_url="https://www.bairesdev.com",
        region_hint="Argentina / LATAM",
    ),
)


def curated_boards_as_dicts() -> list[dict[str, object]]:
    """Serializa la lista curada de tableros ATS para respuestas JSON."""
    return [board.model_dump(mode="json") for board in CURATED_ATS_BOARDS]


def resolve_ats_boards(
    platform: Literal["greenhouse", "lever"],
    custom_specs: Sequence[str] | None = None,
) -> list[CuratedAtsBoard]:
    """Combina tableros curados y personalizados (`platform:slug`) validando slugs."""
    curated_by_slug: dict[str, CuratedAtsBoard] = {
        board.slug.casefold(): board
        for board in CURATED_ATS_BOARDS
        if board.platform == platform
    }

    resolved: list[CuratedAtsBoard] = []
    seen: set[str] = set()

    for raw in custom_specs or ():
        spec = str(raw or "").strip()
        if ":" not in spec:
            continue
        spec_platform, spec_slug = spec.split(":", 1)
        if spec_platform.strip().casefold() != platform:
            continue
        slug = spec_slug.strip()
        if not _VALID_SLUG_RE.match(slug):
            continue
        key = slug.casefold()
        if key in seen:
            continue
        seen.add(key)
        if key in curated_by_slug:
            resolved.append(curated_by_slug[key])
        else:
            resolved.append(
                CuratedAtsBoard(
                    platform=platform,
                    slug=slug,
                    name=slug.replace("-", " ").replace("_", " ").title(),
                    company_url=None,
                    region_hint="Personalizado",
                )
            )

    for board in CURATED_ATS_BOARDS:
        if board.platform != platform:
            continue
        key = board.slug.casefold()
        if key in seen:
            continue
        seen.add(key)
        resolved.append(board)

    return resolved
