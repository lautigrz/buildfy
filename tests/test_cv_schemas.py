from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.ats import verify_ats
from src.cv_schemas import (
    parse_sections_arg,
    resolve_schema,
    schemas_as_dicts,
)
from src.feedback import build_feedback
from src.main import build_payload, main
from src.render import render_cv_single_page, typst_available
from src.schema import Profile, Skills, TailoredCV
from src.tailor import (
    ProfileMismatchError,
    build_system_prompt,
    build_user_prompt,
    tailor_cv,
    validate_against_profile,
)


def _retail_profile() -> Profile:
    return Profile.model_validate(
        {
            "default_schema": "general",
            "personal": {
                "name": "Camila Soto",
                "email": "camila.soto@example.com",
                "phone": "+54 11 5555 2211",
                "location": "Buenos Aires, Argentina",
                "linkedin": "https://linkedin.com/in/camilasoto",
                "github": "https://github.com/camilasoto",
                "portfolio": "https://camilasoto.example",
                "availability": "Disponibilidad full-time · Turnos rotativos",
                "availability_en": "Full-time availability · Rotating shifts",
            },
            "summary_base": (
                "Asistente comercial con experiencia en atención al cliente, "
                "manejo de caja, facturación y control de stock en comercios "
                "minoristas. Manejo Excel y sistemas POS. Busco incorporarme a "
                "un equipo de ventas y atención al público."
            ),
            "experience": [
                {
                    "company": "Tienda Norte",
                    "company_en": "North Store",
                    "title": "Vendedora y Cajera",
                    "title_en": "Sales Associate and Cashier",
                    "start": "02/2024",
                    "end": "01/2026",
                    "location": "Buenos Aires, Argentina",
                    "achievements": [
                        {
                            "text": "Atendí a más de 60 clientes diarios en salón y caja, gestionando cobros con POS y efectivo.",
                            "tags": ["Atención al cliente", "POS", "Caja"],
                            "metrics": ["60 clientes diarios"],
                        },
                        {
                            "text": "Controlé el stock de 200 productos en planillas de Excel y coordiné reposición con proveedores.",
                            "tags": ["Excel", "Control de stock", "Proveedores"],
                            "metrics": ["200 productos"],
                        },
                        {
                            "text": "Emití facturas y notas de crédito y mantuve la exhibición y orden del local.",
                            "tags": ["Facturación", "Ventas"],
                            "metrics": [],
                        },
                    ],
                }
            ],
            "projects": [
                {
                    "name": "Sistema Interno",
                    "description": "Proyecto técnico no relevante para comercio.",
                    "technologies": ["Python"],
                    "highlights": ["Automatizó reportes."],
                }
            ],
            "skills": {
                "herramientas_administrativas": [
                    "Excel",
                    "Sistemas POS",
                    "Facturación",
                    "Control de stock",
                ],
                "habilidades_blandas": [
                    "Atención al cliente",
                    "Comunicación clara",
                    "Trabajo en equipo",
                ],
            },
            "education": [
                {
                    "institution": "Instituto Comercial Sur",
                    "degree": "Bachiller en Economía y Administración",
                    "dates": "2018 - 2022",
                    "location": "Buenos Aires, Argentina",
                }
            ],
            "certifications": [
                {
                    "name": "Curso de Excel Intermedio y Gestión Comercial",
                    "issuer": "Centro de Formación Laboral",
                    "date": "2024",
                }
            ],
            "languages": [
                {"name": "Español", "level": "Nativo", "name_en": "Spanish", "level_en": "Native"}
            ],
            "references": [
                {
                    "name": "Martín López",
                    "role": "Encargado de Sucursal",
                    "role_en": "Branch Manager",
                    "company": "Tienda Norte",
                    "company_en": "North Store",
                    "contact": "+54 11 4444 9988",
                }
            ],
        }
    )


def _retail_cv_raw() -> dict:
    return {
        "lang": "es",
        "summary": (
            "Asistente comercial con experiencia en atención al cliente, caja, "
            "facturación, Excel y sistemas POS. Busco incorporarme a un equipo "
            "de ventas y atención al público."
        ),
        "experience": [
            {
                "company": "Tienda Norte",
                "title": "Vendedora y Cajera",
                "start": "02/2024",
                "end": "01/2026",
                "location": "Buenos Aires, Argentina",
                "bullets": [
                    "Atendí a más de 60 clientes diarios en salón y caja operando sistemas POS y cobros en efectivo.",
                    "Controlé el stock de 200 productos con Excel y coordiné la reposición con proveedores.",
                    "Gestioné facturación diaria y orden de exhibición del salón comercial.",
                ],
            }
        ],
        "projects": [],
        "skills": [
            {
                "category": "Herramientas administrativas",
                "items": ["Excel", "Sistemas POS", "Facturación", "Control de stock"],
            },
            {
                "category": "Atención al cliente",
                "items": ["Atención al cliente", "Comunicación clara", "Trabajo en equipo"],
            },
        ],
        "education": [
            {
                "institution": "Instituto Comercial Sur",
                "degree": "Bachiller en Economía y Administración",
                "dates": "2018 - 2022",
                "location": "Buenos Aires, Argentina",
            }
        ],
        "certifications": [
            {
                "name": "Curso de Excel Intermedio y Gestión Comercial",
                "issuer": "Centro de Formación Laboral",
                "date": "2024",
            }
        ],
        "languages": [{"name": "Español", "level": "Nativo"}],
        "references": [
            {
                "name": "Martín López",
                "role": "Encargado de Sucursal",
                "company": "Tienda Norte",
                "contact": "+54 11 4444 9988",
            }
        ],
        "ats_keywords_matched": ["Atención al cliente", "Excel", "POS", "Control de stock"],
        "gaps": ["SAP"],
    }


class _StubProvider:
    name = "stub"

    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def generate(self, **kwargs) -> dict:
        self.calls.append(kwargs)
        return self.responses.pop(0)


def test_resolve_schema_defaults_and_overrides() -> None:
    it_schema = resolve_schema("it")
    assert it_schema.id == "it"
    assert "projects" in it_schema.sections
    assert it_schema.include_tech_links is True
    assert it_schema.include_availability is False

    general_schema = resolve_schema("general")
    assert general_schema.id == "general"
    assert "projects" not in general_schema.sections
    assert "references" in general_schema.sections
    assert general_schema.include_tech_links is False
    assert general_schema.include_availability is True
    assert general_schema.labels_for("es")["certifications"] == "Cursos y capacitaciones"
    assert general_schema.labels_for("en")["skills"] == "Skills & Tools"

    custom = resolve_schema(
        "general",
        parse_sections_arg("education,summary,skills"),
        include_tech_links=True,
    )
    assert custom.sections == ("summary", "skills", "education")
    assert custom.include_tech_links is True

    catalog = schemas_as_dicts()
    assert {item["id"] for item in catalog} == {"it", "general"}

    with pytest.raises(ValueError, match="no soportado"):
        resolve_schema("unknown")
    with pytest.raises(ValueError, match="desconocidas"):
        resolve_schema("general", ["summary", "nonexistent"])
    with pytest.raises(ValueError, match="al menos una sección"):
        parse_sections_arg(" , ")


def test_dynamic_skills_and_optional_sections_validation() -> None:
    skills = Skills.model_validate(
        {"herramientas_administrativas": ["Excel", "Tango"], "soft_skills": ["Ventas"]}
    )
    dumped = skills.model_dump()
    assert dumped["herramientas_administrativas"] == ["Excel", "Tango"]
    assert dumped["soft_skills"] == ["Ventas"]

    with pytest.raises(ValidationError):
        Skills.model_validate({"herramientas_administrativas": "Excel"})

    raw = _retail_cv_raw()
    raw["experience"] = []
    # Sin contexto sigue exigiendo experiencia
    with pytest.raises(ValidationError):
        TailoredCV.model_validate(raw)
    # Con contexto que desactiva experience, es válido
    cv = TailoredCV.model_validate(
        raw,
        context={"enabled_sections": {"summary", "skills", "education"}},
    )
    assert cv.experience == []


def test_tailor_general_schema_strips_disabled_and_validates_references() -> None:
    profile = _retail_profile()
    schema = resolve_schema("general")
    job = (
        "Buscamos vendedor/a para local comercial con experiencia en "
        "Atención al cliente, manejo de caja, POS, Excel y Control de stock. "
        "Deseable conocimiento de SAP."
    )

    assert "General / Primer empleo" in build_system_prompt(schema)
    user_prompt = build_user_prompt(job, profile, lang="es", schema=schema)
    assert "<esquema>" in user_prompt
    assert "Secciones desactivadas (devolver vacías): projects" in user_prompt

    # Primer intento devuelve proyectos pese a estar desactivados; segundo intento los limpia
    with_projects = _retail_cv_raw()
    with_projects["projects"] = [
        {
            "name": "Sistema Interno",
            "description": "Proyecto técnico",
            "technologies": ["Python"],
            "bullets": ["Automatizó reportes."],
        }
    ]
    provider = _StubProvider([with_projects, with_projects])
    cv = tailor_cv(job, profile, lang="es", schema=schema, client=provider)
    assert cv.projects == []
    assert len(cv.references) == 1
    assert len(provider.calls) == 2

    # Referencia inventada es rechazada
    bad_ref = _retail_cv_raw()
    bad_ref["references"] = [
        {"name": "Persona Inventada", "role": "Gerente", "company": "Otra"}
    ]
    cv_bad = TailoredCV.model_validate(bad_ref)
    with pytest.raises(ProfileMismatchError, match="referencia no presente"):
        validate_against_profile(cv_bad, profile, job, schema=schema)


def test_validate_backfills_omitted_project_and_certification_links(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    cv_copy = tailored_cv.model_copy(deep=True)
    cv_copy.projects[0].link = None
    profile_copy = profile.model_copy(deep=True)
    profile_copy.certifications[0].link = "https://verify.example/aws-cert"
    cv_copy.certifications[0].link = None

    validate_against_profile(cv_copy, profile_copy, job_text)

    assert cv_copy.projects[0].link == profile_copy.projects[0].link
    assert cv_copy.certifications[0].link == "https://verify.example/aws-cert"


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_render_and_ats_general_schema(tmp_path: Path, template_path: Path) -> None:
    profile = _retail_profile()
    schema = resolve_schema("general")
    job = (
        "Buscamos vendedor/a con experiencia en Atención al cliente, POS, "
        "Excel y Control de stock. Deseable SAP."
    )
    cv = TailoredCV.model_validate(_retail_cv_raw())
    payload = build_payload(profile, cv, schema=schema)
    out_pdf = tmp_path / "general.pdf"

    fit = render_cv_single_page(payload, out_pdf, template_path)
    assert fit.page_count == 1

    report = verify_ats(
        out_pdf,
        profile.personal,
        cv,
        profile=profile,
        job_description=job,
        schema=schema,
    )
    assert report.passed, report.summary()
    component_names = {c.name for c in report.components}
    assert "Habilidades y herramientas" in component_names

    feedback = build_feedback(profile, cv, job, schema=schema)
    assert feedback["projects"] == []
    assert feedback["omitted_projects"] == []


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_cli_general_schema_and_sections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, template_path: Path
) -> None:
    profile = _retail_profile()
    profile_file = tmp_path / "retail.json"
    profile_file.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
    job_file = tmp_path / "job.txt"
    job_file.write_text(
        "Buscamos vendedor/a con Atención al cliente, POS, Excel y Control de stock.",
        encoding="utf-8",
    )
    out_pdf = tmp_path / "out.pdf"
    result_json = tmp_path / "result.json"

    captured: dict = {}

    def fake_tailor_cv(job_description, loaded_profile, **kwargs):
        captured.update(kwargs)
        raw = _retail_cv_raw()
        raw["certifications"] = []
        raw["languages"] = []
        raw["references"] = []
        return TailoredCV.model_validate(
            raw,
            context={"enabled_sections": set(kwargs["schema"].sections)},
        )

    monkeypatch.setattr("src.main.tailor_cv", fake_tailor_cv)

    code = main(
        [
            "--job",
            str(job_file),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_file),
            "--template",
            str(template_path),
            "--schema",
            "general",
            "--sections",
            "summary,experience,skills,education",
            "--no-tech-links",
            "--result-json",
            str(result_json),
        ]
    )

    assert code == 0
    assert captured["schema"].id == "general"
    assert captured["schema"].sections == ("summary", "experience", "skills", "education")
    assert captured["schema"].include_tech_links is False

    result = json.loads(result_json.read_text(encoding="utf-8"))
    assert result["schema"]["id"] == "general"
    assert result["schema"]["sections"] == ["summary", "experience", "skills", "education"]
    assert result["ats_passed"] is True
