from __future__ import annotations

import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.judge import AtsJudgment
from src.main import main
from src.pipeline import AuditIssue, AuditReport, StageMetrics, StageResult
from src.providers import OpenRouterProvider, _openrouter_think_enabled
from src.render import typst_available
from src.schema import Profile, TailoredCV


class _RecordingEndpoint:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


def _ok_openai_response(payload: str = '{"ok": 1}') -> Any:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=payload))]
    )


def test_openrouter_disables_reasoning_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_THINK", raising=False)
    assert _openrouter_think_enabled() is False

    endpoint = _RecordingEndpoint(_ok_openai_response('{"ok": 1}'))
    provider = OpenRouterProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="google/gemini-2.5-flash",
        schema=TailoredCV,
    )

    assert result == {"ok": 1}
    assert len(endpoint.calls) == 1
    assert endpoint.calls[0]["extra_body"] == {"reasoning": {"enabled": False}}


@pytest.mark.parametrize("raw_value", ["1", "true", "yes", "on", "TRUE"])
def test_openrouter_allows_reasoning_when_env_enabled(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str,
) -> None:
    monkeypatch.setenv("OPENROUTER_THINK", raw_value)
    assert _openrouter_think_enabled() is True

    endpoint = _RecordingEndpoint(_ok_openai_response('{"ok": 2}'))
    provider = OpenRouterProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="google/gemini-2.5-flash",
        schema=TailoredCV,
    )

    assert result == {"ok": 2}
    assert len(endpoint.calls) == 1
    assert "extra_body" not in endpoint.calls[0]


def test_openrouter_falls_back_without_extra_body_when_reasoning_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_THINK", raising=False)
    monkeypatch.setattr("src.providers.time.sleep", lambda seconds: None)

    class RejectReasoningEndpoint:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def create(self, **kwargs: Any) -> Any:
            self.calls.append(kwargs)
            if "extra_body" in kwargs:
                raise RuntimeError("400 Bad Request: unsupported parameter 'reasoning'")
            return _ok_openai_response('{"ok": 3}')

    endpoint = RejectReasoningEndpoint()
    provider = OpenRouterProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="openai/gpt-4o-mini",
        schema=TailoredCV,
    )

    assert result == {"ok": 3}
    assert len(endpoint.calls) == 2
    assert endpoint.calls[0]["extra_body"] == {"reasoning": {"enabled": False}}
    assert "extra_body" not in endpoint.calls[1]
    assert endpoint.calls[1]["response_format"] == {"type": "json_object"}


def test_openrouter_falls_back_when_both_reasoning_and_response_format_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENROUTER_THINK", raising=False)
    monkeypatch.setattr("src.providers.time.sleep", lambda seconds: None)

    class StrictEndpoint:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def create(self, **kwargs: Any) -> Any:
            self.calls.append(kwargs)
            if "extra_body" in kwargs:
                raise RuntimeError("400 unknown field: extra_body")
            if "response_format" in kwargs:
                raise RuntimeError("400 response_format is not supported")
            return _ok_openai_response('{"ok": 4}')

    endpoint = StrictEndpoint()
    provider = OpenRouterProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="custom/model",
        schema=TailoredCV,
    )

    assert result == {"ok": 4}
    assert len(endpoint.calls) == 3
    assert "extra_body" in endpoint.calls[0]
    assert "extra_body" not in endpoint.calls[1]
    assert "response_format" in endpoint.calls[1]
    assert "extra_body" not in endpoint.calls[2]
    assert "response_format" not in endpoint.calls[2]


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_cli_runs_audit_and_judge_in_parallel_without_auto_repair(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    barrier = threading.Barrier(2, timeout=5.0)
    thread_ids: dict[str, int] = {}

    def fake_audit(*args: Any, **kwargs: Any) -> StageResult[AuditReport]:
        thread_ids["audit"] = threading.get_ident()
        barrier.wait()
        return StageResult(
            data=AuditReport(
                evaluated=True,
                document_ats_score=91,
                passed=True,
                issues=[],
                summary="Auditoría paralela OK.",
            ),
            metrics=StageMetrics(stage="cv_auditing", elapsed_ms=25, attempts=1),
        )

    def fake_judge(*args: Any, **kwargs: Any) -> AtsJudgment:
        thread_ids["judge"] = threading.get_ident()
        barrier.wait()
        return AtsJudgment(
            evaluated=True,
            score=89,
            verdict="alto",
            summary="Veredicto paralelo OK.",
        )

    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)
    monkeypatch.setattr("src.main.audit_cv", fake_audit)
    monkeypatch.setattr("src.main.judge_cv", fake_judge)

    result_path = tmp_path / "result-parallel.json"
    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "parallel.pdf"),
            "--profile",
            str(profile_path),
            "--progress",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert set(thread_ids.keys()) == {"audit", "judge"}
    assert thread_ids["audit"] != thread_ids["judge"]

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["audit"]["document_ats_score"] == 91
    assert payload["judge"]["score"] == 89
    assert payload["ats_score"] == 89

    stderr = capsys.readouterr().err
    events = [
        json.loads(line[len("@@PROGRESS ") :])
        for line in stderr.splitlines()
        if line.startswith("@@PROGRESS ")
    ]
    stages = [event["stage"] for event in events]
    assert "auditing" in stages
    assert "judge" in stages
    assert stages[-1] == "done"


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_cli_re_judges_repaired_pdf_when_auto_repair_triggers(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    defective_cv = tailored_cv.model_copy(
        update={
            "skills": [
                tailored_cv.skills[0].model_copy(
                    update={"items": [*tailored_cv.skills[0].items, "Rust"]}
                ),
                *tailored_cv.skills[1:],
            ]
        },
        deep=True,
    )

    tailor_calls = 0

    def fake_tailor(job: str, profile: Profile, **kwargs: Any) -> TailoredCV:
        nonlocal tailor_calls
        tailor_calls += 1
        return defective_cv if tailor_calls == 1 else tailored_cv

    audit_calls = 0

    def fake_audit(*args: Any, **kwargs: Any) -> StageResult[AuditReport]:
        nonlocal audit_calls
        audit_calls += 1
        if audit_calls == 1:
            return StageResult(
                data=AuditReport(
                    evaluated=True,
                    document_ats_score=45,
                    passed=False,
                    issues=[
                        AuditIssue(
                            severity="critical",
                            category="fabrication",
                            location="skills[0]",
                            explanation="Skill no respaldada: 'Rust'.",
                            suggested_fix="Eliminar 'Rust' de skills.",
                        )
                    ],
                    summary="Hallazgo crítico inicial.",
                ),
                metrics=StageMetrics(stage="cv_auditing", elapsed_ms=10, attempts=1),
            )
        return StageResult(
            data=AuditReport(
                evaluated=True,
                document_ats_score=94,
                passed=True,
                issues=[],
                summary="CV reparado sin hallazgos.",
            ),
            metrics=StageMetrics(stage="cv_auditing", elapsed_ms=11, attempts=1),
        )

    judge_seen_texts: list[str] = []

    def fake_judge(pdf_text: str, *args: Any, **kwargs: Any) -> AtsJudgment:
        judge_seen_texts.append(pdf_text)
        if len(judge_seen_texts) == 1:
            return AtsJudgment(
                evaluated=True,
                score=52,
                verdict="bajo",
                summary="Veredicto del PDF inicial.",
            )
        return AtsJudgment(
            evaluated=True,
            score=93,
            verdict="alto",
            summary="Veredicto del PDF reparado.",
        )

    monkeypatch.setattr("src.main.tailor_cv", fake_tailor)
    monkeypatch.setattr("src.main.audit_cv", fake_audit)
    monkeypatch.setattr("src.main.judge_cv", fake_judge)

    result_path = tmp_path / "result-repaired.json"
    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "repaired.pdf"),
            "--profile",
            str(profile_path),
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert tailor_calls == 2
    assert audit_calls == 2
    assert len(judge_seen_texts) == 2
    assert "Rust" in judge_seen_texts[0]
    assert "Rust" not in judge_seen_texts[1]

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["auto_repaired"] is True
    assert payload["auto_repair_attempts"] == 1
    assert payload["judge"]["score"] == 93
    assert payload["judge"]["summary"] == "Veredicto del PDF reparado."
    assert payload["ats_score"] == 93
