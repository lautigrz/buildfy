from __future__ import annotations

import json
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel

from src import doctor, main as cli_main
from src.ats import AtsReport, Check
from src.judge import judge_cv
from src.pipeline.auditor import build_auditor_user_prompt
from src.pipeline.generator import (
    CvGenerationOutput,
    build_generator_user_prompt,
    build_traceability_report,
)
from src.pipeline.base import StageResult
from src.pipeline.job_analyzer import JobAnalysis
from src.pipeline.matcher import (
    KeywordAnalysis,
    MatchReport,
    ScoreBreakdown,
    SelectionPlan,
)
from src.pipeline.models import StageMetrics
from src.privacy import (
    redact_profile_for_llm,
    redact_profile_json_for_llm,
    redact_text_pii,
)
from src.profile_normalizer import normalize_profile
from src.providers import (
    OllamaProvider,
    ProviderError,
    ProviderOutputError,
    create_provider,
    detect_ollama_models,
    provider_catalog,
    resolve_provider,
)
from src.render import FitResult
from src.schema import Personal, Profile, Reference, TailoredCV
from src.tailor import build_user_prompt


class _DummyResponse:
    def __init__(self, payload: dict[str, Any] | bytes) -> None:
        if isinstance(payload, bytes):
            self._data = payload
        else:
            self._data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self) -> _DummyResponse:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


class _TinySchema(BaseModel):
    ok: bool
    label: str


def _clear_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in (
        "CV_PROVIDER",
        "CV_MODEL",
        "CV_BASE_URL",
        "OPENAI_BASE_URL",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_BASE_URL",
        "OPENROUTER_API_KEY",
        "OPENROUTER_BASE_URL",
        "OLLAMA_BASE_URL",
        "OLLAMA_NUM_CTX",
        "OLLAMA_THINK",
        "OLLAMA_TIMEOUT",
        "CV_ANALYSIS_PROVIDER",
        "CV_ANALYSIS_MODEL",
        "CV_JUDGE_PROVIDER",
        "CV_JUDGE_MODEL",
    ):
        monkeypatch.delenv(variable, raising=False)


# ---------------------------------------------------------------------------
# 1. OllamaProvider.generate
# ---------------------------------------------------------------------------


def test_ollama_provider_sends_structured_schema_and_strips_think(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_provider_env(monkeypatch)
    captured: dict[str, Any] = {}

    def fake_urlopen(request: Any, timeout: float = 0) -> _DummyResponse:
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return _DummyResponse(
            {
                "message": {
                    "role": "assistant",
                    "content": '<think>razonamiento interno</think>\n{"ok": true, "label": "local"}',
                }
            }
        )

    monkeypatch.setattr("src.providers.urllib.request.urlopen", fake_urlopen)

    provider = OllamaProvider(base_url="http://localhost:11434/v1/")
    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="qwen3:4b",
        schema=_TinySchema,
    )

    assert result == {"ok": True, "label": "local"}
    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["body"]["model"] == "qwen3:4b"
    assert captured["body"]["stream"] is False
    assert captured["body"]["think"] is False
    assert captured["body"]["format"] == _TinySchema.model_json_schema()
    assert captured["body"]["options"]["num_ctx"] == 8192
    assert captured["body"]["messages"][0] == {"role": "system", "content": "sistema"}
    assert captured["body"]["messages"][1] == {"role": "user", "content": "usuario"}


def test_ollama_provider_handles_connection_and_empty_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_provider_env(monkeypatch)

    def fail_connect(request: Any, timeout: float = 0) -> _DummyResponse:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("src.providers.urllib.request.urlopen", fail_connect)
    provider = OllamaProvider()
    with pytest.raises(ProviderError, match="Ollama"):
        provider.generate(
            system_prompt="s",
            user_prompt="u",
            model="qwen3:4b",
            schema=_TinySchema,
        )

    monkeypatch.setattr(
        "src.providers.urllib.request.urlopen",
        lambda req, timeout=0: _DummyResponse({"message": {"content": "<think>only</think>"}}),
    )
    with pytest.raises(ProviderOutputError, match="vacío"):
        provider.generate(
            system_prompt="s",
            user_prompt="u",
            model="qwen3:4b",
            schema=_TinySchema,
        )


# ---------------------------------------------------------------------------
# 2. detect_ollama_models + provider_catalog + resolve_provider
# ---------------------------------------------------------------------------


def test_detect_ollama_models_and_provider_catalog_prioritize_qwen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_provider_env(monkeypatch)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/")

    def fake_urlopen(url: str, timeout: float = 0) -> _DummyResponse:
        assert url == "http://127.0.0.1:11434/api/tags"
        return _DummyResponse(
            {
                "models": [
                    {"name": "llama3.2:3b"},
                    {"name": "qwen3:4b"},
                    {"name": "mistral:7b"},
                    {"name": "qwen2.5:3b"},
                ]
            }
        )

    monkeypatch.setattr("src.providers.urllib.request.urlopen", fake_urlopen)

    ok, models, error = detect_ollama_models(allow_in_pytest=True)
    assert ok is True
    assert error is None
    assert models == ["qwen3:4b", "qwen2.5:3b", "llama3.2:3b", "mistral:7b"]

    catalog = provider_catalog()
    assert "ollama" in catalog["available"]
    assert catalog["provider"] == "ollama"
    assert catalog["model"] == "qwen3:4b"
    assert catalog["models"]["ollama"][0] == "qwen3:4b"
    assert catalog["local"]["ollama"]["available"] is True
    assert catalog["local"]["ollama"]["base_url"] == "http://127.0.0.1:11434"
    assert catalog["local"]["ollama"]["models"] == models

    assert resolve_provider("ollama", "qwen3:4b") == ("ollama", "qwen3:4b")
    assert resolve_provider("ollama") == ("ollama", "qwen3:4b")
    assert isinstance(create_provider("ollama"), OllamaProvider)


# ---------------------------------------------------------------------------
# 3. PII redaction in prompts vs real personal data in Typst payload
# ---------------------------------------------------------------------------


def test_pii_is_redacted_in_llm_prompts_but_preserved_in_build_payload(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    profile_with_ref = profile.model_copy(
        update={
            "references": [
                Reference(
                    id="ref_1",
                    name="Carlos Gómez",
                    role="Engineering Manager",
                    company="Nimbus Labs",
                    contact="carlos.gomez@nimbus.test / +54 9 11 4444-5555",
                )
            ]
        }
    )

    redacted_dict = redact_profile_for_llm(profile_with_ref)
    assert redacted_dict["personal"]["name"] == "[CANDIDATO]"
    assert redacted_dict["personal"]["email"] == "[EMAIL]"
    assert redacted_dict["personal"]["phone"] is None
    assert redacted_dict["personal"]["linkedin"] is None
    assert redacted_dict["personal"]["github"] is None
    assert redacted_dict["personal"]["portfolio"] is None
    assert redacted_dict["personal"]["location"] == profile_with_ref.personal.location
    assert redacted_dict["references"][0]["name"] == "[REFERENCIA]"
    assert redacted_dict["references"][0]["contact"] == "[CONTACTO]"
    assert redacted_dict["references"][0]["role"] == "Engineering Manager"
    assert redacted_dict["references"][0]["company"] == "Nimbus Labs"

    pii_values = [
        profile_with_ref.personal.name,
        profile_with_ref.personal.email,
        profile_with_ref.personal.phone or "",
        profile_with_ref.personal.linkedin or "",
        profile_with_ref.personal.portfolio or "",
        f'"github": "{profile_with_ref.personal.github}"' if profile_with_ref.personal.github else "",
        "Carlos Gómez",
        "carlos.gomez@nimbus.test",
    ]
    pii_values = [v for v in pii_values if v]

    tailor_prompt = build_user_prompt(job_text, profile_with_ref)
    for secret in pii_values:
        assert secret not in tailor_prompt, f"PII '{secret}' se filtró en tailor prompt"
    assert '"github": null' in tailor_prompt

    job_analysis = JobAnalysis(
        role_title="Senior Backend Engineer",
        work_area="Backend",
        seniority="senior",
        detected_lang="en",
        recommended_schema="it",
    )
    match_report = MatchReport(
        profile_fit_score=85,
        fit_verdict="alto",
        breakdown=ScoreBreakdown(
            must_have_ratio=0.9,
            nice_to_have_ratio=0.7,
            keyword_coverage_ratio=0.8,
        ),
        selection_plan=SelectionPlan(),
        keyword_analysis=KeywordAnalysis(exact=["Python", "FastAPI"]),
    )
    gen_prompt = build_generator_user_prompt(
        job_analysis,
        match_report,
        profile_with_ref,
        job_description=job_text,
    )
    for secret in pii_values:
        assert secret not in gen_prompt, f"PII '{secret}' se filtró en generator prompt"

    normalized = normalize_profile(profile_with_ref)
    traceability = build_traceability_report(tailored_cv, normalized)
    audit_prompt = build_auditor_user_prompt(
        tailored_cv,
        normalized,
        traceability,
        job_analysis=job_analysis,
        match_report=match_report,
        pdf_text=f"{profile_with_ref.personal.name} - {profile_with_ref.personal.email}",
    )
    for secret in pii_values:
        assert secret not in audit_prompt, f"PII '{secret}' se filtró en auditor prompt"

    # build_payload sí conserva el personal real para la plantilla Typst
    payload = cli_main.build_payload(profile_with_ref, tailored_cv)
    assert payload["personal"]["name"] == profile_with_ref.personal.name
    assert payload["personal"]["email"] == profile_with_ref.personal.email
    assert payload["personal"]["phone"] == profile_with_ref.personal.phone
    assert payload["personal"]["linkedin"] == profile_with_ref.personal.linkedin
    assert payload["personal"]["github"] == profile_with_ref.personal.github
    assert redact_profile_json_for_llm(profile_with_ref)


# ---------------------------------------------------------------------------
# 4. redact_text_pii + judge_cv
# ---------------------------------------------------------------------------


def test_redact_text_pii_and_judge_cv_mask_pdf_pii() -> None:
    personal = Personal(
        name="Lucía Fernández",
        email="lucia.fernandez@example.com",
        phone="+54 9 11 5555-1234",
        location="Buenos Aires, Argentina",
        linkedin="https://linkedin.com/in/luciafernandez",
        github="https://github.com/luciafernandez",
        portfolio="https://lucia.dev",
    )
    pdf_text = (
        "LUCÍA FERNÁNDEZ\n"
        "Buenos Aires, Argentina | lucia.fernandez@example.com | +54 9 11 5555-1234\n"
        "Tel alternativo: 5491155551234\n"
        "https://linkedin.com/in/luciafernandez | https://github.com/luciafernandez | https://lucia.dev\n"
        "Senior Backend Engineer with Python and FastAPI."
    )

    masked = redact_text_pii(pdf_text, personal)
    assert "[CANDIDATO]" in masked
    assert "[EMAIL]" in masked
    assert "[TELEFONO]" in masked
    assert "[LINKEDIN]" in masked
    assert "[GITHUB]" in masked
    assert "[PORTFOLIO]" in masked
    assert "lucia.fernandez@example.com" not in masked
    assert "5555-1234" not in masked
    assert "5491155551234" not in masked
    assert "linkedin.com/in/luciafernandez" not in masked
    assert "github.com/luciafernandez" not in masked
    assert "lucia.dev" not in masked
    assert "Lucía Fernández" not in masked
    assert "LUCÍA FERNÁNDEZ" not in masked
    assert "Buenos Aires, Argentina" in masked

    captured_prompts: list[str] = []

    class FakeJudgeClient:
        name = "fake"

        def generate(self, **kwargs: Any) -> dict[str, Any]:
            captured_prompts.append(kwargs["user_prompt"])
            return {
                "rubric": {
                    "must_have_score": 35,
                    "experience_score": 22,
                    "skills_keywords_score": 18,
                    "clarity_fit_score": 13,
                },
                "must_have": [],
                "nice_to_have": [],
                "matched_keywords": ["Python"],
                "missing_keywords": [],
                "summary": "Buen ajuste técnico.",
                "recommendations": ["Mantener métricas visibles."],
            }

    judgment = judge_cv(
        pdf_text,
        "Backend Engineer Python FastAPI",
        client=FakeJudgeClient(),
        personal=personal,
    )
    assert judgment.evaluated is True
    assert captured_prompts
    sent = captured_prompts[0]
    assert "lucia.fernandez@example.com" not in sent
    assert "5555-1234" not in sent
    assert "LUCÍA FERNÁNDEZ" not in sent
    assert "[CANDIDATO]" in sent
    assert "[EMAIL]" in sent


# ---------------------------------------------------------------------------
# 5. Router por etapas en src/main.py
# ---------------------------------------------------------------------------


def test_stage_router_splits_analysis_and_generation_providers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
) -> None:
    _clear_provider_env(monkeypatch)
    calls: dict[str, list[tuple[str | None, str | None]]] = {
        "analyze": [],
        "match": [],
        "generate": [],
        "audit": [],
        "judge": [],
    }

    fake_analysis = JobAnalysis(
        role_title="Backend Engineer",
        work_area="IT",
        seniority="senior",
        detected_lang="en",
        recommended_schema="it",
    )
    fake_match = MatchReport(
        profile_fit_score=82,
        fit_verdict="alto",
        breakdown=ScoreBreakdown(
            must_have_ratio=0.85,
            nice_to_have_ratio=0.7,
            keyword_coverage_ratio=0.8,
        ),
        selection_plan=SelectionPlan(),
        keyword_analysis=KeywordAnalysis(exact=["Python"]),
    )

    def fake_analyze_job(
        job_description: str,
        *,
        provider: str | None = None,
        model: str | None = None,
        cache: Any = None,
    ) -> StageResult[JobAnalysis]:
        calls["analyze"].append((provider, model))
        return StageResult(
            data=fake_analysis,
            metrics=StageMetrics(stage="job_analysis", cached=False, elapsed_ms=10),
        )

    def fake_match_profile(
        job_analysis: JobAnalysis,
        profile: Profile,
        *,
        provider: str | None = None,
        model: str | None = None,
        cache: Any = None,
    ) -> StageResult[MatchReport]:
        calls["match"].append((provider, model))
        return StageResult(
            data=fake_match,
            metrics=StageMetrics(stage="profile_match", cached=False, elapsed_ms=10),
        )

    def fake_generate_cv(
        job_analysis: JobAnalysis,
        match_report: MatchReport,
        profile: Profile,
        **kwargs: Any,
    ) -> StageResult[CvGenerationOutput]:
        calls["generate"].append((kwargs.get("provider"), kwargs.get("model")))
        trace = build_traceability_report(tailored_cv, profile)
        return StageResult(
            data=CvGenerationOutput(cv=tailored_cv, traceability=trace),
            metrics=StageMetrics(stage="cv_generation", cached=False, elapsed_ms=20),
        )

    def fake_render(payload: dict[str, Any], out_path: Path, template_path: Path) -> FitResult:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
        return FitResult(data=payload, page_count=1, adjustments=[])

    def fake_verify_ats(*args: Any, **kwargs: Any) -> AtsReport:
        return AtsReport(
            checks=[Check(name="Longitud", passed=True, detail="1 página")],
            matched_keywords=["Python"],
            missing_keywords=[],
        )

    monkeypatch.setattr(cli_main, "analyze_job", fake_analyze_job)
    monkeypatch.setattr(cli_main, "match_profile_to_job", fake_match_profile)
    monkeypatch.setattr(cli_main, "generate_cv", fake_generate_cv)
    monkeypatch.setattr(cli_main, "render_cv_single_page", fake_render)
    monkeypatch.setattr(cli_main, "verify_ats", fake_verify_ats)
    monkeypatch.setattr(cli_main, "extract_text", lambda path: "Python FastAPI")

    out_pdf = tmp_path / "hybrid.pdf"
    code = cli_main.main(
        [
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
            "--out",
            str(out_pdf),
            "--analysis-provider",
            "ollama",
            "--analysis-model",
            "qwen3:4b",
            "--provider",
            "deepseek",
            "--model",
            "deepseek-flash",
            "--no-judge",
        ]
    )

    assert code == 0
    assert calls["analyze"] == [("ollama", "qwen3:4b")]
    assert calls["match"] == [("ollama", "qwen3:4b")]
    assert calls["generate"] == [("deepseek", "deepseek-flash")]


def test_ollama_provider_skips_audit_and_judge_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
) -> None:
    _clear_provider_env(monkeypatch)
    audit_called = {"audit": False, "judge": False}

    fake_analysis = JobAnalysis(
        role_title="Backend Engineer",
        work_area="IT",
        seniority="senior",
        detected_lang="en",
        recommended_schema="it",
    )
    fake_match = MatchReport(
        profile_fit_score=80,
        fit_verdict="alto",
        breakdown=ScoreBreakdown(
            must_have_ratio=0.8,
            nice_to_have_ratio=0.7,
            keyword_coverage_ratio=0.8,
        ),
        selection_plan=SelectionPlan(),
        keyword_analysis=KeywordAnalysis(exact=["Python"]),
    )

    monkeypatch.setattr(
        cli_main,
        "analyze_job",
        lambda *a, **kw: StageResult(
            data=fake_analysis,
            metrics=StageMetrics(stage="job_analysis", cached=False, elapsed_ms=5),
        ),
    )
    monkeypatch.setattr(
        cli_main,
        "match_profile_to_job",
        lambda *a, **kw: StageResult(
            data=fake_match,
            metrics=StageMetrics(stage="profile_match", cached=False, elapsed_ms=5),
        ),
    )
    monkeypatch.setattr(
        cli_main,
        "generate_cv",
        lambda ja, mr, prof, **kw: StageResult(
            data=CvGenerationOutput(
                cv=tailored_cv,
                traceability=build_traceability_report(tailored_cv, prof),
            ),
            metrics=StageMetrics(stage="cv_generation", cached=False, elapsed_ms=10),
        ),
    )

    def fake_render(payload: dict[str, Any], out_path: Path, template_path: Path) -> FitResult:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
        return FitResult(data=payload, page_count=1, adjustments=[])

    monkeypatch.setattr(cli_main, "render_cv_single_page", fake_render)
    monkeypatch.setattr(
        cli_main,
        "verify_ats",
        lambda *a, **kw: AtsReport(
            checks=[Check(name="Longitud", passed=True, detail="1 página")],
            matched_keywords=["Python"],
            missing_keywords=[],
        ),
    )

    def fail_audit(*args: Any, **kwargs: Any) -> Any:
        audit_called["audit"] = True
        raise AssertionError("audit_cv no debería ejecutarse por defecto con ollama")

    def fail_judge(*args: Any, **kwargs: Any) -> Any:
        audit_called["judge"] = True
        raise AssertionError("judge_cv no debería ejecutarse por defecto con ollama")

    monkeypatch.setattr(cli_main, "audit_cv", fail_audit)
    monkeypatch.setattr(cli_main, "judge_cv", fail_judge)

    out_pdf = tmp_path / "local.pdf"
    code = cli_main.main(
        [
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
            "--out",
            str(out_pdf),
            "--provider",
            "ollama",
            "--model",
            "qwen3:4b",
        ]
    )

    assert code == 0
    assert audit_called == {"audit": False, "judge": False}


# ---------------------------------------------------------------------------
# 6. run_doctor() includes ollama check
# ---------------------------------------------------------------------------


def test_run_doctor_includes_ollama_check(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)
    (tmp_path / "data" / "profile.json").write_text(
        json.dumps(
            {
                "personal": {"name": "Ana Pérez", "email": "ana@example.com"},
                "summary_base": "Backend Python.",
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "templates").mkdir(parents=True, exist_ok=True)
    (tmp_path / "templates" / "cv.typ").write_text("// stub", encoding="utf-8")

    monkeypatch.setattr(
        doctor,
        "provider_catalog",
        lambda: {
            "available": ["ollama"],
            "provider": "ollama",
            "model": "qwen3:4b",
            "models": {"ollama": ["qwen3:4b"]},
        },
    )
    monkeypatch.setattr(
        doctor,
        "detect_ollama_models",
        lambda: (True, ["qwen3:4b", "qwen2.5:3b"], None),
    )

    report = doctor.run_doctor(tmp_path)
    checks_by_id = {check["id"]: check for check in report["checks"]}

    assert "ollama" in checks_by_id
    assert checks_by_id["ollama"]["status"] == "ok"
    assert "qwen3:4b" in checks_by_id["ollama"]["detail"]
    assert "ollama" in checks_by_id["providers"]["detail"].lower()

    monkeypatch.setattr(
        doctor,
        "detect_ollama_models",
        lambda: (False, [], "connection refused"),
    )
    report_missing = doctor.run_doctor(tmp_path)
    missing_check = {c["id"]: c for c in report_missing["checks"]}["ollama"]
    assert missing_check["status"] == "warning"
    assert "Ollama no detectado" in missing_check["detail"]
