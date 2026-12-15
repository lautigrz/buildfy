from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ats import AtsReport, Check
from src.cv_schemas import resolve_schema
from src.judge import (
    AtsJudgment,
    JudgeLLMOutput,
    JudgeRubric,
    RequirementCheck,
    calibrate_judgment,
    judge_cv,
)
from src.main import main
from src.providers import ProviderError
from src.render import typst_available
from src.schema import Profile, TailoredCV


def _sample_llm_output(
    *,
    must_have: list[RequirementCheck] | None = None,
    rubric: JudgeRubric | None = None,
) -> JudgeLLMOutput:
    return JudgeLLMOutput(
        rubric=rubric
        or JudgeRubric(
            must_have_score=36,
            experience_score=22,
            skills_keywords_score=18,
            clarity_fit_score=13,
        ),
        must_have=must_have
        if must_have is not None
        else [
            RequirementCheck(
                requirement="Experiencia en reposición de mercadería",
                status="met",
                evidence="Repositor en Supermercado DIA e Hiperchangomas",
            ),
            RequirementCheck(
                requirement="Manejo de zorra manual",
                status="met",
                evidence="Traslado de mercadería con zorra manual",
            ),
        ],
        nice_to_have=[
            RequirementCheck(
                requirement="Conocimiento de SAP",
                status="missing",
                evidence=None,
            )
        ],
        matched_keywords=["reposición", "control de stock", "zorra manual"],
        missing_keywords=["SAP"],
        summary="Alto encaje para el puesto de repositor con experiencia directa en góndola y depósito.",
        recommendations=[
            "Agregar cantidad aproximada de SKUs o volumen diario si lo recordás.",
            "Mantener destacada la disponibilidad horaria para turnos rotativos.",
        ],
    )


class _StubJudgeProvider:
    name = "stub-judge"

    def __init__(self, response: dict | Exception) -> None:
        self.response = response
        self.calls: list[dict] = []

    def generate(self, **kwargs) -> dict:
        self.calls.append(kwargs)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def test_calibrate_judgment_caps_on_missing_must_have_and_hard_ats() -> None:
    # Caso ideal: sin excluyentes faltantes
    score, verdict = calibrate_judgment(_sample_llm_output())
    assert score == 89
    assert verdict == "alto"

    # 1 requisito excluyente faltante -> tope 65
    one_missing = _sample_llm_output(
        must_have=[
            RequirementCheck(requirement="Reposición", status="met", evidence="DIA"),
            RequirementCheck(requirement="Licencia de conducir", status="missing"),
        ]
    )
    score, verdict = calibrate_judgment(one_missing)
    assert score == 65
    assert verdict == "medio"

    # 2+ requisitos excluyentes faltantes -> tope 45
    two_missing = _sample_llm_output(
        must_have=[
            RequirementCheck(requirement="Licencia", status="missing"),
            RequirementCheck(requirement="3 años en SAP", status="missing"),
        ]
    )
    score, verdict = calibrate_judgment(two_missing)
    assert score == 45
    assert verdict == "bajo"

    # Falla técnica dura (>1 página) -> tope 40
    hard_fail_report = AtsReport(
        checks=[
            Check("Texto extraíble", True),
            Check("Longitud (1 página)", False, "2 página(s)"),
        ],
        matched_keywords=["reposición"],
        missing_keywords=[],
    )
    score, verdict = calibrate_judgment(_sample_llm_output(), hard_fail_report)
    assert score == 40
    assert verdict == "bajo"


def test_judge_cv_success_and_non_fatal_errors() -> None:
    schema = resolve_schema("general")
    provider = _StubJudgeProvider(_sample_llm_output().model_dump())

    judgment = judge_cv(
        "Lucía Fernández - Repositora en Supermercado con zorra manual.",
        "Buscamos repositor con experiencia en góndola y zorra manual.",
        schema=schema,
        client=provider,
    )
    assert judgment.evaluated is True
    assert judgment.score == 89
    assert judgment.verdict == "alto"
    assert len(judgment.must_have) == 2
    assert len(judgment.recommendations) == 2
    assert "<esquema>" in provider.calls[0]["user_prompt"]

    # Error del proveedor no es fatal
    failing = _StubJudgeProvider(ProviderError("timeout"))
    failed = judge_cv("texto", "puesto", schema=schema, client=failing)
    assert failed.evaluated is False
    assert failed.score is None
    assert "timeout" in (failed.error or "")

    # PDF sin texto no llama al proveedor
    empty = judge_cv("   ", "puesto", schema=schema, client=provider)
    assert empty.evaluated is False


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_cli_judge_primary_score_and_no_judge_flag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile_path: Path,
    job_path: Path,
    template_path: Path,
    tailored_cv: TailoredCV,
) -> None:
    monkeypatch.setattr("src.main.tailor_cv", lambda *a, **kw: tailored_cv)
    monkeypatch.setattr(
        "src.main.judge_cv",
        lambda *a, **kw: AtsJudgment(
            evaluated=True,
            score=77,
            verdict="alto",
            rubric=JudgeRubric(
                must_have_score=32,
                experience_score=20,
                skills_keywords_score=15,
                clarity_fit_score=10,
            ),
            summary="Buen encaje técnico.",
            recommendations=["Agregar métricas de tráfico."],
            provider="stub",
            model="stub-model",
        ),
    )

    out_pdf = tmp_path / "judged.pdf"
    result_json = tmp_path / "result.json"
    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_path),
            "--template",
            str(template_path),
            "--result-json",
            str(result_json),
        ]
    )
    assert code == 0
    payload = json.loads(result_json.read_text(encoding="utf-8"))
    assert payload["ats_score"] == 77
    assert isinstance(payload["technical_score"], int)
    assert payload["judge"]["evaluated"] is True
    assert payload["judge"]["verdict"] == "alto"

    # Con --no-judge omite el juez y usa el score técnico
    result_no_judge = tmp_path / "result-no-judge.json"
    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "no-judge.pdf"),
            "--profile",
            str(profile_path),
            "--template",
            str(template_path),
            "--no-judge",
            "--result-json",
            str(result_no_judge),
        ]
    )
    assert code == 0
    payload_no_judge = json.loads(result_no_judge.read_text(encoding="utf-8"))
    assert payload_no_judge["judge"] is None
    assert payload_no_judge["ats_score"] == payload_no_judge["technical_score"]


def test_judge_llm_output_deduplicates_and_truncates_oversized_lists() -> None:
    from src.judge import JudgeLLMOutput

    raw = {
        "rubric": {
            "must_have_score": 32,
            "experience_score": 20,
            "skills_keywords_score": 16,
            "clarity_fit_score": 12,
        },
        "must_have": [
            {"requirement": f"Req {i}", "status": "met", "evidence": "Ev"}
            for i in range(10)
        ]
        + [{"requirement": "req 0", "status": "met", "evidence": "Dup"}],
        "nice_to_have": [
            {"requirement": f"Nice {i}", "status": "partial", "evidence": None}
            for i in range(8)
        ],
        "matched_keywords": [f"kw{i}" for i in range(28)] + ["KW0", "  kw1  ", ""],
        "missing_keywords": [f"miss{i}" for i in range(18)] + ["MISS0"],
        "summary": "Buen ajuste general.",
        "recommendations": [f"Rec {i}" for i in range(6)] + ["rec 0"],
    }
    parsed = JudgeLLMOutput.model_validate(raw)
    assert len(parsed.must_have) == 8
    assert len(parsed.nice_to_have) == 6
    assert len(parsed.matched_keywords) == 20
    assert len(parsed.missing_keywords) == 15
    assert len(parsed.recommendations) == 4
    assert parsed.matched_keywords[0] == "kw0"
