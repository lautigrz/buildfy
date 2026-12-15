"""Verificación automática de que el PDF generado sea legible por un ATS."""

from __future__ import annotations

import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from src.cv_schemas import SCHEMA_PRESETS, SECTION_KEYS, ResolvedSchema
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


AtsCheck = Check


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


_LONG_TOKEN_THRESHOLD = 45
_TOKEN_STRIP_CHARS = ".,;:!?()[]{}<>\"'"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MARKDOWN_LINK_RE = re.compile(r"^\[[^\]]+\]\([^)]+\)$")


def _is_allowed_long_token(token: str) -> bool:
    cleaned = token.strip(_TOKEN_STRIP_CHARS)
    if len(cleaned) < _LONG_TOKEN_THRESHOLD:
        return True
    lower = cleaned.casefold()
    if lower.startswith(("http://", "https://", "mailto:", "www.")) or "://" in lower:
        return True
    if _EMAIL_RE.fullmatch(cleaned):
        return True
    if _MARKDOWN_LINK_RE.match(token.strip(".,;:!?")) or "](" in token:
        return True
    if (
        token.startswith(("**", "__", "`"))
        and token.endswith(("**", "__", "`"))
    ):
        return True
    if "-" in cleaned or "/" in cleaned:
        parts = [part for part in re.split(r"[-/]", cleaned) if part]
        if len(parts) >= 2 and max(len(part) for part in parts) < _LONG_TOKEN_THRESHOLD:
            return True
    return False


def _check_text_health(text: str) -> AtsCheck:
    issues: list[str] = []
    if "\ufffd" in text:
        issues.append("caracteres de reemplazo (\\ufffd)")
    if any(
        0xE000 <= ord(ch) <= 0xF8FF or unicodedata.category(ch) == "Co"
        for ch in text
    ):
        issues.append("glifos Unicode de uso privado")
    if any(
        (ord(ch) < 32 and ch not in "\n\r\t") or ord(ch) == 0x7F
        for ch in text
    ):
        issues.append("caracteres de control inválidos")

    bad_tokens = [
        token
        for token in text.split()
        if not _is_allowed_long_token(token)
    ]
    if bad_tokens:
        sample = bad_tokens[0].strip(_TOKEN_STRIP_CHARS)
        preview = sample[:30] + "..." if len(sample) > 30 else sample
        issues.append(f"tokens colapsados sin espacios (ej: '{preview}')")

    if issues:
        return Check("Salud de texto y glifos", False, "; ".join(issues))
    return Check(
        "Salud de texto y glifos",
        True,
        "sin glifos corruptos ni tokens colapsados",
    )


def _reading_order_maps(
    schema: ResolvedSchema | None,
    cv: TailoredCV | None,
) -> tuple[dict[str, int], dict[str, str]]:
    if schema is not None:
        ordered_keys = list(schema.sections)
        if schema.include_availability:
            ordered_keys.append("availability")
    else:
        ordered_keys = [*SECTION_KEYS, "availability"]

    rank_of = {key: index for index, key in enumerate(ordered_keys)}
    heading_to_key: dict[str, str] = {}

    if schema is not None and cv is not None:
        label_sources = [schema.labels_for(cv.lang)]
    elif schema is not None:
        label_sources = [schema.labels_es, schema.labels_en]
    else:
        label_sources = [
            SECTION_TITLES["es"],
            SECTION_TITLES["en"],
            SCHEMA_PRESETS["it"].labels_es,
            SCHEMA_PRESETS["it"].labels_en,
            SCHEMA_PRESETS["general"].labels_es,
            SCHEMA_PRESETS["general"].labels_en,
        ]

    for labels in label_sources:
        for key, title in labels.items():
            if key in rank_of:
                heading_to_key.setdefault(_normalize(title), key)
    return rank_of, heading_to_key


def _line_has_interleaved_headings(line: str, known_headings: set[str]) -> bool:
    if line in known_headings or not known_headings:
        return False
    headings_alt = "|".join(
        re.escape(heading)
        for heading in sorted(known_headings, key=len, reverse=True)
    )
    pattern = (
        rf"^(?:{headings_alt})"
        rf"(?:\s*(?:\||\t|·|-|–|\s)\s*(?:{headings_alt}))+$"
    )
    return re.match(pattern, line) is not None


def _has_header_contact_signal(header_text: str) -> bool:
    if "@" in header_text:
        return True
    if len(_digits(header_text)) >= 6:
        return True
    return any(
        marker in header_text
        for marker in ("linkedin", "github", "portfolio", "http://", "https://")
    )


def _check_reading_order(
    text: str,
    *,
    schema: ResolvedSchema | None = None,
    cv: TailoredCV | None = None,
) -> AtsCheck:
    lines = [_normalize(line) for line in text.splitlines() if line.strip()]
    if not lines:
        return Check("Orden de lectura", False, "sin texto legible para verificar el orden")

    rank_of, heading_to_key = _reading_order_maps(schema, cv)
    known_headings = set(heading_to_key)
    found: list[tuple[int, str, str]] = []

    for index, line in enumerate(lines):
        if line in heading_to_key:
            found.append((index, heading_to_key[line], line))
        elif _line_has_interleaved_headings(line, known_headings):
            return Check(
                "Orden de lectura",
                False,
                f"encabezados intercalados en una misma línea: '{line}'",
            )

    if not found:
        return Check(
            "Orden de lectura",
            False,
            "no se detectaron encabezados de sección",
        )

    first_section_idx = found[0][0]
    if first_section_idx == 0:
        return Check(
            "Orden de lectura",
            False,
            "el encabezado o contacto no precede a la primera sección",
        )

    header_text = "\n".join(lines[:first_section_idx])
    body_text = "\n".join(lines[first_section_idx:])
    if (
        re.search(r"\S+@\S+\.\S+", body_text)
        and not _has_header_contact_signal(header_text)
    ):
        return Check(
            "Orden de lectura",
            False,
            "los datos de contacto aparecen después de las secciones",
        )

    prev_rank = -1
    seen_keys: set[str] = set()
    for _, key, heading in found:
        rank = rank_of[key]
        if key in seen_keys:
            return Check(
                "Orden de lectura",
                False,
                f"sección repetida o dividida por columnas: '{heading}'",
            )
        if rank < prev_rank:
            return Check(
                "Orden de lectura",
                False,
                f"sección fuera de orden secuencial: '{heading}'",
            )
        seen_keys.add(key)
        prev_rank = rank

    return Check(
        "Orden de lectura",
        True,
        f"{len(found)} secciones en orden secuencial tras el encabezado",
    )


def _deref(obj: Any) -> Any:
    return obj.get_object() if hasattr(obj, "get_object") else obj


def _normalize_url(raw: str) -> str:
    value = raw.strip()
    if not value:
        return ""
    if "://" not in value and not value.casefold().startswith("mailto:"):
        value = f"https://{value}"
    parts = urlsplit(value)
    scheme = parts.scheme.casefold()
    if scheme == "http":
        scheme = "https"
    if scheme == "mailto":
        return f"mailto:{parts.path.casefold()}"
    netloc = parts.netloc.casefold()
    path = parts.path.rstrip("/")
    normalized = f"{scheme}://{netloc}{path}"
    if parts.query:
        normalized += f"?{parts.query}"
    if parts.fragment:
        normalized += f"#{parts.fragment}"
    return normalized


def _extract_pdf_uris(pdf_path: Path) -> set[str]:
    reader = _read_with_pypdf(pdf_path)
    uris: set[str] = set()
    for page in reader.pages:
        annots = _deref(page.get("/Annots")) or []
        if not isinstance(annots, list):
            continue
        for annot in annots:
            obj = _deref(annot)
            if not isinstance(obj, dict):
                continue
            action = _deref(obj.get("/A"))
            if isinstance(action, dict) and action.get("/URI"):
                normalized = _normalize_url(str(action["/URI"]))
                if normalized:
                    uris.add(normalized)
    return uris


def _expected_profile_urls(
    personal: Personal,
    cv: TailoredCV,
    schema: ResolvedSchema | None = None,
) -> list[tuple[str, str]]:
    include_tech_links = True if schema is None else schema.include_tech_links
    projects_enabled = True if schema is None else schema.has_section("projects")
    certs_enabled = True if schema is None else schema.has_section("certifications")

    expected: list[tuple[str, str]] = []
    if personal.linkedin and personal.linkedin.strip():
        expected.append(("LinkedIn", personal.linkedin.strip()))
    if include_tech_links:
        if personal.github and personal.github.strip():
            expected.append(("GitHub", personal.github.strip()))
        if personal.portfolio and personal.portfolio.strip():
            expected.append(("Portfolio", personal.portfolio.strip()))
    if projects_enabled:
        for project in cv.projects:
            if project.link and project.link.strip():
                expected.append((f"Proyecto {project.name}", project.link.strip()))
    if certs_enabled:
        for cert in cv.certifications:
            if cert.link and cert.link.strip():
                expected.append((f"Certificación {cert.name}", cert.link.strip()))
    return expected


def _check_hyperlinks(
    pdf_path: Path,
    personal: Personal,
    cv: TailoredCV,
    *,
    schema: ResolvedSchema | None = None,
) -> AtsCheck:
    expected = _expected_profile_urls(personal, cv, schema=schema)
    if not expected:
        return Check(
            "Hipervínculos clicables",
            True,
            "sin URLs externas configuradas para verificar",
        )

    pdf_uris = _extract_pdf_uris(pdf_path)
    missing = [
        label
        for label, url in expected
        if _normalize_url(url) not in pdf_uris
    ]
    if missing:
        return Check(
            "Hipervínculos clicables",
            False,
            "faltan o no coinciden anotaciones URI para: " + ", ".join(missing),
        )
    return Check(
        "Hipervínculos clicables",
        True,
        f"{len(expected)}/{len(expected)} enlaces verificados",
    )


def _count_image_xobjects(
    resources: Any,
    visited: set[tuple[int, int] | int],
) -> int:
    resources = _deref(resources)
    if not isinstance(resources, dict):
        return 0
    xobjects = _deref(resources.get("/XObject"))
    if not isinstance(xobjects, dict):
        return 0

    count = 0
    for xobj_ref in xobjects.values():
        key: tuple[int, int] | int = (
            (xobj_ref.idnum, xobj_ref.generation)
            if hasattr(xobj_ref, "idnum") and hasattr(xobj_ref, "generation")
            else id(_deref(xobj_ref))
        )
        if key in visited:
            continue
        visited.add(key)

        xobj = _deref(xobj_ref)
        if not isinstance(xobj, dict):
            continue
        subtype = str(xobj.get("/Subtype", ""))
        if subtype == "/Image":
            count += 1
        elif subtype == "/Form":
            count += _count_image_xobjects(xobj.get("/Resources"), visited)
    return count


def _check_no_graphics(pdf_path: Path) -> AtsCheck:
    reader = _read_with_pypdf(pdf_path)
    visited: set[tuple[int, int] | int] = set()
    image_count = sum(
        _count_image_xobjects(page.get("/Resources"), visited)
        for page in reader.pages
    )
    if image_count > 0:
        return Check(
            "Sin dependencia gráfica",
            False,
            f"se detectaron {image_count} imagen(es) raster embebida(s)",
        )
    return Check(
        "Sin dependencia gráfica",
        True,
        "sin imágenes raster embebidas",
    )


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
        parts.extend([role.company, role.title, *role.bullet_texts])
    for project in cv.projects:
        parts.extend(
            [
                project.name,
                project.description or "",
                *project.technologies,
                *project.bullet_texts,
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
        *[bullet for role in cv.experience for bullet in role.bullet_texts],
        *[bullet for project in cv.projects for bullet in project.bullet_texts],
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
    checks.append(_check_text_health(text))
    checks.append(_check_reading_order(text, schema=schema, cv=cv))
    checks.append(_check_hyperlinks(pdf_path, personal, cv, schema=schema))
    checks.append(_check_no_graphics(pdf_path))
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
