from __future__ import annotations

import json
from pathlib import Path

import pytest

from src import doctor, main as cli_main


def _write_valid_profile(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "personal": {"name": "Ana Pérez", "email": "ana@example.com"},
                "summary_base": "Backend Python.",
            }
        ),
        encoding="utf-8",
    )


def test_run_doctor_passes_with_valid_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_valid_profile(tmp_path / "data" / "profile.json")
    (tmp_path / "templates").mkdir(parents=True, exist_ok=True)
    (tmp_path / "templates" / "cv.typ").write_text("// stub", encoding="utf-8")
    monkeypatch.setattr(
        doctor,
        "provider_catalog",
        lambda: {"available": ["openai"], "provider": "openai", "model": "gpt-4o-mini", "models": {}},
    )

    report = doctor.run_doctor(tmp_path)

    assert report["ok"] is True
    ids = {check["id"]: check["status"] for check in report["checks"]}
    assert ids["python"] == "ok"
    assert ids["pypdf"] == "ok"
    assert ids["providers"] == "ok"
    assert ids["profiles"] == "ok"
    assert ids["template"] == "ok"


def test_run_doctor_reports_errors_on_missing_template_and_invalid_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_profile = tmp_path / "data" / "profile.json"
    bad_profile.parent.mkdir(parents=True, exist_ok=True)
    bad_profile.write_text("{bad json", encoding="utf-8")
    monkeypatch.setattr(
        doctor,
        "provider_catalog",
        lambda: {"available": [], "provider": None, "model": None, "models": {}},
    )

    report = doctor.run_doctor(tmp_path)

    assert report["ok"] is False
    ids = {check["id"]: check["status"] for check in report["checks"]}
    assert ids["providers"] == "warning"
    assert ids["profiles"] == "error"
    assert ids["template"] == "error"


def test_cli_doctor_flag_and_subcommand(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        cli_main,
        "run_doctor",
        lambda: {
            "ok": True,
            "checks": [
                {"id": "python", "label": "Python >= 3.11", "status": "ok", "detail": "OK"}
            ],
            "summary": "Entorno listo.",
        },
    )

    result_file = tmp_path / "doctor.json"
    code_flag = cli_main.main(["--doctor", "--result-json", str(result_file)])
    assert code_flag == 0
    assert json.loads(result_file.read_text(encoding="utf-8"))["ok"] is True

    capsys.readouterr()
    code_sub = cli_main.main(["doctor"])
    assert code_sub == 0
    out = capsys.readouterr().out
    assert "Buildfy Doctor" in out

    monkeypatch.setattr(
        cli_main,
        "run_doctor",
        lambda: {
            "ok": False,
            "checks": [
                {"id": "template", "label": "Plantilla", "status": "error", "detail": "Falta"}
            ],
            "summary": "Error.",
        },
    )
    assert cli_main.main(["doctor"]) == 1
