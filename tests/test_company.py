from __future__ import annotations

import pytest

from src.company import (
    RESEARCH_SYSTEM_PROMPT,
    CompanyResearchError,
    build_research_prompt,
    fetch_company_page,
    research_company,
)
from src.schema import CompanyBrief


class FakeHeaders:
    def get_content_charset(self) -> str:
        return "utf-8"


class FakeResponse:
    def __init__(self, body: str, url: str) -> None:
        self._body = body.encode("utf-8")
        self._url = url
        self.headers = FakeHeaders()

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def read(self, limit: int = -1) -> bytes:
        if limit < 0:
            return self._body
        return self._body[:limit]

    def geturl(self) -> str:
        return self._url


class FakeProvider:
    name = "fake"

    def __init__(self, response: dict) -> None:
        self.response = response
        self.calls: list[dict] = []

    def generate(self, **kwargs: object) -> dict:
        self.calls.append(kwargs)
        return self.response


def _long_html() -> str:
    body = (
        "<html><head><style>.x{color:red}</style><script>ignored()</script>"
        "</head><body><nav>menú</nav>"
        "<h1>Acme Cloud</h1>"
        "<p>Acme Cloud builds observability tools for distributed teams.</p>"
        "<p>Its platform helps engineering teams monitor production services "
        "and respond to incidents faster across multiple regions.</p>"
        "<footer>Contacto</footer></body></html>"
    )
    return body + ("<p>Detalle adicional del producto y la cultura interna.</p>" * 8)


def test_fetch_company_page_extracts_visible_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "src.company.urlopen",
        lambda request, timeout: FakeResponse(_long_html(), "https://acme.example/about"),
    )

    text, source = fetch_company_page("https://acme.example")

    assert source == "https://acme.example/about"
    assert "Acme Cloud builds observability tools" in text
    assert "ignored()" not in text
    assert "color:red" not in text


def test_fetch_rejects_non_http_urls() -> None:
    with pytest.raises(CompanyResearchError):
        fetch_company_page("file:///etc/passwd")


def test_fetch_rejects_private_addresses() -> None:
    with pytest.raises(CompanyResearchError):
        fetch_company_page("http://127.0.0.1/admin")
    with pytest.raises(CompanyResearchError):
        fetch_company_page("http://localhost:8000")


def test_research_without_url_does_not_call_provider() -> None:
    class ExplodingProvider:
        name = "fake"

        def generate(self, **kwargs: object) -> dict:
            raise AssertionError("no debería llamarse")

    brief = research_company("Acme", client=ExplodingProvider())

    assert brief.researched is False
    assert brief.error
    assert brief.name == "Acme"


def test_research_uses_url_host_when_name_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "src.company.fetch_company_page",
        lambda url: ("texto suficiente " * 20, "https://acme.example"),
    )
    provider = FakeProvider({"facts": ["Hace herramientas."], "summary_angle": None})

    brief = research_company("", "https://acme.example/about", client=provider)

    assert brief.name == "acme.example"
    assert brief.researched is True


def test_research_fetch_error_is_non_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(url: str) -> tuple[str, str]:
        raise CompanyResearchError("sitio caído")

    monkeypatch.setattr("src.company.fetch_company_page", fail)

    brief = research_company("Acme", "https://acme.example", client=None)

    assert brief.researched is False
    assert "sitio caído" in (brief.error or "")


def test_research_company_uses_page_as_only_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "src.company.fetch_company_page",
        lambda url: ("Acme Cloud builds observability tools.", "https://acme.example"),
    )
    provider = FakeProvider(
        {
            "facts": [
                "Construye herramientas de observabilidad.",
                "Construye herramientas de observabilidad.",
                "Trabaja con equipos distribuidos.",
            ],
            "summary_angle": "Conectar la experiencia en backend con observabilidad.",
        }
    )

    brief = research_company(
        "Acme",
        "https://acme.example",
        provider="fake",
        model="test-model",
        client=provider,
    )

    assert brief.researched is True
    assert brief.name == "Acme"
    assert brief.source == "https://acme.example"
    assert brief.facts == [
        "Construye herramientas de observabilidad.",
        "Trabaja con equipos distribuidos.",
    ]
    assert brief.summary_angle
    call = provider.calls[0]
    assert call["system_prompt"] == RESEARCH_SYSTEM_PROMPT
    assert "Acme Cloud builds observability tools." in call["user_prompt"]
    assert "No completes datos" in call["system_prompt"]


def test_research_provider_error_is_non_fatal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "src.company.fetch_company_page",
        lambda url: ("texto suficiente " * 20, "https://acme.example"),
    )
    provider = FakeProvider({})

    def fail(**kwargs: object) -> dict:
        raise RuntimeError("proveedor caído")

    provider.generate = fail  # type: ignore[method-assign]

    brief = research_company(
        "Acme",
        "https://acme.example",
        client=provider,
    )

    assert brief.researched is False
    assert "proveedor caído" in (brief.error or "")


def test_build_research_prompt_contains_source_and_limits() -> None:
    prompt = build_research_prompt("Acme", "https://acme.example", "Texto del sitio.")

    assert "Acme" in prompt
    assert "https://acme.example" in prompt
    assert "Texto del sitio." in prompt
    assert "No uses información que no esté" in prompt


def test_company_brief_defaults() -> None:
    brief = CompanyBrief(name="Acme")

    assert brief.researched is False
    assert brief.facts == []
    assert brief.url is None
