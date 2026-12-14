from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from src.main import main as cli_main
from src.profile_normalizer import normalize_profile
from src.profile_upgrade import main as upgrade_main
from src.profile_upgrade import upgrade_profile_file
from src.schema import Profile

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_V1 = ROOT / "tests" / "fixtures" / "profile.json"
EXAMPLE_V2 = ROOT / "data" / "profile.example.json"


def test_upgrade_profile_file_returns_none_without_target() -> None:
    upgraded, written = upgrade_profile_file(FIXTURE_V1)

    assert written is None
    assert upgraded.schema_version == 2
    assert upgraded.skill_entries


def test_upgrade_profile_file_rejects_out_and_in_place_together(tmp_path: Path) -> None:
    out_path = tmp_path / "out.json"
    with pytest.raises(ValueError, match="output_path"):
        upgrade_profile_file(FIXTURE_V1, out_path, in_place=True)


def test_upgrade_cli_out_creates_valid_v2_with_proven_and_unspecified(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out_path = tmp_path / "nested" / "profile.v2.json"

    exit_code = upgrade_main([str(FIXTURE_V1), "--out", str(out_path)])

    assert exit_code == 0
    assert out_path.is_file()
    raw_out = out_path.read_text(encoding="utf-8")
    assert raw_out.endswith("\n")

    upgraded = Profile.model_validate_json(raw_out)
    assert upgraded.schema_version == 2
    by_name = {skill.name: skill for skill in upgraded.skill_entries}
    assert by_name["Python"].proficiency == "proven"
    assert by_name["Python"].evidence_ids
    assert by_name["Django"].proficiency == "unspecified"
    assert by_name["Django"].evidence_ids == []

    captured = capsys.readouterr()
    assert "Perfil migrado a v2" in captured.out
    assert str(out_path) in captured.out
    assert "proven:" in captured.out
    assert "unspecified:" in captured.out
    assert captured.err == ""


def test_upgrade_cli_in_place_and_idempotency(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    target = tmp_path / "profile.json"
    shutil.copyfile(FIXTURE_V1, target)

    first_code = upgrade_main([str(target), "--in-place"])
    assert first_code == 0
    first_text = target.read_text(encoding="utf-8")
    first_profile = Profile.model_validate_json(first_text)
    first_ids = [
        *[exp.id for exp in first_profile.experience],
        *[skill.id for skill in first_profile.skill_entries],
        *[proj.id for proj in first_profile.projects],
    ]
    assert all(first_ids)
    capsys.readouterr()

    second_code = upgrade_main([str(target), "--in-place"])
    assert second_code == 0
    second_text = target.read_text(encoding="utf-8")
    second_profile = Profile.model_validate_json(second_text)

    assert second_text == first_text
    assert second_profile == first_profile
    second_ids = [
        *[exp.id for exp in second_profile.experience],
        *[skill.id for skill in second_profile.skill_entries],
        *[proj.id for proj in second_profile.projects],
    ]
    assert second_ids == first_ids


def test_upgrade_cli_stdout_prints_json_and_summary_on_stderr(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = upgrade_main([str(FIXTURE_V1)])

    assert exit_code == 0
    captured = capsys.readouterr()
    parsed = Profile.model_validate_json(captured.out)
    assert parsed.schema_version == 2
    assert "Perfil migrado a v2" in captured.err
    assert "proven:" in captured.err
    assert "unspecified:" in captured.err


def test_upgrade_cli_check_mode_v1_vs_v2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    v1_copy = tmp_path / "v1.json"
    shutil.copyfile(FIXTURE_V1, v1_copy)
    before_bytes = v1_copy.read_bytes()

    code_v1 = upgrade_main([str(v1_copy), "--check"])
    assert code_v1 == 1
    assert v1_copy.read_bytes() == before_bytes
    assert "requiere migración a v2" in capsys.readouterr().out

    v2_copy = tmp_path / "v2.json"
    assert upgrade_main([str(v1_copy), "--out", str(v2_copy)]) == 0
    capsys.readouterr()

    code_v2 = upgrade_main([str(v2_copy), "--check"])
    assert code_v2 == 0
    assert "Perfil v2 al día" in capsys.readouterr().out


def test_upgrade_cli_missing_file_and_invalid_json_return_one(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing_code = upgrade_main([str(tmp_path / "missing.json")])
    assert missing_code == 1
    assert "Error al migrar perfil" in capsys.readouterr().err

    broken_file = tmp_path / "broken.json"
    broken_file.write_text("{not valid json", encoding="utf-8")
    broken_code = upgrade_main([str(broken_file)])
    assert broken_code == 1
    assert "Error al migrar perfil" in capsys.readouterr().err

    invalid_schema = tmp_path / "invalid_schema.json"
    invalid_schema.write_text(json.dumps({"personal": {"name": "Solo"}}), encoding="utf-8")
    invalid_code = upgrade_main([str(invalid_schema)])
    assert invalid_code == 1
    assert "Error al migrar perfil" in capsys.readouterr().err


def test_main_dispatches_profile_upgrade(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    out_path = tmp_path / "dispatched.v2.json"

    code = cli_main(["profile-upgrade", str(FIXTURE_V1), "--out", str(out_path)])

    assert code == 0
    assert out_path.is_file()
    loaded = Profile.model_validate_json(out_path.read_text(encoding="utf-8"))
    assert loaded.schema_version == 2
    assert "Perfil migrado a v2" in capsys.readouterr().out


def test_example_v2_profile_is_valid_and_evidence_resolves_cleanly(
    capsys: pytest.CaptureFixture[str],
) -> None:
    raw_text = EXAMPLE_V2.read_text(encoding="utf-8")
    profile = Profile.model_validate_json(raw_text)

    assert profile.schema_version == 2
    assert profile.experience
    assert any(exp.responsibilities for exp in profile.experience)
    assert any(exp.achievements for exp in profile.experience)
    assert profile.skill_entries

    normalized = normalize_profile(profile)
    assert normalized.profile == profile

    proficiencies = {skill.proficiency for skill in profile.skill_entries}
    assert {"proven", "basic", "unspecified"} <= proficiencies

    for skill in profile.skill_entries:
        resolved = normalized.evidence_for_skill(skill.id or "")
        assert len(resolved) == len(skill.evidence_ids)
        if skill.proficiency == "proven":
            assert skill.evidence_ids

    assert cli_main(["profile-upgrade", str(EXAMPLE_V2), "--check"]) == 0
    assert "Perfil v2 al día" in capsys.readouterr().out
