from __future__ import annotations

from pathlib import Path

from src.samples import list_samples, load_sample_text, samples_as_dicts


def test_list_and_load_repository_samples() -> None:
    samples = list_samples()
    ids = {sample.id for sample in samples}

    assert {
        "it-alto-encaje",
        "it-encaje-medio",
        "it-bajo-encaje",
        "general-alto-encaje",
        "general-bajo-encaje",
        "general-muy-bajo-encaje",
        "ejemplo",
    }.issubset(ids)

    for sample in samples:
        text = load_sample_text(sample.id)
        assert len(text.strip()) >= 80

    assert load_sample_text(None) == load_sample_text("ejemplo")
    assert load_sample_text("no-existe") == ""
    assert len(samples_as_dicts()) == len(samples)


def test_list_samples_discovers_custom_txt(tmp_path: Path) -> None:
    jobs_dir = tmp_path / "jobs"
    jobs_dir.mkdir()
    (jobs_dir / "mi-puesto.txt").write_text("Descripción de prueba " * 10, encoding="utf-8")

    samples = list_samples(tmp_path)
    assert len(samples) == 1
    assert samples[0].id == "mi-puesto"
    assert "Descripción de prueba" in load_sample_text("mi-puesto", tmp_path)
