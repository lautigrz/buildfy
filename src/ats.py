"""Verificación automática de que el PDF generado sea legible por un ATS."""

from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from src.cv_schemas import SECTION_KEYS, ResolvedSchema
from src.feedback import build_feedback
from src.schema import Personal, Profile, TailoredCV

SECTION_TITLES: dict[str, dict[str, str]] = {
    "es": {
        "summary": "Resumen",
        "experience": "Experiencia",
        "projects": "Proyectos",
        "skills": "Habilidades",
        "education": "Educación",
        "certifications": "Certificaciones",
        "languages": "Idiomas",
        "references": "Referencias",
    },
    "en": {
        "summary": "Summary",
        "experience": "Experience",
        "projects": "Projects",
        "skills": "Skills",
        "education": "Education",
        "certifications": "Certifications",
        "languages": "Languages",
        "references": "References",
    },
}


class AtsError(RuntimeError):
    """No se pudo leer o verificar el PDF."""


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str = ""


CHECK_WEIGHTS = {
    "Texto extraíble": 10,
    "Longitud": 10,
    "Datos de contacto": 15,
    "Orden de secciones": 15,
    "Keywords del puesto": 50,
}


def _check_weight(name: str) -> int:
    for prefix, weight in CHECK_WEIGHTS.items():
        if name.startswith(prefix):
            return weight
    return 0


@dataclass(frozen=True)
class ScoreComponent:
    name: str
    weight: int
    ratio: float
    detail: str = ""

    @property
    def points(self) -> float:
        return self.weight * max(0.0, min(1.0, self.ratio))


@dataclass
class AtsReport:
    checks: list[Check]
    matched_keywords: list[str]
    missing_keywords: list[str]
    components: list[ScoreComponent] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def score(self) -> int:
        """Score aproximado 0-100 con requisitos, hechos y cobertura."""
        if not self.components:
            total = 0.0
            for check in self.checks:
                weight = _check_weight(check.name)
                if check.name.startswith("Keywords"):
                    found = len(self.matched_keywords)
                    missing = len(self.missing_keywords)
                    if found + missing:
                        total += weight * found / (found + missing)
                elif check.passed:
                    total += weight
            return round(total)

        total = round(sum(component.points for component in self.components))
        if self.gaps and total >= 100:
            return 99
        return max(0, min(100, total))

    def summary(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        lines = [
            f"Verificación ATS: {status}",
            f"Score ATS aproximado: {self.score}/100",
        ]
        for check in self.checks:
            mark = "OK" if check.passed else "FALLA"
            suffix = f" — {check.detail}" if check.detail else ""
            lines.append(f"  [{mark}] {check.name}{suffix}")
        if self.missing_keywords:
            lines.append(
                "  Keywords ausentes: " + ", ".join(self.missing_keywords)
            )
        return "\n".join(lines)


def _normalize(text: str) -> str:
    text = text.replace("\u00ad", "").replace("-\n", "")
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def _contact_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _normalize(text))


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _contains_term(container: str, term: str) -> bool:
    if not term:
        return False
    pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
    return re.search(pattern, container) is not None


def _read_with_pypdf(pdf_path: Path) -> PdfReader:
    try:
        return PdfReader(str(pdf_path))
    except (PyPdfError, OSError) as exc:
        raise AtsError(f"No se pudo leer el PDF: {exc}") from exc


def extract_text(pdf_path: Path) -> str:
    """Extrae texto con pdftotext si existe y, si no, con pypdf."""
    pdf_path = Path(pdf_path)
    executable = shutil.which("pdftotext")
    if executable is not None:
        try:
            process = subprocess.run(
                [executable, str(pdf_path), "-"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if process.returncode == 0 and process.stdout.strip():
                return process.stdout
        except OSError:
            pass

    reader = _read_with_pypdf(pdf_path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def count_pages(pdf_path: Path) -> int:
    return len(_read_with_pypdf(Path(pdf_path)).pages)


def _check_contact(
    text: str,
    personal: Personal,
    *,
    lang: str = "es",
    schema: ResolvedSchema | None = None,
) -> Check:
    normalized = _normalize(text)
    digits = _digits(normalized)
    urls = _contact_key(text)
    missing: list[str] = []

    include_tech_links = True if schema is None else schema.include_tech_links
    include_availability = False if schema is None else schema.include_availability

    fields: list[tuple[str, str | None, str]] = [
        ("nombre", personal.name, "text"),
        ("email", personal.email, "text"),
        ("teléfono", personal.phone, "digits"),
        ("ubicación", personal.location, "text"),
        ("LinkedIn", personal.linkedin, "url"),
    ]
    if include_tech_links:
        fields.append(("GitHub", personal.github, "url"))
        fields.append(("portfolio", personal.portfolio, "url"))
    if include_availability:
        availability = (
            personal.availability_en
            if lang == "en" and personal.availability_en
            else personal.availability
        )
        fields.append(("disponibilidad", availability, "text"))

    for label, value, kind in fields:
        if value is None or not str(value).strip():
            continue
        if kind == "digits":
            found = _digits(value) in digits
        elif kind == "url":
            found = (
                _normalize(label) in normalized
                or _contact_key(value) in urls
            )
        else:
            found = _normalize(value) in normalized
        if not found:
            missing.append(label)

    if missing:
        return Check("Datos de contacto", False, "faltan: " + ", ".join(missing))
    return Check("Datos de contacto", True)


def _present_sections(
    cv: TailoredCV,
    schema: ResolvedSchema | None = None,
) -> list[str]:
    ordered = schema.sections if schema is not None else SECTION_KEYS
    keys: list[str] = []
    for key in ordered:
        if key == "summary":
            if cv.summary.strip():
                keys.append(key)
        elif getattr(cv, key):
            keys.append(key)
    return keys


def _check_sections(
    text: str,
    cv: TailoredCV,
    schema: ResolvedSchema | None = None,
) -> Check:
    lines = [_normalize(line) for line in text.splitlines() if line.strip()]
    titles = schema.labels_for(cv.lang) if schema is not None else SECTION_TITLES[cv.lang]
    cursor = 0
    missing: list[str] = []

    for key in _present_sections(cv, schema):
        title = titles[key]
        needle = _normalize(title)
        for index in range(cursor, len(lines)):
            if lines[index] == needle:
                cursor = index + 1
                break
        else:
            missing.append(title)

    if missing:
        return Check(
            "Orden de secciones",
            False,
            "ausentes o fuera de orden: " + ", ".join(missing),
        )
    return Check("Orden de secciones", True)


def _check_keywords(text: str, keywords: list[str]) -> tuple[Check, list[str], list[str]]:
    normalized = _normalize(text)
    matched: list[str] = []
    missing: list[str] = []

    for keyword in keywords:
        needle = _normalize(keyword)
        if _contains_term(normalized, needle):
            matched.append(keyword)
        else:
            missing.append(keyword)

    if not keywords:
        return Check("Keywords del puesto", False, "el CV no reportó keywords"), matched, missing
    if missing:
        return (
            Check("Keywords del puesto", False, "ausentes: " + ", ".join(missing)),
            matched,
            missing,
        )
    return Check("Keywords del puesto", True), matched, missing


STRUCTURE_WEIGHTS = {
    "Texto extraíble": 5,
    "Longitud": 5,
    "Datos de contacto": 5,
    "Orden de secciones": 5,
}

LANGUAGE_ALIASES = {
    "english": ("english", "inglés", "ingles"),
    "spanish": ("spanish", "español", "espanol", "castellano"),
    "portuguese": ("portuguese", "portugués", "portugues"),
    "french": ("french", "francés", "frances"),
    "german": ("german", "alemán", "aleman"),
    "italian": ("italian", "italiano"),
    "japanese": ("japanese", "japonés", "japones"),
    "chinese": ("chinese", "chino", "mandarín", "mandarin"),
}


def _ratio(part: int, total: int) -> float:
    return part / total if total else 0.0


def _cv_text(cv: TailoredCV) -> str:
    parts: list[str] = [cv.summary]
    for role in cv.experience:
        parts.extend([role.company, role.title, *role.bullets])
    for project in cv.projects:
        parts.extend(
            [
                project.name,
                project.description or "",
                *project.technologies,
                *project.bullets,
            ]
        )
    for group in cv.skills:
        parts.extend(group.items)
    for item in cv.education:
        parts.extend([item.institution, item.degree, item.details or ""])
    for item in cv.certifications:
        parts.extend([item.name, item.issuer or ""])
    for item in cv.languages:
        parts.extend([item.name, item.level])
    return _normalize(" ".join(parts))


def _facts_component(cv: TailoredCV) -> ScoreComponent:
    bullets = [
        *[bullet for role in cv.experience for bullet in role.bullets],
        *[bullet for project in cv.projects for bullet in project.bullets],
    ]
    quantified = [bullet for bullet in bullets if re.search(r"\d", bullet)]
    if not bullets:
        return ScoreComponent(
            "Hechos y métricas",
            15,
            0.0,
            "sin bullets de experiencia o proyectos",
        )
    return ScoreComponent(
        "Hechos y métricas",
        15,
        _ratio(len(quantified), len(bullets)),
        f"{len(quantified)}/{len(bullets)} bullets con datos verificables",
    )


def _experience_component(
    cv: TailoredCV,
    feedback: dict[str, object],
    has_job: bool,
) -> ScoreComponent:
    experiences = feedback.get("experiences") or []
    if not cv.experience:
        return ScoreComponent("Experiencia relevante", 10, 0.0, "sin puestos")
    if not isinstance(experiences, list) or not experiences:
        ratio = 1.0 if not has_job else 0.0
        return ScoreComponent(
            "Experiencia relevante",
            10,
            ratio,
            "no hay datos para comparar con el puesto",
        )
    relevant = sum(
        1
        for item in experiences
        if isinstance(item, dict) and item.get("matched_terms")
    )
    if not has_job:
        ratio = 1.0
    else:
        ratio = _ratio(relevant, len(experiences))
    return ScoreComponent(
        "Experiencia relevante",
        10,
        ratio,
        f"{relevant}/{len(experiences)} puestos alineados con el puesto",
    )


def _technology_component(
    cv: TailoredCV,
    feedback: dict[str, object],
    has_job: bool,
    schema: ResolvedSchema | None = None,
) -> ScoreComponent:
    is_general = schema is not None and schema.id != "it"
    component_name = (
        "Habilidades y herramientas" if is_general else "Tecnologías y herramientas"
    )
    technologies = feedback.get("technologies") or []
    if isinstance(technologies, list) and technologies:
        covered = sum(
            1
            for item in technologies
            if isinstance(item, dict) and item.get("status") == "covered"
        )
        noun = "habilidades/herramientas" if is_general else "tecnologías"
        return ScoreComponent(
            component_name,
            10,
            _ratio(covered, len(technologies)),
            f"{covered}/{len(technologies)} {noun} del puesto presentes",
        )
    has_content = bool(cv.skills or cv.projects)
    ratio = 1.0 if (has_content and not has_job) else 0.0
    noun = "habilidades" if is_general else "tecnologías"
    detail = (
        f"el puesto no menciona {noun} del perfil"
        if not has_job
        else f"sin {noun} del perfil mencionadas en el puesto"
    )
    return ScoreComponent(component_name, 10, ratio, detail)


def _language_component(cv: TailoredCV, normalized_job: str) -> ScoreComponent:
    job_languages = [
        canonical
        for canonical, aliases in LANGUAGE_ALIASES.items()
        if any(_contains_term(normalized_job, _normalize(alias)) for alias in aliases)
    ]
    cv_languages = _normalize(
        " ".join(f"{item.name} {item.level}" for item in cv.languages)
    )
    if job_languages:
        covered = sum(
            1
            for language in job_languages
            if any(
                _contains_term(cv_languages, _normalize(alias))
                for alias in LANGUAGE_ALIASES[language]
            )
        )
        return ScoreComponent(
            "Idiomas",
            5,
            _ratio(covered, len(job_languages)),
            f"{covered}/{len(job_languages)} idiomas pedidos presentes",
        )
    return ScoreComponent(
        "Idiomas",
        5,
        1.0 if cv.languages else 0.0,
        "el puesto no especifica idiomas" if cv.languages else "sin idiomas en el CV",
    )


def _score_components(
    checks: list[Check],
    matched: list[str],
    missing: list[str],
    cv: TailoredCV,
    profile: Profile | None,
    job_description: str,
    schema: ResolvedSchema | None = None,
) -> list[ScoreComponent]:
    normalized_job = _normalize(job_description)
    has_job = bool(normalized_job)
    feedback = (
        build_feedback(profile, cv, job_description, schema=schema)
        if profile is not None
        else {}
    )

    components: list[ScoreComponent] = []
    for check in checks:
        for prefix, weight in STRUCTURE_WEIGHTS.items():
            if check.name.startswith(prefix):
                components.append(
                    ScoreComponent(
                        check.name,
                        weight,
                        1.0 if check.passed else 0.0,
                        check.detail,
                    )
                )
                break

    keyword_ratio = _ratio(len(matched), len(matched) + len(missing))
    components.append(
        ScoreComponent(
            "Keywords del puesto",
            20,
            keyword_ratio,
            f"{len(matched)} cubiertas, {len(missing)} ausentes",
        )
    )

    gap_count = len(cv.gaps)
    requirement_ratio = _ratio(len(matched), len(matched) + gap_count)
    components.append(
        ScoreComponent(
            "Requisitos del puesto",
            20,
            requirement_ratio,
            f"{len(matched)} cubiertos, {gap_count} faltantes",
        )
    )
    components.append(_facts_component(cv))
    components.append(_experience_component(cv, feedback, has_job))
    components.append(_technology_component(cv, feedback, has_job, schema=schema))
    components.append(_language_component(cv, normalized_job))
    return components


def verify_ats(
    pdf_path: Path,
    personal: Personal,
    cv: TailoredCV,
    *,
    profile: Profile | None = None,
    job_description: str = "",
    schema: ResolvedSchema | None = None,
) -> AtsReport:
    """Verifica extracción, contacto, secciones, longitud y contenido."""
    text = extract_text(pdf_path)
    normalized = _normalize(text)
    pages = count_pages(pdf_path)

    usable = len(normalized) >= 50
    checks = [
        Check(
            "Texto extraíble",
            usable,
            "" if usable else "el PDF no contiene texto suficiente",
        ),
        Check(
            "Longitud (1 página)",
            pages == 1,
            f"{pages} página(s)",
        ),
    ]
    checks.append(_check_contact(text, personal, lang=cv.lang, schema=schema))
    checks.append(_check_sections(text, cv, schema=schema))
    keyword_check, matched, missing = _check_keywords(text, cv.ats_keywords_matched)
    checks.append(keyword_check)
    components = _score_components(
        checks,
        matched,
        missing,
        cv,
        profile,
        job_description,
        schema=schema,
    )

    return AtsReport(
        checks=checks,
        matched_keywords=matched,
        missing_keywords=missing,
        components=components,
        gaps=cv.gaps,
    )
