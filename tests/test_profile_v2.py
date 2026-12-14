from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.profile_normalizer import (
    NormalizedProfile,
    SourceItem,
    normalize_profile,
    upgrade_profile_to_v2,
)
from src.schema import (
    Achievement,
    Certification,
    Education,
    Experience,
    Language,
    Personal,
    Profile,
    Project,
    Reference,
    Responsibility,
    SkillEntry,
    Skills,
)

ROOT = Path(__file__).resolve().parents[1]


def _minimal_personal() -> Personal:
    return Personal(name="Ada Lovelace", email="ada@example.com")


def test_v1_fixture_backwards_compatible_and_normalizes(profile: Profile) -> None:
    assert profile.schema_version == 1
    assert profile.skill_entries == []
    assert all(exp.id is None for exp in profile.experience)
    assert all(exp.responsibilities == [] for exp in profile.experience)

    normalized = normalize_profile(profile)

    assert isinstance(normalized, NormalizedProfile)
    assert normalized.profile.schema_version == 2
    assert profile.schema_version == 1  # input was not mutated
    assert profile.skill_entries == []
    assert all(exp.id is None for exp in profile.experience)

    assert all(exp.id and exp.id.startswith("exp_") for exp in normalized.profile.experience)
    for exp in normalized.profile.experience:
        assert all(ach.id and ach.id.startswith("ach_") for ach in exp.achievements)
    assert all(proj.id and proj.id.startswith("proj_") for proj in normalized.profile.projects)
    assert all(edu.id and edu.id.startswith("edu_") for edu in normalized.profile.education)
    assert all(cert.id and cert.id.startswith("cert_") for cert in normalized.profile.certifications)
    assert all(lang.id and lang.id.startswith("lang_") for lang in normalized.profile.languages)

    skill_names = {s.name for s in normalized.profile.skill_entries}
    assert {"Python", "SQL", "JavaScript", "FastAPI", "Django", "AWS", "PostgreSQL"} <= skill_names
    assert all(s.id and s.id.startswith("skill_") for s in normalized.profile.skill_entries)
    assert all(s.proficiency == "unspecified" for s in normalized.profile.skill_entries)


def test_data_profile_example_if_present_loads_and_normalizes() -> None:
    example_path = ROOT / "data" / "profile.example.json"
    if not example_path.exists():
        pytest.skip("data/profile.example.json not present")

    loaded = Profile.model_validate_json(example_path.read_text(encoding="utf-8"))
    assert loaded.schema_version == 2
    assert loaded.skill_entries
    normalized = normalize_profile(loaded)
    assert normalized.profile == loaded
    assert upgrade_profile_to_v2(loaded) == loaded


def test_v2_profile_with_explicit_ids_and_evidence_roundtrips() -> None:
    v2 = Profile(
        schema_version=2,
        personal=_minimal_personal(),
        summary_base="Platform engineer focused on distributed systems.",
        experience=[
            Experience(
                id="exp_acme",
                company="Acme",
                title="Staff Engineer",
                start="2021-01",
                achievements=[
                    Achievement(
                        id="ach_k8s",
                        text="Migrated 40 services to Kubernetes.",
                        tags=["Kubernetes", "AWS"],
                        metrics=["40 services"],
                    )
                ],
                responsibilities=[
                    Responsibility(
                        id="resp_oncall",
                        text="Led production incident response and SLO reviews.",
                        tags=["SRE", "Observability"],
                    )
                ],
            )
        ],
        projects=[
            Project(
                id="proj_mesh",
                name="MeshCtl",
                description="Service mesh CLI in Go.",
                technologies=["Go", "gRPC"],
                highlights=["Zero-downtime rollouts"],
            )
        ],
        skill_entries=[
            SkillEntry(
                id="skill_k8s",
                name="Kubernetes",
                category="cloud",
                concept="container-orchestration",
                synonyms=["K8s"],
                proficiency="proven",
                evidence_ids=["ach_k8s"],
            ),
            SkillEntry(
                id="skill_sre",
                name="SRE",
                category="practices",
                proficiency="basic",
                evidence_ids=["resp_oncall", "exp_acme"],
            ),
        ],
        education=[Education(id="edu_mit", institution="MIT", degree="BSc CS")],
        certifications=[Certification(id="cert_cka", name="CKA", issuer="CNCF")],
        languages=[Language(id="lang_en", name="English", level="C2")],
        references=[Reference(id="ref_1", name="Grace Hopper", role="VP Eng")],
    )

    reloaded = Profile.model_validate_json(v2.model_dump_json())
    assert reloaded == v2

    normalized = normalize_profile(v2)
    assert normalized.get("exp_acme") is not None
    resp_item = normalized.get("resp_oncall")
    assert isinstance(resp_item, SourceItem)
    assert resp_item.kind == "responsibility"
    assert resp_item.parent_id == "exp_acme"
    assert resp_item.summary == resp_item.text

    ev = normalized.evidence_for_skill("skill_k8s")
    assert [item.id for item in ev] == ["ach_k8s"]
    assert normalized.evidence_for_skill("missing_skill") == []


def test_duplicate_ids_raise_validation_error() -> None:
    with pytest.raises(ValidationError, match="id duplicado 'dup_1'"):
        Profile(
            schema_version=2,
            personal=_minimal_personal(),
            summary_base="Engineer",
            experience=[
                Experience(
                    id="dup_1",
                    company="A",
                    title="Eng",
                    start="2020-01",
                    achievements=[Achievement(id="ach_1", text="Did work")],
                ),
                Experience(
                    id="exp_2",
                    company="B",
                    title="Eng",
                    start="2021-01",
                    responsibilities=[Responsibility(id="dup_1", text="Owned API")],
                ),
            ],
        )

    with pytest.raises(ValidationError, match="id duplicado 'shared_id'"):
        Profile(
            schema_version=2,
            personal=_minimal_personal(),
            summary_base="Engineer",
            projects=[Project(id="shared_id", name="P1", description="Desc")],
            skill_entries=[SkillEntry(id="shared_id", name="Python")],
        )


def test_invalid_or_non_evidence_ids_raise_validation_error() -> None:
    with pytest.raises(ValidationError, match="evidence_id inexistente 'ach_missing'"):
        Profile(
            schema_version=2,
            personal=_minimal_personal(),
            summary_base="Engineer",
            skill_entries=[
                SkillEntry(
                    id="skill_py",
                    name="Python",
                    proficiency="proven",
                    evidence_ids=["ach_missing"],
                )
            ],
        )

    # A skill_entry ID is not an evidence-bearing entity ID
    with pytest.raises(ValidationError, match="evidence_id inexistente 'skill_a'"):
        Profile(
            schema_version=2,
            personal=_minimal_personal(),
            summary_base="Engineer",
            skill_entries=[
                SkillEntry(id="skill_a", name="Python"),
                SkillEntry(id="skill_b", name="FastAPI", evidence_ids=["skill_a"]),
            ],
        )


def test_empty_string_ids_are_ignored_for_duplicates_and_replaced_on_normalize() -> None:
    p = Profile(
        personal=_minimal_personal(),
        summary_base="Engineer",
        experience=[
            Experience(id="", company="A", title="Dev", start="2020-01"),
            Experience(id="   ", company="B", title="Dev", start="2021-01"),
        ],
    )
    normalized = normalize_profile(p)
    ids = [exp.id for exp in normalized.profile.experience]
    assert all(eid and eid.startswith("exp_") for eid in ids)
    assert len(set(ids)) == 2


def test_normalize_profile_idempotency_and_skill_dedup() -> None:
    p = Profile(
        personal=_minimal_personal(),
        summary_base="Engineer",
        skills=Skills(
            languages=["Python", "python", "Go"],
            databases=["Postgres"],
            methodology=["Scrum", "Kanban"],
        ),
        skill_entries=[
            SkillEntry(
                id="skill_custom_pg",
                name="PostgreSQL",
                category="databases",
                concept="relational-db",
                synonyms=["Postgres"],
                proficiency="basic",
            )
        ],
        experience=[
            Experience(
                company="Corp",
                title="Dev",
                start="2022-01",
                responsibilities=[Responsibility(text="Maintain services", tags=["Go"])],
            )
        ],
        references=[Reference(name="Jane Doe", role="CTO")],
    )

    first = normalize_profile(p)
    second = normalize_profile(first.profile)
    repeat_on_input = normalize_profile(p)

    assert second == first
    assert repeat_on_input == first

    names = [s.name for s in first.profile.skill_entries]
    # "Postgres" was already covered by PostgreSQL's synonym; "python" deduped case-insensitively
    assert names == ["PostgreSQL", "Python", "Go", "Scrum", "Kanban"]
    scrum = next(s for s in first.profile.skill_entries if s.name == "Scrum")
    assert scrum.category == "methodology"
    assert scrum.proficiency == "unspecified"

    assert len(first.items_by_kind("responsibility")) == 1
    assert len(first.items_by_kind("reference")) == 1
    assert [s.name for s in first.find_skills("postgres")] == ["PostgreSQL"]
    assert [s.name for s in first.find_skills("relational-db")] == ["PostgreSQL"]
    assert [s.name for s in first.find_skills("methodology")] == ["Scrum", "Kanban"]
    assert first.find_skills("   ") == []


def test_upgrade_profile_to_v2_infers_evidence_and_avoids_false_positives(
    profile: Profile,
) -> None:
    upgraded = upgrade_profile_to_v2(profile)
    assert upgraded.schema_version == 2
    assert Profile.model_validate(upgraded.model_dump()) == upgraded

    by_name = {s.name: s for s in upgraded.skill_entries}
    # Present in experience/projects/certifications
    assert by_name["Python"].proficiency == "proven"
    assert len(by_name["Python"].evidence_ids) == 4  # 3 achievements + 1 project
    assert by_name["AWS"].proficiency == "proven"
    assert len(by_name["AWS"].evidence_ids) == 3  # 2 achievements + 1 cert
    assert by_name["FastAPI"].proficiency == "proven"
    assert by_name["SQL"].proficiency == "proven"

    # Present only in flat skills, not backed by any evidence
    assert by_name["Django"].proficiency == "unspecified"
    assert by_name["Django"].evidence_ids == []
    assert by_name["CI/CD"].proficiency == "unspecified"
    assert by_name["GitHub Actions"].proficiency == "unspecified"


def test_upgrade_profile_to_v2_token_matching_and_proficiency_rules() -> None:
    p = Profile(
        personal=_minimal_personal(),
        summary_base="Systems engineer",
        skills=Skills(
            languages=["C", "C++", "C#", "Go", "R", "SQL"],
            frameworks=[".NET", "Node.js"],
        ),
        skill_entries=[
            SkillEntry(
                name="Kubernetes",
                category="cloud",
                synonyms=["K8s"],
                proficiency="unspecified",
            ),
            SkillEntry(
                name="Docker",
                category="cloud",
                proficiency="basic",
            ),
        ],
        experience=[
            Experience(
                id="exp_sys",
                company="SysCo",
                title="Go Backend Engineer",
                start="2020-01",
                achievements=[
                    Achievement(
                        id="ach_false_c_go",
                        text="Used MongoDB, Django, React, Objective-C, C++, and C# for CI/CD.",
                    ),
                    Achievement(
                        id="ach_true_c_dotnet",
                        text="Wrote low-level drivers in C and services in .NET, Node.js, and Docker.",
                    ),
                ],
                responsibilities=[
                    Responsibility(
                        id="resp_k8s",
                        text="Operated K8s clusters and PostgreSQL.",
                    )
                ],
            )
        ],
        projects=[
            Project(
                id="proj_sql",
                name="Analytics",
                description="Built SQL queries over MySQL.",
                technologies=["SQL"],
                highlights=["Fast reporting"],
            )
        ],
        certifications=[
            Certification(id="cert_r", name="R Programming Certificate", issuer="Coursera")
        ],
    )

    upgraded = upgrade_profile_to_v2(p)
    by_name = {s.name: s for s in upgraded.skill_entries}

    # "C" must ONLY match ach_true_c_dotnet ("in C"), NOT Objective-C, C++, C#, React, CI/CD
    assert by_name["C"].evidence_ids == ["ach_true_c_dotnet"]
    assert by_name["C"].proficiency == "proven"

    # "C++" and "C#" match ach_false_c_go
    assert by_name["C++"].evidence_ids == ["ach_false_c_go"]
    assert by_name["C#"].evidence_ids == ["ach_false_c_go"]

    # "Go" must ONLY match exp_sys ("Go Backend Engineer"), NOT MongoDB or Django
    assert by_name["Go"].evidence_ids == ["exp_sys"]
    assert by_name["Go"].proficiency == "proven"

    # "R" matches cert_r ("R Programming Certificate"), NOT React
    assert by_name["R"].evidence_ids == ["cert_r"]

    # "SQL" matches proj_sql ("SQL"), NOT resp_k8s ("PostgreSQL")
    assert by_name["SQL"].evidence_ids == ["proj_sql"]

    # Punctuation-heavy names
    assert by_name[".NET"].evidence_ids == ["ach_true_c_dotnet"]
    assert by_name["Node.js"].evidence_ids == ["ach_true_c_dotnet"]

    # Synonym match upgrades unspecified -> proven
    assert by_name["Kubernetes"].evidence_ids == ["resp_k8s"]
    assert by_name["Kubernetes"].proficiency == "proven"

    # Existing "basic" proficiency is preserved even when evidence is inferred
    assert by_name["Docker"].evidence_ids == ["ach_true_c_dotnet"]
    assert by_name["Docker"].proficiency == "basic"

    # Idempotency of upgrade_profile_to_v2
    assert upgrade_profile_to_v2(upgraded) == upgraded
