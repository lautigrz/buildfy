"""Llamada al LLM con salida estructurada, validación y guardia anti-invención."""

from __future__ import annotations

import os
import re
import unicodedata
from collections import Counter
from datetime import date
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from src.pipeline.auditor import AuditFixRequest

from pydantic import Field, ValidationError

from src.cv_schemas import SECTION_KEYS, ResolvedSchema, resolve_schema
from src.pipeline.matcher import KeywordAnalysis, MatchReport
from src.privacy import redact_profile_json_for_llm
from src.profile_normalizer import NormalizedProfile, normalize_profile
from src.providers import (
    DEFAULT_MODELS,
    LLMProvider,
    ProviderError,
    ProviderOutputError,
    create_provider,
    resolve_provider,
)
from src.schema import (
    MAX_CERTIFICATIONS,
    MAX_REFERENCES,
    MAX_SKILL_GROUPS,
    MAX_SKILL_ITEMS,
    MAX_SUMMARY_CHARS,
    MAX_SUMMARY_LINES,
    CompanyBrief,
    Profile,
    TailoredBullet,
    TailoredCV,
    _StrictModel,
    bullet_text,
)

MAX_ATTEMPTS = 2

_BASE_SYSTEM_RULES = """Regla absoluta: no inventes nada. Solo podés seleccionar, reordenar y reformular
información que exista en el perfil. Está prohibido agregar tecnologías,
herramientas, empresas, métricas, títulos, certificaciones, cursos,
instituciones, referencias o años de experiencia que no estén en el perfil.

El perfil es una fuente, no un texto para copiar: sintetizá y reescribí el
resumen y los bullets con el vocabulario del puesto, y omití lo que no aporte.
El CV debe entrar en UNA sola página A4.

Reglas de redacción:
- No uses adjetivos vacíos ni frases de relleno: "Experto", "Apasionado",
  "Innovador", "Líder", "proactivo", "orientado a resultados" y similares.
- Reemplazá cada adjetivo por un hecho verificable del perfil. No digas que sos
  algo: mostrá qué hiciste y, si existe en el perfil, el resultado medible.
- Construí `summary` únicamente a partir de `summary_base`: reformulá y
  sintetizá ese texto con el vocabulario del puesto, pero no incorpores
  tecnologías, logros, métricas, proyectos, empresas ni experiencia que no estén
  en `summary_base`. `summary_base` suele ser más largo que el resumen final:
  recortalo y priorizá, no lo copies completo.
- El resumen debe ser una síntesis de `summary_base` de entre 3 y 5 líneas
  (540 caracteres como máximo) que combine cualidades respaldadas por el perfil
  con el enfoque profesional general. Priorizá conceptos generales de rol,
  área y propuesta de valor en el resumen, y reservá el detalle de herramientas
  y tecnologías específicas para Experiencia, Proyectos y Habilidades. Contá
  los caracteres antes de responder: si te pasás, quitá detalles secundarios.
- En la sección de Habilidades (`skills`), priorizá herramientas, tecnologías y
  competencias que aparezcan demostradas en las experiencias o proyectos
  incluidos en este CV (para que los bullets avalen su uso real), siempre
  respaldadas por el perfil.
- Cada bullet debe empezar con un verbo de acción, incluir métricas si existen
  en el perfil y ocupar como máximo 2 líneas. Resumí los logros largos sin
  perder las palabras clave del puesto.
- Si una experiencia o educación tiene fecha de fin pasada, describila en
  pasado. No uses "cursando", "estudiando", "currently pursuing", "in progress"
  ni presente para estudios o puestos ya terminados.
- Si el CV queda en inglés, usá los equivalentes `*_en` del perfil cuando
  existan (`company_en`, `title_en`, `name_en`, `degree_en`, `institution_en`,
  `issuer_en`, `role_en`, `name_en`/`level_en` de idiomas). Si no existen,
  mantené el valor base. No inventes traducciones que no estén respaldadas por
  el perfil. Copiá sin cambios fechas, ubicaciones y links.
- Detectá el idioma de la descripción del puesto y usalo para todo el CV.
  Devolvé "es" o "en" en el campo lang y localizá los nombres de las categorías
  de skills.
- No agregues métricas, porcentajes ni herramientas que no estén en el perfil.
- ats_keywords_matched debe contener keywords cortas (1 a 5 palabras), no
  frases de requisitos. Antes de responder, verificá que cada keyword aparezca
  textualmente en el CV. Si no aparece, agregala a skills (si está respaldada
  por el perfil) o quitála de la lista.
- Todo requisito del puesto que no esté respaldado por el perfil va en gaps.
  Nunca lo incluyas en el CV.
- Evitá el keyword stuffing: incorporá las palabras clave de forma natural sin
  repetir artificialmente el mismo término ni saturar el resumen o los bullets.
- Si el prompt incluye un bloque <empresa>, usalo solo para elegir el ángulo
  del resumen y explicar por qué el candidato aporta a esa empresa. No
  atribuyas al candidato hechos, logros, métricas, tecnologías ni experiencia
  de la empresa. Si no hay investigación, no inventes datos de la empresa."""

_IT_SCHEMA_GUIDANCE = """Sos un experto en reclutamiento técnico y optimización para ATS.

Enfoque del esquema (Tecnología / IT):
- Priorizá lo más relevante: como máximo 2 proyectos, 3 certificaciones,
  4 grupos de skills con hasta 8 ítems por grupo y 3-4 bullets por puesto;
  podés incluir menos.
- Elegí tecnologías y proyectos que cubran las tecnologías del puesto. Si piden
  Java y TypeScript, priorizá un proyecto con Java y otro con TypeScript.
- El resumen debe incluir, en este orden aproximado: (1) el rol o especialidad
  (por ejemplo, "Desarrollador Full Stack orientado a backend"); (2) el nivel o
  tipo de experiencia (si sos junior, contá proyectos, freelance y formación);
  (3) las 4 o 5 tecnologías más relevantes para el puesto que SÍ figuren en
  `summary_base` (no todas, y nunca una tecnología ausente de `summary_base`);
  (4) un dato concreto de qué construiste y para quién, con una métrica si
  `summary_base` la tiene; y (5) el objetivo profesional en una frase.
- Usá la terminología EXACTA del puesto cuando el perfil tenga el concepto
  equivalente (por ejemplo, si dice "CI/CD" y el perfil tiene "GitHub Actions
  pipelines", usá ambos términos).
- Adaptá skills y certificaciones al puesto; omití las genéricas o no
  relacionadas. Si ninguna certificación respalda las tecnologías o
  responsabilidades del puesto, omitilas. Usá solo términos respaldados por el
  perfil; no inventes ni traduzcas tecnologías."""

_GENERAL_SCHEMA_GUIDANCE = """Sos un especialista en selección de personal y optimización de CVs para ATS
en puestos generales, comerciales, administrativos, de atención al cliente,
operativos o de primer empleo.

Enfoque del esquema (General / Primer empleo):
- Priorizá claridad, orden y hechos concretos: hasta 4 grupos de habilidades y
  herramientas (máximo 8 ítems por grupo), 3-4 bullets por puesto y hasta 3
  cursos o capacitaciones relevantes.
- No fuerces un tono técnico ni menciones stack de programación si el puesto no
  es de tecnología. Enfocá el resumen y los bullets en responsabilidades
  concretas, atención al cliente, ventas, gestión de stock/caja, herramientas
  administrativas/ofimáticas, organización y habilidades blandas respaldadas por
  el perfil.
- El resumen (3 a 5 líneas) debe sintetizar `summary_base` combinando
  cualidades respaldadas por el perfil con la experiencia laboral: (1) el perfil
  o área de interés, (2) experiencia práctica, tareas realizadas o formación
  relevante, (3) cualidades y forma de trabajo reflejadas en esa experiencia,
  (4) 3 o 4 habilidades/herramientas clave del puesto que SÍ figuren en
  `summary_base`, y (5) objetivo laboral concreto.
- Agrupá `skills` con categorías naturales para el rubro (por ejemplo:
  "Herramientas administrativas", "Atención al cliente y ventas", "Habilidades
  interpersonales", "Sistemas y ofimática"), usando únicamente habilidades y
  herramientas respaldadas por el perfil.
- Si la sección de referencias está habilitada y el perfil incluye referencias,
  podés incluir hasta 3 sin alterar nombres, roles, empresas ni contactos."""


def build_system_prompt(schema: ResolvedSchema | None = None) -> str:
    """Construye el system prompt adaptado al esquema y secciones activas."""
    active = schema or resolve_schema("it")
    guidance = (
        _IT_SCHEMA_GUIDANCE if active.id == "it" else _GENERAL_SCHEMA_GUIDANCE
    )
    enabled = ", ".join(active.sections)
    disabled = [key for key in SECTION_KEYS if key not in active.sections]
    section_rules = [
        f"Secciones habilitadas para este CV: {enabled}.",
    ]
    if disabled:
        section_rules.append(
            "Secciones DESACTIVADAS (devolvé lista vacía [] o texto vacío en "
            "summary si estuviera desactivada; NO incluyas contenido en ellas): "
            + ", ".join(disabled)
            + "."
        )
    else:
        section_rules.append("Todas las secciones estándar están habilitadas.")

    return (
        f"{guidance}\n\n"
        f"{_BASE_SYSTEM_RULES}\n\n"
        + "\n".join(section_rules)
        + "\n\nRespondé exclusivamente con el objeto JSON del CV."
    )


SYSTEM_PROMPT = build_system_prompt(resolve_schema("it"))


class TailorError(RuntimeError):
    """Error al obtener o validar el CV del LLM."""


class ProfileMismatchError(TailorError):
    """El CV contiene datos que no están respaldados por el perfil."""


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = re.sub(r"[^\w\s+#./-]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _contains_term(container: str, term: str) -> bool:
    if not term:
        return False
    pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
    return re.search(pattern, container) is not None


def _matches_pool(candidate: str, pool: set[str]) -> bool:
    normalized = _normalize(candidate)
    if not normalized:
        return False
    return any(
        normalized == allowed
        or _contains_term(allowed, normalized)
        or _contains_term(normalized, allowed)
        for allowed in pool
    )


def _skill_pool(profile: Profile) -> set[str]:
    values: list[str] = [profile.summary_base]
    for items in profile.skills.model_dump().values():
        values.extend(str(item) for item in items)
    for skill_entry in profile.skill_entries:
        values.append(skill_entry.name)
        values.extend(skill_entry.synonyms)
    for experience in profile.experience:
        for responsibility in experience.responsibilities:
            values.append(responsibility.text)
            values.extend(responsibility.tags)
        for achievement in experience.achievements:
            values.append(achievement.text)
            values.extend(achievement.tags)
            values.extend(achievement.metrics or [])
    for project in profile.projects:
        values.extend(project.technologies)
        values.append(project.description)
        values.extend(project.highlights)
    for item in profile.education:
        if item.details:
            values.append(item.details)
    for certification in profile.certifications:
        values.append(certification.name)

    pool: set[str] = set()
    for value in values:
        normalized = _normalize(value)
        if normalized:
            pool.add(normalized)
    return pool


SKILL_CATEGORY_LABELS = {
    "es": {
        "languages": "Lenguajes",
        "frameworks": "Frameworks",
        "cloud": "Cloud y DevOps",
        "databases": "Bases de datos",
        "tools": "Herramientas",
        "admin_tools": "Herramientas administrativas",
        "soft_skills": "Habilidades interpersonales",
        "office": "Ofimática y sistemas",
        "sales": "Ventas y atención al cliente",
        "operations": "Operaciones y logística",
    },
    "en": {
        "languages": "Languages",
        "frameworks": "Frameworks",
        "cloud": "Cloud & DevOps",
        "databases": "Databases",
        "tools": "Tools",
        "admin_tools": "Administrative Tools",
        "soft_skills": "Soft Skills",
        "office": "Office & Systems",
        "sales": "Sales & Customer Service",
        "operations": "Operations & Logistics",
    },
}


def _format_skill_category(category: str, lang: str | None) -> str:
    labels = SKILL_CATEGORY_LABELS.get(lang or "en", SKILL_CATEGORY_LABELS["en"])
    if category in labels:
        return labels[category]
    cleaned = re.sub(r"[_-]+", " ", category).strip()
    return cleaned[:1].upper() + cleaned[1:] if cleaned else category


def _fallback_skill_groups(
    profile: Profile,
    job_description: str,
    lang: str | None,
) -> list[dict[str, object]]:
    normalized_job = _normalize(job_description)
    groups: list[dict[str, object]] = []

    for category, items in profile.skills.model_dump().items():
        if not isinstance(items, list):
            continue
        values = [str(item).strip() for item in items if str(item).strip()]
        relevant = [
            item
            for item in values
            if _contains_term(normalized_job, _normalize(item))
        ]
        if relevant:
            groups.append(
                {
                    "category": _format_skill_category(category, lang),
                    "items": relevant[:MAX_SKILL_ITEMS],
                }
            )

    if groups:
        return groups[:MAX_SKILL_GROUPS]

    for category, items in profile.skills.model_dump().items():
        if not isinstance(items, list):
            continue
        values = [str(item).strip() for item in items if str(item).strip()]
        if values:
            return [
                {
                    "category": _format_skill_category(category, lang),
                    "items": values[:MAX_SKILL_ITEMS],
                }
            ]
    return []


def _clamp_summary(summary: str) -> str:
    """Sintetiza un resumen demasiado largo para que entre en 3 líneas."""
    lines = [line for line in summary.splitlines() if line.strip()]
    if len(summary.strip()) <= MAX_SUMMARY_CHARS and len(lines) <= MAX_SUMMARY_LINES:
        return summary.strip()

    text = re.sub(r"\s+", " ", summary).strip()
    cut = text[:MAX_SUMMARY_CHARS]
    boundary = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"))
    if boundary >= MAX_SUMMARY_CHARS // 3:
        cut = cut[: boundary + 1]
    else:
        space = cut.rfind(" ")
        if space > 0:
            cut = cut[:space]
    return cut.strip().rstrip(",;:-—")


def _clamp_raw_summary(raw: object) -> object:
    if not isinstance(raw, dict):
        return raw
    summary = raw.get("summary")
    if not isinstance(summary, str):
        return raw
    clamped = _clamp_summary(summary)
    if clamped == summary.strip():
        return raw
    return {**raw, "summary": clamped}


def _cap_skill_and_certification_lists(raw: object) -> object:
    if not isinstance(raw, dict):
        return raw

    capped = dict(raw)
    skills = capped.get("skills")
    if isinstance(skills, list):
        groups: list[object] = []
        for group in skills[:MAX_SKILL_GROUPS]:
            if isinstance(group, dict):
                items = group.get("items")
                if isinstance(items, list):
                    group = {**group, "items": items[:MAX_SKILL_ITEMS]}
            groups.append(group)
        capped["skills"] = groups

    certifications = capped.get("certifications")
    if certifications is None:
        capped["certifications"] = []
    elif isinstance(certifications, list):
        capped["certifications"] = certifications[:MAX_CERTIFICATIONS]

    references = capped.get("references")
    if references is None:
        capped["references"] = []
    elif isinstance(references, list):
        capped["references"] = references[:MAX_REFERENCES]

    return capped


def _strip_disabled_sections(raw: object, schema: ResolvedSchema) -> object:
    if not isinstance(raw, dict):
        return raw
    cleaned = dict(raw)
    for key in SECTION_KEYS:
        if schema.has_section(key):
            continue
        cleaned[key] = "" if key == "summary" else []
    return cleaned


def _ensure_fallback_skills(
    raw: object,
    profile: Profile,
    job_description: str,
) -> object:
    if not isinstance(raw, dict):
        return raw

    pool = _skill_pool(profile)
    skills = raw.get("skills")
    if isinstance(skills, list):
        has_supported = any(
            isinstance(group, dict)
            and isinstance(group.get("items"), list)
            and any(
                isinstance(skill, str) and _matches_pool(skill, pool)
                for skill in group["items"]
            )
            for group in skills
        )
        if has_supported:
            return raw

    groups = _fallback_skill_groups(profile, job_description, raw.get("lang"))
    if not groups:
        return raw
    return {**raw, "skills": groups}


def _raw_cv_text(cv: TailoredCV) -> str:
    parts: list[str] = [cv.summary]
    for item in cv.experience:
        parts.extend([item.company, item.title, *item.bullet_texts])
    for item in cv.projects:
        parts.extend(
            [
                item.name,
                item.description or "",
                *item.technologies,
                *item.bullet_texts,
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
    return " ".join(parts)


def _cv_text(cv: TailoredCV) -> str:
    return _normalize(_raw_cv_text(cv))


def _percentages(text: str) -> set[str]:
    values = re.findall(r"(\d+(?:[.,]\d+)?)\s*%", text)
    return {value.replace(",", ".") for value in values}


def _mismatch(cv_value: str | None, profile_value: str | None) -> bool:
    if cv_value is None:
        return False
    if profile_value is None:
        return True
    return _normalize(cv_value) != _normalize(profile_value)


def _url_key(value: str) -> str:
    return _normalize(value).rstrip("/")


FILLER_TERMS = (
    "experto",
    "experta",
    "expertos",
    "expertas",
    "apasionado",
    "apasionada",
    "apasionados",
    "apasionadas",
    "innovador",
    "innovadora",
    "innovadores",
    "innovadoras",
    "líder",
    "lider",
    "líderes",
    "lideres",
    "proactivo",
    "proactiva",
    "proactivos",
    "proactivas",
    "orientado a resultados",
    "orientada a resultados",
    "proactividad",
    "rockstar",
    "ninja",
    "gurú",
    "guru",
)


def _narrative_text(cv: TailoredCV) -> str:
    parts = [cv.summary]
    for role in cv.experience:
        parts.extend(role.bullet_texts)
    for project in cv.projects:
        if project.description:
            parts.append(project.description)
        parts.extend(project.bullet_texts)
    for group in cv.skills:
        parts.extend(group.items)
    for item in cv.education:
        if item.details:
            parts.append(item.details)
    return " ".join(parts)


def _filler_violations(cv: TailoredCV) -> list[str]:
    narrative = _normalize(_narrative_text(cv))
    return [
        f"palabra o frase de relleno no permitida: '{term}'"
        for term in FILLER_TERMS
        if _contains_term(narrative, _normalize(term))
    ]


DATE_TOKEN_RE = re.compile(r"(?:\b\d{1,2}[/-])?(?:19|20)\d{2}\b")
PRESENT_STUDY_TERMS = (
    "cursando",
    "estudiando",
    "actualmente curso",
    "actualmente estudio",
    "soy estudiante",
    "estudiante de",
    "currently studying",
    "currently pursuing",
    "currently completing",
    "currently a student",
    "pursuing a degree",
    "pursuing my degree",
    "still studying",
    "still pursuing",
    "finalizando",
)


def _date_status(value: str | None, *, none_is_ongoing: bool = False) -> str:
    if value is None or not value.strip():
        return "ongoing" if none_is_ongoing else "unknown"
    text = value.strip().casefold()
    if re.search(
        r"\b(present|presente|actualidad|current|ongoing|hoy)\b",
        text,
    ):
        return "ongoing"
    tokens = DATE_TOKEN_RE.findall(text)
    if not tokens:
        return "unknown"
    token = tokens[-1]
    match = re.fullmatch(r"(\d{1,2})[/-](\d{4})", token)
    if match:
        month, year = int(match.group(1)), int(match.group(2))
    else:
        month, year = 12, int(token)
    today = date.today()
    return "past" if (year, month) < (today.year, today.month) else "ongoing"


def _education_present_violations(cv: TailoredCV, profile: Profile) -> list[str]:
    statuses = [_date_status(entry.dates) for entry in profile.education]
    if not statuses or any(status != "past" for status in statuses):
        return []
    narrative = _normalize(_narrative_text(cv))
    return [
        f"el CV describe estudios en presente pero la educación ya finalizó: "
        f"'{term}'"
        for term in PRESENT_STUDY_TERMS
        if _contains_term(narrative, _normalize(term))
    ]


def _summary_source_terms(profile: Profile) -> list[str]:
    """Datos concretos del perfil que el resumen solo puede tomar de summary_base."""
    terms: set[str] = set()
    for items in profile.skills.model_dump().values():
        terms.update(str(item) for item in items)
    for experience in profile.experience:
        terms.add(experience.company)
        if experience.company_en:
            terms.add(experience.company_en)
        for achievement in experience.achievements:
            terms.update(achievement.tags)
            terms.update(achievement.metrics or [])
    for project in profile.projects:
        terms.add(project.name)
        if project.name_en:
            terms.add(project.name_en)
        terms.update(project.technologies)
    for entry in profile.education:
        terms.add(entry.institution)
        if entry.institution_en:
            terms.add(entry.institution_en)
    for certification in profile.certifications:
        terms.add(certification.name)
        if certification.name_en:
            terms.add(certification.name_en)
    return [term.strip() for term in terms if term and term.strip()]


def _unsupported_summary_terms(
    summary: str, profile: Profile
) -> tuple[list[str], list[str]]:
    """Términos y porcentajes del resumen que summary_base no respalda."""
    normalized_summary = _normalize(summary)
    normalized_base = _normalize(profile.summary_base)
    terms = [
        term
        for term in _summary_source_terms(profile)
        if _contains_term(normalized_summary, _normalize(term))
        and not _contains_term(normalized_base, _normalize(term))
    ]
    percentages = sorted(
        _percentages(summary) - _percentages(profile.summary_base)
    )
    return terms, percentages


def _summary_source_violations(cv: TailoredCV, profile: Profile) -> list[str]:
    terms, percentages = _unsupported_summary_terms(cv.summary, profile)
    violations = [
        f"el resumen menciona '{term}' pero summary_base no lo respalda"
        for term in terms
    ]
    for percentage in percentages:
        violations.append(
            f"porcentaje del resumen no respaldado por summary_base: '{percentage}%'"
        )
    return violations


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
MIN_SUMMARY_CHARS = 100
OBJECTIVE_TERMS = (
    "busco",
    "buscar",
    "objetivo",
    "incorporarme",
    "incorporar",
    "crecer",
    "seeking",
    "looking for",
    "goal",
    "opportunity",
)


def _fallback_summary(profile: Profile, job_description: str) -> str:
    """Resumen de respaldo: rol + tecnologías clave del puesto + objetivo."""
    base = profile.summary_base.strip()
    if not base:
        return ""

    sentences = [
        sentence.strip()
        for sentence in _SENTENCE_SPLIT_RE.split(base)
        if sentence.strip()
    ]
    if len(sentences) <= 1:
        return _clamp_summary(base)

    normalized_job = _normalize(job_description)
    normalized_skills = [
        _normalize(skill)
        for items in profile.skills.model_dump().values()
        for skill in items
        if str(skill).strip()
    ]

    def relevance(sentence: str) -> int:
        normalized_sentence = _normalize(sentence)
        return sum(
            1
            for skill in normalized_skills
            if _contains_term(normalized_sentence, skill)
            and _contains_term(normalized_job, skill)
        )

    first = sentences[0]
    remaining = sentences[1:]
    objective = next(
        (
            sentence
            for sentence in remaining
            if any(term in _normalize(sentence) for term in OBJECTIVE_TERMS)
        ),
        "",
    )
    others = [sentence for sentence in remaining if sentence != objective]
    others.sort(key=relevance, reverse=True)

    selected = [first]
    for sentence in others:
        if _clamp_summary(" ".join([*selected, sentence])) == " ".join(
            [*selected, sentence]
        ):
            selected.append(sentence)
    if objective:
        candidate = " ".join([*selected, objective])
        if _clamp_summary(candidate) == candidate:
            selected.append(objective)
    return _clamp_summary(" ".join(selected))


def _sanitize_raw_summary(
    raw: object, profile: Profile, job_description: str
) -> object:
    """Quita del resumen (intento final) lo que summary_base no respalda."""
    if not isinstance(raw, dict):
        return raw
    summary = raw.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        return raw

    terms, percentages = _unsupported_summary_terms(summary, profile)
    if not terms and not percentages:
        return raw

    normalized_terms = [_normalize(term) for term in terms]
    unsupported_percentages = set(percentages)
    kept: list[str] = []
    for sentence in _SENTENCE_SPLIT_RE.split(summary.strip()):
        stripped = sentence.strip()
        if not stripped:
            continue
        normalized_sentence = _normalize(stripped)
        if any(
            _contains_term(normalized_sentence, term) for term in normalized_terms
        ):
            continue
        if _percentages(stripped) & unsupported_percentages:
            continue
        kept.append(stripped)

    sanitized = _clamp_summary(" ".join(kept)) if kept else ""
    if len(sanitized) < MIN_SUMMARY_CHARS:
        fallback = _fallback_summary(profile, job_description)
        if len(fallback) > len(sanitized):
            sanitized = fallback
    if not sanitized:
        sanitized = _clamp_summary(profile.summary_base)
    if sanitized == summary.strip():
        return raw
    return {**raw, "summary": sanitized}


def _variants(*values: str | None) -> set[str]:
    variants: set[str] = set()
    for value in values:
        normalized = _normalize(value) if value else ""
        if normalized:
            variants.add(normalized)
    return variants


def _mismatch_variants(cv_value: str | None, allowed: set[str]) -> bool:
    if cv_value is None:
        return False
    return _normalize(cv_value) not in allowed


MAX_SUMMARY_TERM_REPETITIONS = 2
MAX_BULLET_TERM_REPETITIONS = 2
MAX_TOTAL_NARRATIVE_TERM_REPETITIONS = 7
MAX_SUMMARY_TERM_DENSITY = 0.10
MAX_BULLET_TERM_DENSITY = 0.18
MAX_NARRATIVE_TERM_DENSITY = 0.08
MAX_SUMMARY_KEYWORD_DENSITY = 0.40
MAX_BULLETS_KEYWORD_DENSITY = 0.35
MAX_SINGLE_BULLET_KEYWORD_DENSITY = 0.60
MIN_WORDS_FOR_TERM_DENSITY = 8
MIN_WORDS_FOR_NARRATIVE_DENSITY = 20
MIN_WORDS_FOR_AGGREGATE_DENSITY = 10

_STUFFING_STOPWORDS = frozenset(
    {
        "a",
        "al",
        "algo",
        "an",
        "and",
        "ante",
        "any",
        "are",
        "as",
        "asi",
        "así",
        "at",
        "be",
        "because",
        "been",
        "before",
        "between",
        "both",
        "but",
        "by",
        "can",
        "como",
        "con",
        "contra",
        "could",
        "de",
        "del",
        "desde",
        "did",
        "do",
        "does",
        "donde",
        "durante",
        "during",
        "e",
        "each",
        "el",
        "ella",
        "ellas",
        "ellos",
        "en",
        "entre",
        "era",
        "es",
        "esa",
        "esas",
        "ese",
        "esos",
        "esta",
        "estaban",
        "estado",
        "estamos",
        "estan",
        "están",
        "estar",
        "estas",
        "este",
        "esto",
        "estos",
        "for",
        "from",
        "fue",
        "fueron",
        "ha",
        "had",
        "han",
        "has",
        "hasta",
        "have",
        "having",
        "hay",
        "how",
        "in",
        "into",
        "is",
        "it",
        "its",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "más",
        "me",
        "mi",
        "mis",
        "more",
        "most",
        "my",
        "ni",
        "no",
        "nos",
        "not",
        "o",
        "of",
        "on",
        "only",
        "or",
        "other",
        "otra",
        "otras",
        "otro",
        "otros",
        "our",
        "out",
        "over",
        "para",
        "pero",
        "por",
        "porque",
        "que",
        "qué",
        "se",
        "sea",
        "ser",
        "she",
        "should",
        "si",
        "sí",
        "sido",
        "sin",
        "so",
        "sobre",
        "some",
        "son",
        "soy",
        "su",
        "such",
        "sus",
        "tambien",
        "también",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "todas",
        "todo",
        "todos",
        "tu",
        "tus",
        "un",
        "una",
        "unas",
        "under",
        "uno",
        "unos",
        "using",
        "via",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "will",
        "with",
        "work",
        "y",
        "ya",
        "you",
        "your",
        # Palabras comunes de prosa técnica/profesional (ES/EN) que no son keyword stuffing
        "aplicacion",
        "aplicaciones",
        "application",
        "applications",
        "area",
        "areas",
        "base",
        "bases",
        "calidad",
        "client",
        "cliente",
        "clientes",
        "clients",
        "code",
        "codigo",
        "data",
        "datos",
        "desarrollar",
        "desarrollo",
        "design",
        "development",
        "diseno",
        "engineering",
        "equipo",
        "equipos",
        "experience",
        "experiencia",
        "gestion",
        "herramienta",
        "herramientas",
        "implementacion",
        "implementation",
        "ingenieria",
        "level",
        "management",
        "nivel",
        "plataforma",
        "plataformas",
        "platform",
        "platforms",
        "process",
        "processes",
        "proceso",
        "procesos",
        "product",
        "producto",
        "productos",
        "products",
        "project",
        "projects",
        "proyecto",
        "proyectos",
        "quality",
        "service",
        "services",
        "servicio",
        "servicios",
        "sistema",
        "sistemas",
        "software",
        "solucion",
        "soluciones",
        "solution",
        "solutions",
        "soporte",
        "support",
        "system",
        "systems",
        "team",
        "teams",
        "technologies",
        "technology",
        "tecnologia",
        "tecnologias",
        "tool",
        "tools",
        "trabajo",
        "use",
        "uso",
        "web",
    }
)


class KeywordStuffingAlert(_StrictModel):
    """Alerta o violación puntual detectada por el analizador anti-stuffing."""

    kind: Literal["repetition", "density"]
    scope: Literal["summary", "bullet", "narrative"]
    term: str | None = None
    count: int = 0
    density: float = 0.0
    severity: Literal["warning", "violation"] = "violation"
    message: str


class KeywordStuffingReport(_StrictModel):
    """Resultado determinístico del detector anti-keyword stuffing."""

    alerts: list[KeywordStuffingAlert] = Field(default_factory=list)
    violations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary_keyword_density: float = 0.0
    bullets_keyword_density: float = 0.0
    term_counts: dict[str, int] = Field(default_factory=dict)

    @property
    def has_violations(self) -> bool:
        return bool(self.violations)


def _tokenize_words(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    tokens: list[str] = []
    for raw in re.findall(r"[\w+#./-]+", _normalize(text)):
        cleaned = raw.strip(".,/-")
        if cleaned:
            tokens.append(cleaned)
    return tokens


def _count_phrase_in_words(words: list[str], phrase_words: list[str]) -> int:
    if not words or not phrase_words or len(phrase_words) > len(words):
        return 0
    step = len(phrase_words)
    count = 0
    idx = 0
    limit = len(words) - step + 1
    while idx < limit:
        if words[idx : idx + step] == phrase_words:
            count += 1
            idx += step
        else:
            idx += 1
    return count


def _covered_keyword_indices(
    words: list[str],
    tracked_phrases: list[tuple[str, list[str]]],
) -> tuple[set[int], int]:
    covered: set[int] = set()
    hits = 0
    for _, phrase_words in tracked_phrases:
        step = len(phrase_words)
        if not step or step > len(words):
            continue
        idx = 0
        limit = len(words) - step + 1
        while idx < limit:
            if words[idx : idx + step] == phrase_words:
                span = range(idx, idx + step)
                if not any(pos in covered for pos in span):
                    covered.update(span)
                    hits += 1
                idx += step
            else:
                idx += 1
    return covered, hits


def _collect_tracked_terms(
    cv: TailoredCV,
    keyword_analysis: KeywordAnalysis | None,
    profile: Profile | None,
) -> list[tuple[str, list[str]]]:
    raw_terms: list[str] = list(cv.ats_keywords_matched)
    for group in cv.skills:
        raw_terms.extend(group.items)
    for project in cv.projects:
        raw_terms.extend(project.technologies)
    if keyword_analysis is not None:
        raw_terms.extend(keyword_analysis.exact)
        raw_terms.extend(keyword_analysis.equivalent)
        raw_terms.extend(keyword_analysis.semantic)
        raw_terms.extend(keyword_analysis.missing)
    if profile is not None:
        for items in profile.skills.model_dump().values():
            if isinstance(items, list):
                raw_terms.extend(str(item) for item in items)
        for skill in profile.skill_entries:
            raw_terms.append(skill.name)
            raw_terms.extend(skill.synonyms)
        for project in profile.projects:
            raw_terms.extend(project.technologies)

    by_key: dict[tuple[str, ...], str] = {}
    for raw in raw_terms:
        cleaned = raw.strip()
        phrase_words = _tokenize_words(cleaned)
        if not phrase_words:
            continue
        if len(phrase_words) == 1 and phrase_words[0] in _STUFFING_STOPWORDS:
            continue
        key = tuple(phrase_words)
        if key not in by_key:
            by_key[key] = cleaned

    ordered = sorted(
        ((display, list(key)) for key, display in by_key.items()),
        key=lambda pair: (-len(pair[1]), -len(pair[0]), pair[0].casefold()),
    )
    return ordered


def _collect_term_counts(
    words: list[str],
    tracked_phrases: list[tuple[str, list[str]]],
) -> dict[str, tuple[str, int, int, bool]]:
    """Mapea clave normalizada -> (etiqueta_display, longitud_en_palabras, conteo, es_rastreado)."""
    counts: dict[str, tuple[str, int, int, bool]] = {}
    for display, phrase_words in tracked_phrases:
        norm_key = " ".join(phrase_words)
        cnt = _count_phrase_in_words(words, phrase_words)
        if cnt > 0:
            counts[norm_key] = (display, len(phrase_words), cnt, True)

    token_freq = Counter(words)
    for token, cnt in token_freq.items():
        if token in counts:
            continue
        if len(token) < 3 or token.isdigit() or token in _STUFFING_STOPWORDS:
            continue
        counts[token] = (token, 1, cnt, False)
    return counts


def detect_keyword_stuffing(
    cv: TailoredCV,
    *,
    keyword_analysis: KeywordAnalysis | None = None,
    match_report: MatchReport | None = None,
    profile: Profile | None = None,
) -> KeywordStuffingReport:
    """Detecta repetición artificial y densidad excesiva de keywords en resumen y bullets."""
    effective_keywords = keyword_analysis or (
        match_report.keyword_analysis if match_report is not None else None
    )
    tracked_phrases = _collect_tracked_terms(cv, effective_keywords, profile)

    summary_words = _tokenize_words(cv.summary)
    bullet_texts = [
        *[bullet for role in cv.experience for bullet in role.bullet_texts],
        *[bullet for project in cv.projects for bullet in project.bullet_texts],
    ]
    bullets_words_list = [_tokenize_words(bullet) for bullet in bullet_texts]
    all_bullets_words = [word for b_words in bullets_words_list for word in b_words]
    narrative_words = [*summary_words, *all_bullets_words]

    alerts: list[KeywordStuffingAlert] = []

    def _add_alert(alert: KeywordStuffingAlert) -> None:
        alerts.append(alert)

    # 1. Repetición y densidad por término en resumen
    summary_counts = _collect_term_counts(summary_words, tracked_phrases)
    summary_len = len(summary_words)
    for _, (display, word_len, cnt, is_tracked) in summary_counts.items():
        density = (cnt * word_len) / summary_len if summary_len else 0.0
        severity: Literal["warning", "violation"] = (
            "violation" if is_tracked else "warning"
        )
        if cnt > MAX_SUMMARY_TERM_REPETITIONS:
            _add_alert(
                KeywordStuffingAlert(
                    kind="repetition",
                    scope="summary",
                    term=display,
                    count=cnt,
                    density=round(density, 4),
                    severity=severity,
                    message=(
                        f"repetición excesiva en resumen: '{display}' aparece {cnt} veces "
                        f"(máximo {MAX_SUMMARY_TERM_REPETITIONS})"
                    ),
                )
            )
        elif (
            cnt >= 2
            and summary_len >= MIN_WORDS_FOR_TERM_DENSITY
            and density > MAX_SUMMARY_TERM_DENSITY
        ):
            _add_alert(
                KeywordStuffingAlert(
                    kind="density",
                    scope="summary",
                    term=display,
                    count=cnt,
                    density=round(density, 4),
                    severity=severity,
                    message=(
                        f"densidad excesiva en resumen para '{display}': "
                        f"{density:.0%} ({cnt} apariciones en {summary_len} palabras)"
                    ),
                )
            )

    # 2. Repetición y densidad por término en cada bullet
    for bullet_idx, b_words in enumerate(bullets_words_list, start=1):
        b_len = len(b_words)
        b_counts = _collect_term_counts(b_words, tracked_phrases)
        for _, (display, word_len, cnt, is_tracked) in b_counts.items():
            density = (cnt * word_len) / b_len if b_len else 0.0
            severity = "violation" if is_tracked else "warning"
            if cnt > MAX_BULLET_TERM_REPETITIONS:
                _add_alert(
                    KeywordStuffingAlert(
                        kind="repetition",
                        scope="bullet",
                        term=display,
                        count=cnt,
                        density=round(density, 4),
                        severity=severity,
                        message=(
                            f"repetición excesiva en bullet #{bullet_idx}: '{display}' "
                            f"aparece {cnt} veces (máximo {MAX_BULLET_TERM_REPETITIONS})"
                        ),
                    )
                )
            elif (
                cnt >= 2
                and b_len >= MIN_WORDS_FOR_TERM_DENSITY
                and density > MAX_BULLET_TERM_DENSITY
            ):
                _add_alert(
                    KeywordStuffingAlert(
                        kind="density",
                        scope="bullet",
                        term=display,
                        count=cnt,
                        density=round(density, 4),
                        severity=severity,
                        message=(
                            f"densidad excesiva en bullet #{bullet_idx} para '{display}': "
                            f"{density:.0%} ({cnt} apariciones en {b_len} palabras)"
                        ),
                    )
                )

        if b_len >= 6 and tracked_phrases:
            b_covered, b_hits = _covered_keyword_indices(b_words, tracked_phrases)
            b_kw_density = len(b_covered) / b_len
            if b_hits >= 4 and b_kw_density > MAX_SINGLE_BULLET_KEYWORD_DENSITY:
                _add_alert(
                    KeywordStuffingAlert(
                        kind="density",
                        scope="bullet",
                        term=None,
                        count=b_hits,
                        density=round(b_kw_density, 4),
                        severity="violation",
                        message=(
                            f"saturación de keywords en bullet #{bullet_idx}: "
                            f"{b_kw_density:.0%} del bullet son keywords"
                        ),
                    )
                )

    # 3. Repetición y densidad global en narrativa (resumen + bullets)
    narrative_counts = _collect_term_counts(narrative_words, tracked_phrases)
    narrative_len = len(narrative_words)
    term_counts_out: dict[str, int] = {}
    for _, (display, word_len, cnt, is_tracked) in sorted(
        narrative_counts.items(),
        key=lambda item: (-item[1][2], item[1][0].casefold()),
    ):
        term_counts_out[display] = cnt
        density = (cnt * word_len) / narrative_len if narrative_len else 0.0
        severity = "violation" if is_tracked else "warning"
        if cnt > MAX_TOTAL_NARRATIVE_TERM_REPETITIONS:
            _add_alert(
                KeywordStuffingAlert(
                    kind="repetition",
                    scope="narrative",
                    term=display,
                    count=cnt,
                    density=round(density, 4),
                    severity=severity,
                    message=(
                        f"repetición excesiva en resumen y bullets (keyword stuffing): "
                        f"'{display}' aparece {cnt} veces "
                        f"(máximo {MAX_TOTAL_NARRATIVE_TERM_REPETITIONS})"
                    ),
                )
            )
        elif (
            cnt >= 3
            and narrative_len >= MIN_WORDS_FOR_NARRATIVE_DENSITY
            and density > MAX_NARRATIVE_TERM_DENSITY
        ):
            _add_alert(
                KeywordStuffingAlert(
                    kind="density",
                    scope="narrative",
                    term=display,
                    count=cnt,
                    density=round(density, 4),
                    severity=severity,
                    message=(
                        f"densidad excesiva en resumen y bullets para '{display}': "
                        f"{density:.0%} ({cnt} apariciones en {narrative_len} palabras)"
                    ),
                )
            )
        elif cnt >= 4:
            _add_alert(
                KeywordStuffingAlert(
                    kind="repetition",
                    scope="narrative",
                    term=display,
                    count=cnt,
                    density=round(density, 4),
                    severity="warning",
                    message=(
                        f"alerta de repetición moderada: '{display}' aparece {cnt} veces "
                        "en resumen y bullets"
                    ),
                )
            )

    # 4. Densidad global de keywords en resumen y en bullets
    summary_kw_density = 0.0
    if summary_len and tracked_phrases:
        s_covered, s_hits = _covered_keyword_indices(summary_words, tracked_phrases)
        summary_kw_density = len(s_covered) / summary_len
        if (
            summary_len >= MIN_WORDS_FOR_AGGREGATE_DENSITY
            and s_hits >= 4
            and summary_kw_density > MAX_SUMMARY_KEYWORD_DENSITY
        ):
            _add_alert(
                KeywordStuffingAlert(
                    kind="density",
                    scope="summary",
                    term=None,
                    count=s_hits,
                    density=round(summary_kw_density, 4),
                    severity="violation",
                    message=(
                        f"densidad global de keywords excesiva en resumen: "
                        f"{summary_kw_density:.0%} (máximo {MAX_SUMMARY_KEYWORD_DENSITY:.0%})"
                    ),
                )
            )
        elif (
            summary_len >= MIN_WORDS_FOR_AGGREGATE_DENSITY
            and s_hits >= 4
            and summary_kw_density > 0.30
        ):
            _add_alert(
                KeywordStuffingAlert(
                    kind="density",
                    scope="summary",
                    term=None,
                    count=s_hits,
                    density=round(summary_kw_density, 4),
                    severity="warning",
                    message=(
                        f"alerta de densidad elevada de keywords en resumen: "
                        f"{summary_kw_density:.0%}"
                    ),
                )
            )

    bullets_kw_density = 0.0
    bullets_len = len(all_bullets_words)
    if bullets_len and tracked_phrases:
        b_all_covered, b_all_hits = _covered_keyword_indices(
            all_bullets_words, tracked_phrases
        )
        bullets_kw_density = len(b_all_covered) / bullets_len
        if (
            bullets_len >= MIN_WORDS_FOR_AGGREGATE_DENSITY
            and b_all_hits >= 6
            and bullets_kw_density > MAX_BULLETS_KEYWORD_DENSITY
        ):
            _add_alert(
                KeywordStuffingAlert(
                    kind="density",
                    scope="bullet",
                    term=None,
                    count=b_all_hits,
                    density=round(bullets_kw_density, 4),
                    severity="violation",
                    message=(
                        f"densidad global de keywords excesiva en bullets: "
                        f"{bullets_kw_density:.0%} (máximo {MAX_BULLETS_KEYWORD_DENSITY:.0%})"
                    ),
                )
            )
        elif (
            bullets_len >= MIN_WORDS_FOR_AGGREGATE_DENSITY
            and b_all_hits >= 6
            and bullets_kw_density > 0.25
        ):
            _add_alert(
                KeywordStuffingAlert(
                    kind="density",
                    scope="bullet",
                    term=None,
                    count=b_all_hits,
                    density=round(bullets_kw_density, 4),
                    severity="warning",
                    message=(
                        f"alerta de densidad elevada de keywords en bullets: "
                        f"{bullets_kw_density:.0%}"
                    ),
                )
            )

    violations = [a.message for a in alerts if a.severity == "violation"]
    warnings = [a.message for a in alerts if a.severity == "warning"]

    return KeywordStuffingReport(
        alerts=alerts,
        violations=violations,
        warnings=warnings,
        summary_keyword_density=round(summary_kw_density, 4),
        bullets_keyword_density=round(bullets_kw_density, 4),
        term_counts=term_counts_out,
    )


BASIC_SKILL_OVERSTATEMENT_TERMS = (
    "experto",
    "experta",
    "expertos",
    "expertas",
    "expert",
    "expertise",
    "avanzado",
    "avanzada",
    "avanzados",
    "avanzadas",
    "advanced",
    "arquitecto",
    "arquitecta",
    "architect",
    "architected",
    "lidero",
    "lidere",
    "liderar",
    "liderando",
    "liderazgo",
    "led",
    "spearheaded",
    "headed",
    "maestria",
    "mastery",
    "mastered",
    "senior",
    "sr",
    "principal",
    "staff",
    "especialista",
    "specialist",
    "referente",
    "authority",
    "profundo",
    "profunda",
    "in-depth",
    "deep expertise",
    "dirigio",
    "dirigi",
    "mentoreo",
    "mentoree",
    "mentored",
)

BASIC_QUALIFIER_TERMS = (
    "basico",
    "basica",
    "basicos",
    "basicas",
    "basic",
    "basics",
    "nociones",
    "inicial",
    "introductorio",
    "introductoria",
    "elementary",
    "foundational",
    "familiaridad",
    "familiarity",
    "fundamentos",
)

_CLAUSE_SPLIT_RE = re.compile(r"[.;!?\n]+")


def _fold_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _tokenize_folded_words(text: str) -> list[str]:
    folded = _fold_accents(unicodedata.normalize("NFKC", text)).casefold()
    folded = re.sub(r"[^\w\s+#./-]", " ", folded)
    tokens: list[str] = []
    for raw in re.findall(r"[\w+#./-]+", folded):
        cleaned = raw.strip(".,/-")
        if cleaned:
            tokens.append(cleaned)
    return tokens


def _phrase_spans(
    tokens: list[str],
    phrase_words: list[str],
) -> list[tuple[int, int]]:
    step = len(phrase_words)
    if not step or step > len(tokens):
        return []
    spans: list[tuple[int, int]] = []
    limit = len(tokens) - step + 1
    for idx in range(limit):
        if tokens[idx : idx + step] == phrase_words:
            spans.append((idx, idx + step - 1))
    return spans


def _span_distance(a: tuple[int, int], b: tuple[int, int]) -> int:
    if a[1] < b[0]:
        return b[0] - a[1]
    if b[1] < a[0]:
        return a[0] - b[1]
    return 0


def _term_spans_in_tokens(
    tokens: list[str],
    terms: tuple[str, ...] | list[str],
) -> list[tuple[str, tuple[int, int]]]:
    found: list[tuple[str, tuple[int, int]]] = []
    for term in terms:
        phrase_words = _tokenize_folded_words(term)
        if not phrase_words:
            continue
        for span in _phrase_spans(tokens, phrase_words):
            found.append((term, span))
    return found


def _basic_skill_violations(
    cv: TailoredCV,
    normalized: NormalizedProfile,
) -> list[str]:
    basic_skills = [
        skill
        for skill in normalized.profile.skill_entries
        if skill.proficiency == "basic"
    ]
    if not basic_skills:
        return []

    violations: list[str] = []
    seen_messages: set[str] = set()

    def _add_violation(msg: str) -> None:
        if msg not in seen_messages:
            seen_messages.add(msg)
            violations.append(msg)

    skill_terms_by_id: dict[str, list[str]] = {}
    for skill in basic_skills:
        key = skill.id or skill.name
        terms = [skill.name, *skill.synonyms]
        skill_terms_by_id[key] = [term for term in terms if term and term.strip()]

    for group in cv.skills:
        cat_tokens = _tokenize_folded_words(group.category)
        cat_claims = _term_spans_in_tokens(cat_tokens, BASIC_SKILL_OVERSTATEMENT_TERMS)
        cat_qualifiers = _term_spans_in_tokens(cat_tokens, BASIC_QUALIFIER_TERMS)

        for skill in basic_skills:
            terms = skill_terms_by_id[skill.id or skill.name]
            group_has_basic_skill = (
                skill.id is not None and skill.id in group.source_skill_ids
            )
            for item in group.items:
                item_tokens = _tokenize_folded_words(item)
                if not _term_spans_in_tokens(item_tokens, terms):
                    continue
                group_has_basic_skill = True
                item_claims = _term_spans_in_tokens(
                    item_tokens, BASIC_SKILL_OVERSTATEMENT_TERMS
                )
                item_qualifiers = _term_spans_in_tokens(
                    item_tokens, BASIC_QUALIFIER_TERMS
                )
                if item_claims and not item_qualifiers:
                    claim_label = item_claims[0][0]
                    _add_violation(
                        f"la skill '{skill.name}' tiene nivel 'basic' en el perfil y "
                        f"no puede redactarse con afirmaciones de dominio avanzado o "
                        f"liderazgo ('{claim_label}') en skills ('{item}')"
                    )
            if group_has_basic_skill and cat_claims and not cat_qualifiers:
                claim_label = cat_claims[0][0]
                _add_violation(
                    f"la skill '{skill.name}' tiene nivel 'basic' en el perfil y "
                    f"no puede incluirse bajo una categoría de dominio avanzado o "
                    f"liderazgo ('{group.category}', término '{claim_label}')"
                )

    narrative_units: list[tuple[str, str, set[str]]] = []
    if cv.summary.strip():
        narrative_units.append(("el resumen", cv.summary, set(cv.summary_source_ids)))
    for role in cv.experience:
        loc = f"la experiencia '{role.company}'"
        for b_idx, bullet in enumerate(role.bullets, start=1):
            src_ids = (
                set(bullet.source_ids) if isinstance(bullet, TailoredBullet) else set()
            )
            narrative_units.append(
                (f"{loc} (bullet #{b_idx})", bullet_text(bullet), src_ids)
            )
    for project in cv.projects:
        loc = f"el proyecto '{project.name}'"
        if project.description and project.description.strip():
            narrative_units.append((f"{loc} (descripción)", project.description, set()))
        for b_idx, bullet in enumerate(project.bullets, start=1):
            src_ids = (
                set(bullet.source_ids) if isinstance(bullet, TailoredBullet) else set()
            )
            narrative_units.append(
                (f"{loc} (bullet #{b_idx})", bullet_text(bullet), src_ids)
            )

    for location, text, unit_source_ids in narrative_units:
        for clause in _CLAUSE_SPLIT_RE.split(text):
            cleaned_clause = clause.strip()
            if not cleaned_clause:
                continue
            tokens = _tokenize_folded_words(cleaned_clause)
            if not tokens:
                continue
            claim_spans = _term_spans_in_tokens(tokens, BASIC_SKILL_OVERSTATEMENT_TERMS)
            if not claim_spans:
                continue
            qualifier_spans = _term_spans_in_tokens(tokens, BASIC_QUALIFIER_TERMS)

            for skill in basic_skills:
                terms = skill_terms_by_id[skill.id or skill.name]
                skill_spans = _term_spans_in_tokens(tokens, terms)
                cites_basic_skill = bool(skill.id and skill.id in unit_source_ids)

                if skill_spans:
                    for _, s_span in skill_spans:
                        has_basic_qualifier = any(
                            _span_distance(s_span, q_span) <= 3
                            for _, q_span in qualifier_spans
                        )
                        if has_basic_qualifier:
                            continue
                        for claim_term, c_span in claim_spans:
                            if _span_distance(s_span, c_span) <= 7:
                                _add_violation(
                                    f"la skill '{skill.name}' tiene nivel 'basic' en "
                                    f"el perfil y no puede redactarse con afirmaciones "
                                    f"de dominio avanzado o liderazgo ('{claim_term}') "
                                    f"en {location}"
                                )
                                break
                elif cites_basic_skill and not qualifier_spans:
                    claim_term = claim_spans[0][0]
                    _add_violation(
                        f"la skill '{skill.name}' tiene nivel 'basic' en el perfil y "
                        f"no puede redactarse con afirmaciones de dominio avanzado o "
                        f"liderazgo ('{claim_term}') en {location}"
                    )

    return violations


def _match_profile_experience(
    item: Any,
    experiences: list[Any],
) -> Any | None:
    company = _normalize(item.company)
    company_roles = [
        role
        for role in experiences
        if company in _variants(role.company, role.company_en)
    ]
    title_roles = [
        role
        for role in company_roles
        if _normalize(item.title) in _variants(role.title, role.title_en)
    ]
    if not title_roles:
        return None
    if getattr(item, "source_experience_id", None):
        by_id = next(
            (role for role in title_roles if role.id == item.source_experience_id),
            None,
        )
        if by_id is not None:
            return by_id
    by_dates = next(
        (
            role
            for role in title_roles
            if not _mismatch(item.start, role.start) and not _mismatch(item.end, role.end)
        ),
        None,
    )
    return by_dates or title_roles[0]


def _match_profile_project(
    item: Any,
    projects: list[Any],
) -> Any | None:
    name_matches = [
        proj
        for proj in projects
        if _normalize(item.name) in _variants(proj.name, proj.name_en)
    ]
    if not name_matches:
        return None
    if getattr(item, "source_project_id", None):
        by_id = next(
            (proj for proj in name_matches if proj.id == item.source_project_id),
            None,
        )
        if by_id is not None:
            return by_id
    return name_matches[0]


def _collect_provenance_violations(
    cv: TailoredCV,
    profile: Profile | NormalizedProfile,
    *,
    schema: ResolvedSchema | None = None,
    require_traceability: bool = False,
) -> list[str]:
    normalized = (
        profile
        if isinstance(profile, NormalizedProfile)
        else normalize_profile(profile)
    )
    violations: list[str] = []

    summary_enabled = schema is None or schema.has_section("summary")
    for sid in cv.summary_source_ids:
        if sid == "summary_base" and normalized.profile.summary_base.strip():
            continue
        if sid not in normalized.id_index:
            violations.append(
                f"source_id inexistente en summary_source_ids: '{sid}'"
            )
    if (
        require_traceability
        and summary_enabled
        and cv.summary.strip()
        and normalized.id_index
        and not cv.summary_source_ids
    ):
        violations.append(
            "el resumen debe citar al menos un source_id en summary_source_ids"
        )

    for item in cv.experience:
        matched_role = _match_profile_experience(item, normalized.profile.experience)

        if item.source_experience_id is not None:
            src_exp = normalized.get(item.source_experience_id)
            if src_exp is None:
                violations.append(
                    f"source_experience_id inexistente en experiencia "
                    f"'{item.company}': '{item.source_experience_id}'"
                )
            elif src_exp.kind != "experience":
                violations.append(
                    f"source_experience_id '{item.source_experience_id}' en "
                    f"experiencia '{item.company}' no corresponde a una experiencia"
                )
            elif (
                matched_role is not None
                and matched_role.id != item.source_experience_id
            ):
                violations.append(
                    f"contaminación cruzada en experiencia '{item.company}': "
                    f"source_experience_id '{item.source_experience_id}' pertenece "
                    f"a otra experiencia"
                )
        elif require_traceability:
            violations.append(
                f"la experiencia '{item.company} - {item.title}' debe declarar "
                f"source_experience_id"
            )

        owner_exp = matched_role
        if owner_exp is None and item.source_experience_id is not None:
            owner_exp = next(
                (
                    exp
                    for exp in normalized.profile.experience
                    if exp.id == item.source_experience_id
                ),
                None,
            )

        allowed_exp_ids: set[str] = set()
        if owner_exp is not None:
            if owner_exp.id:
                allowed_exp_ids.add(owner_exp.id)
            for resp in owner_exp.responsibilities:
                if resp.id:
                    allowed_exp_ids.add(resp.id)
            for ach in owner_exp.achievements:
                if ach.id:
                    allowed_exp_ids.add(ach.id)

        for b_idx, bullet in enumerate(item.bullets, start=1):
            if not isinstance(bullet, TailoredBullet):
                if require_traceability:
                    violations.append(
                        f"el bullet #{b_idx} de experiencia '{item.company}' debe "
                        f"ser TailoredBullet con source_ids"
                    )
                continue

            if require_traceability and not bullet.source_ids:
                violations.append(
                    f"el bullet #{b_idx} de experiencia '{item.company}' debe "
                    f"citar al menos un source_id"
                )

            for sid in bullet.source_ids:
                src_item = normalized.get(sid)
                if src_item is None:
                    violations.append(
                        f"source_id inexistente en bullet #{b_idx} de "
                        f"'{item.company}': '{sid}'"
                    )
                    continue
                if owner_exp is not None and sid not in allowed_exp_ids:
                    if src_item.kind == "experience" or (
                        src_item.parent_id is not None
                        and src_item.parent_id != owner_exp.id
                    ):
                        other_exp = (
                            src_item.id
                            if src_item.kind == "experience"
                            else src_item.parent_id
                        )
                        violations.append(
                            f"contaminación cruzada en experiencia '{item.company}' "
                            f"({owner_exp.id}): el bullet #{b_idx} cita '{sid}' "
                            f"perteneciente a '{other_exp}'"
                        )
                    else:
                        violations.append(
                            f"source_id '{sid}' en bullet #{b_idx} de "
                            f"'{item.company}' ({owner_exp.id}) no pertenece a "
                            f"esa experiencia"
                        )

    for item in cv.projects:
        matched_proj = _match_profile_project(item, normalized.profile.projects)

        if item.source_project_id is not None:
            src_proj = normalized.get(item.source_project_id)
            if src_proj is None:
                violations.append(
                    f"source_project_id inexistente en proyecto '{item.name}': "
                    f"'{item.source_project_id}'"
                )
            elif src_proj.kind != "project":
                violations.append(
                    f"source_project_id '{item.source_project_id}' en proyecto "
                    f"'{item.name}' no corresponde a un proyecto"
                )
            elif (
                matched_proj is not None
                and matched_proj.id != item.source_project_id
            ):
                violations.append(
                    f"contaminación cruzada en proyecto '{item.name}': "
                    f"source_project_id '{item.source_project_id}' pertenece a "
                    f"otro proyecto"
                )
        elif require_traceability:
            violations.append(
                f"el proyecto '{item.name}' debe declarar source_project_id"
            )

        owner_proj_id = (
            matched_proj.id
            if matched_proj is not None
            else item.source_project_id
        )

        for b_idx, bullet in enumerate(item.bullets, start=1):
            if not isinstance(bullet, TailoredBullet):
                if require_traceability:
                    violations.append(
                        f"el bullet #{b_idx} del proyecto '{item.name}' debe "
                        f"ser TailoredBullet con source_ids"
                    )
                continue

            if require_traceability and not bullet.source_ids:
                violations.append(
                    f"el bullet #{b_idx} del proyecto '{item.name}' debe citar "
                    f"al menos un source_id"
                )

            for sid in bullet.source_ids:
                src_item = normalized.get(sid)
                if src_item is None:
                    violations.append(
                        f"source_id inexistente en bullet #{b_idx} del proyecto "
                        f"'{item.name}': '{sid}'"
                    )
                    continue
                if owner_proj_id is not None and sid != owner_proj_id:
                    if src_item.kind == "skill" and any(
                        skill.id == sid and owner_proj_id in skill.evidence_ids
                        for skill in normalized.profile.skill_entries
                    ):
                        continue
                    violations.append(
                        f"contaminación cruzada en proyecto '{item.name}' "
                        f"({owner_proj_id}): el bullet #{b_idx} cita '{sid}' "
                        f"que no pertenece a ese proyecto"
                    )

    for group in cv.skills:
        for sid in group.source_skill_ids:
            src_skill = normalized.get(sid)
            if src_skill is None:
                violations.append(
                    f"source_skill_id inexistente en grupo '{group.category}': '{sid}'"
                )
            elif src_skill.kind != "skill":
                violations.append(
                    f"source_skill_id '{sid}' en grupo '{group.category}' no "
                    f"corresponde a una skill"
                )
        if (
            require_traceability
            and normalized.profile.skill_entries
            and not group.source_skill_ids
        ):
            violations.append(
                f"el grupo de skills '{group.category}' debe citar al menos un "
                f"source_skill_id"
            )

    violations.extend(_basic_skill_violations(cv, normalized))
    return violations


def validate_provenance(
    cv: TailoredCV,
    profile: Profile | NormalizedProfile,
    *,
    schema: ResolvedSchema | None = None,
    require_traceability: bool = False,
) -> None:
    """Valida procedencia por source_ids, aislamiento entre experiencias y skills básicas."""
    violations = _collect_provenance_violations(
        cv,
        profile,
        schema=schema,
        require_traceability=require_traceability,
    )
    if violations:
        detail = "\n".join(f"- {item}" for item in violations)
        raise ProfileMismatchError(
            "El CV no cumple las reglas de procedencia:\n" + detail
        )


def validate_against_profile(
    cv: TailoredCV,
    profile: Profile,
    job_description: str,
    *,
    allow_unsupported_skills: bool = False,
    schema: ResolvedSchema | None = None,
    keyword_analysis: KeywordAnalysis | None = None,
    match_report: MatchReport | None = None,
    normalized_profile: NormalizedProfile | None = None,
    require_traceability: bool = False,
) -> None:
    """Rechaza datos inventados, keywords missing/stuffing y gaps mal reportados."""
    effective_keywords = keyword_analysis or (
        match_report.keyword_analysis if match_report is not None else None
    )
    violations: list[str] = []

    if schema is not None:
        for key in SECTION_KEYS:
            if schema.has_section(key):
                continue
            value = getattr(cv, key)
            has_content = bool(value.strip()) if isinstance(value, str) else bool(value)
            if has_content:
                violations.append(
                    f"la sección '{key}' fue desactivada y debe quedar vacía"
                )

    pool = _skill_pool(profile)

    for item in cv.experience:
        company = _normalize(item.company)
        company_roles = [
            role
            for role in profile.experience
            if company in _variants(role.company, role.company_en)
        ]
        if not company_roles:
            violations.append(f"empresa no presente en el perfil: '{item.company}'")
            continue
        title_roles = [
            role
            for role in company_roles
            if _normalize(item.title) in _variants(role.title, role.title_en)
        ]
        role = None
        if title_roles:
            if item.source_experience_id:
                role = next(
                    (r for r in title_roles if r.id == item.source_experience_id),
                    None,
                )
            if role is None:
                role = next(
                    (
                        r
                        for r in title_roles
                        if not _mismatch(item.start, r.start)
                        and not _mismatch(item.end, r.end)
                    ),
                    title_roles[0],
                )
        if role is None:
            violations.append(
                f"título no coincide con el perfil para '{item.company}': '{item.title}'"
            )
            continue
        both_ongoing = (
            _date_status(role.end, none_is_ongoing=True) == "ongoing"
            and _date_status(item.end, none_is_ongoing=True) == "ongoing"
        )
        if both_ongoing:
            item.end = None
        for label, cv_value, profile_value in (
            ("fecha de inicio", item.start, role.start),
            ("fecha de fin", item.end, role.end),
            ("ubicación", item.location, role.location),
        ):
            if label == "fecha de fin" and both_ongoing:
                continue
            if _mismatch(cv_value, profile_value):
                violations.append(
                    f"{label} no coincide con el perfil para '{item.company}': "
                    f"'{cv_value}'"
                )

    for item in cv.projects:
        project = next(
            (
                entry
                for entry in profile.projects
                if _normalize(item.name) in _variants(entry.name, entry.name_en)
            ),
            None,
        )
        if project is None:
            violations.append(f"proyecto no presente en el perfil: '{item.name}'")
            continue
        if item.link is not None and item.link.strip():
            if project.link is None or _url_key(item.link) != _url_key(project.link):
                violations.append(
                    f"link de proyecto no coincide con el perfil: '{item.name}'"
                )
        elif project.link and project.link.strip():
            item.link = project.link.strip()
        for technology in item.technologies:
            if not _matches_pool(technology, pool):
                violations.append(
                    f"tecnología de proyecto no respaldada por el perfil: "
                    f"'{technology}'"
                )

    for item in cv.education:
        entry = next(
            (
                entry
                for entry in profile.education
                if _normalize(item.institution)
                in _variants(entry.institution, entry.institution_en)
            ),
            None,
        )
        if entry is None:
            violations.append(
                f"institución educativa no presente en el perfil: '{item.institution}'"
            )
            continue
        if _mismatch_variants(
            item.degree, _variants(entry.degree, entry.degree_en)
        ):
            violations.append(
                f"grado académico no coincide con el perfil: '{item.institution}'"
            )
        for label, cv_value, profile_value in (
            ("fechas de educación", item.dates, entry.dates),
            ("ubicación de educación", item.location, entry.location),
        ):
            if _mismatch(cv_value, profile_value):
                violations.append(
                    f"{label} no coincide con el perfil: '{item.institution}'"
                )

    for item in cv.certifications:
        entry = next(
            (
                entry
                for entry in profile.certifications
                if _normalize(item.name) in _variants(entry.name, entry.name_en)
            ),
            None,
        )
        if entry is None:
            violations.append(
                f"certificación no presente en el perfil: '{item.name}'"
            )
            continue
        if _mismatch_variants(
            item.issuer, _variants(entry.issuer, entry.issuer_en)
        ):
            violations.append(
                f"emisor de certificación no coincide con el perfil: '{item.name}'"
            )
        if _mismatch(item.date, entry.date):
            violations.append(
                f"fecha de certificación no coincide con el perfil: '{item.name}'"
            )
        if item.link is not None and item.link.strip():
            if entry.link is None or _url_key(item.link) != _url_key(entry.link):
                violations.append(
                    f"link de certificación no coincide con el perfil: '{item.name}'"
                )
        elif entry.link and entry.link.strip():
            item.link = entry.link.strip()

    for item in cv.references:
        entry = next(
            (
                entry
                for entry in profile.references
                if _normalize(item.name) == _normalize(entry.name)
            ),
            None,
        )
        if entry is None:
            violations.append(
                f"referencia no presente en el perfil: '{item.name}'"
            )
            continue
        if _mismatch_variants(item.role, _variants(entry.role, entry.role_en)):
            violations.append(
                f"rol de referencia no coincide con el perfil: '{item.name}'"
            )
        if _mismatch_variants(
            item.company, _variants(entry.company, entry.company_en)
        ):
            violations.append(
                f"empresa de referencia no coincide con el perfil: '{item.name}'"
            )
        if _mismatch(item.contact, entry.contact):
            violations.append(
                f"contacto de referencia no coincide con el perfil: '{item.name}'"
            )

    skills_enabled = schema is None or schema.has_section("skills")
    if allow_unsupported_skills:
        for group in cv.skills:
            group.items = [
                skill for skill in group.items if _matches_pool(skill, pool)
            ]
        cv.skills = [group for group in cv.skills if group.items]
        if skills_enabled and not cv.skills:
            violations.append("ningún grupo de skills quedó respaldado por el perfil")
    else:
        for group in cv.skills:
            for skill in group.items:
                if not _matches_pool(skill, pool):
                    violations.append(
                        f"skill no respaldada por el perfil: '{skill}'"
                    )

    profile_percentages = _percentages(profile.model_dump_json())
    for percentage in sorted(_percentages(_raw_cv_text(cv)) - profile_percentages):
        violations.append(
            f"porcentaje no respaldado por el perfil: '{percentage}%'"
        )

    violations.extend(_filler_violations(cv))
    violations.extend(_education_present_violations(cv, profile))
    if schema is None or schema.has_section("summary"):
        violations.extend(_summary_source_violations(cv, profile))

    normalized_job = _normalize(job_description)
    normalized_cv = _cv_text(cv)
    missing_norm = (
        {_normalize(kw) for kw in effective_keywords.missing if _normalize(kw)}
        if effective_keywords is not None
        else set()
    )
    semantic_norm = (
        {_normalize(kw) for kw in effective_keywords.semantic if _normalize(kw)}
        if effective_keywords is not None
        else set()
    )

    matched_keywords: list[str] = []
    for keyword in cv.ats_keywords_matched:
        normalized_keyword = _normalize(keyword)
        if not normalized_keyword:
            continue
        if normalized_keyword in missing_norm:
            violations.append(
                f"keyword sin evidencia (missing) reportada en ats_keywords_matched: '{keyword}'"
            )
            continue
        if normalized_keyword in semantic_norm:
            continue
        if (
            _contains_term(normalized_job, normalized_keyword)
            and _contains_term(normalized_cv, normalized_keyword)
        ):
            matched_keywords.append(keyword)

    if not matched_keywords:
        violations.append("ninguna keyword reportada aparece textualmente en el CV")
    cv.ats_keywords_matched = matched_keywords

    for gap in cv.gaps:
        normalized_gap = _normalize(gap)
        if normalized_gap and _contains_term(normalized_cv, normalized_gap):
            violations.append(f"el gap aparece en el CV: '{gap}'")

    if effective_keywords is not None:
        for missing_kw in effective_keywords.missing:
            norm_missing = _normalize(missing_kw)
            if norm_missing and _contains_term(normalized_cv, norm_missing):
                violations.append(
                    f"keyword sin evidencia ('missing') aparece en el CV: '{missing_kw}'"
                )

        if semantic_norm:
            for sem_kw in effective_keywords.semantic:
                norm_sem = _normalize(sem_kw)
                if not norm_sem:
                    continue
                for proj in cv.projects:
                    if any(_normalize(tech) == norm_sem for tech in proj.technologies):
                        violations.append(
                            f"keyword semántica ('semantic') no puede afirmarse como "
                            f"tecnología de proyecto: '{sem_kw}'"
                        )
                if allow_unsupported_skills:
                    for group in cv.skills:
                        group.items = [
                            item for item in group.items if _normalize(item) != norm_sem
                        ]
                    cv.skills = [group for group in cv.skills if group.items]
                else:
                    for group in cv.skills:
                        if any(_normalize(item) == norm_sem for item in group.items):
                            violations.append(
                                f"keyword semántica ('semantic') no puede afirmarse "
                                f"como skill: '{sem_kw}'"
                            )

    stuffing_report = detect_keyword_stuffing(
        cv,
        keyword_analysis=effective_keywords,
        profile=profile,
    )
    violations.extend(stuffing_report.violations)
    violations.extend(
        _collect_provenance_violations(
            cv,
            normalized_profile if normalized_profile is not None else profile,
            schema=schema,
            require_traceability=require_traceability,
        )
    )

    if violations:
        detail = "\n".join(f"- {item}" for item in violations)
        raise ProfileMismatchError(
            "El CV no cumple las reglas de contenido:\n" + detail
        )


def filter_keywords_to_cv(cv: TailoredCV) -> TailoredCV:
    """Deja solo las keywords que siguen apareciendo en el CV renderizado."""
    normalized_cv = _cv_text(cv)
    cv.ats_keywords_matched = [
        keyword
        for keyword in cv.ats_keywords_matched
        if _contains_term(normalized_cv, _normalize(keyword))
    ]
    return cv


def _company_context(company: CompanyBrief) -> str:
    lines = [f"Nombre: {company.name}"]
    if company.url:
        lines.append(f"Sitio: {company.url}")
    if company.researched:
        if company.facts:
            lines.append("Datos verificados del sitio:")
            lines.extend(f"- {fact}" for fact in company.facts)
        if company.summary_angle:
            lines.append(f"Ángulo sugerido: {company.summary_angle}")
        if not company.facts and not company.summary_angle:
            lines.append(
                "Datos del sitio: sin hechos verificables. No inventes "
                "información de la empresa."
            )
    else:
        lines.append(
            "Datos del sitio: no disponibles. No inventes información de la empresa."
        )
    return "\n<empresa>\n" + "\n".join(lines) + "\n</empresa>\n\n"


def _keyword_taxonomy_context(keyword_analysis: KeywordAnalysis) -> str:
    has_any = any(
        (
            keyword_analysis.exact,
            keyword_analysis.equivalent,
            keyword_analysis.semantic,
            keyword_analysis.missing,
        )
    )
    if not has_any:
        return ""

    def _format_equivalent_items() -> str:
        formatted: list[str] = []
        for kw in keyword_analysis.equivalent:
            ev_ids = keyword_analysis.evidence_for(kw)
            if ev_ids:
                formatted.append(f"{kw} [evidence_ids: {', '.join(ev_ids)}]")
            else:
                formatted.append(kw)
        return ", ".join(formatted)

    lines = [
        "Clasificación estricta de keywords del puesto (seguí estas reglas sin excepciones):"
    ]
    if keyword_analysis.exact:
        lines.append(
            "- Exactas (`exact`) — incorporalas de forma natural en resumen, bullets "
            f"o skills donde correspondan: {', '.join(keyword_analysis.exact)}"
        )
    if keyword_analysis.equivalent:
        lines.append(
            "- Equivalentes (`equivalent`) — incorporá el término del puesto respaldado "
            f"por sus `evidence_ids` del perfil: {_format_equivalent_items()}"
        )
    if keyword_analysis.semantic:
        lines.append(
            "- Semánticas (`semantic`) — USAR SOLO COMO CONTEXTO; PROHIBIDO afirmarlas "
            f"como skill propia, tecnología de proyecto o experiencia directa: {', '.join(keyword_analysis.semantic)}"
        )
    if keyword_analysis.missing:
        lines.append(
            "- Faltantes (`missing`) — SIN EVIDENCIA; JAMÁS las afirmes ni las incluyas "
            f"en el CV generado (reportalas solo en `gaps`): {', '.join(keyword_analysis.missing)}"
        )
    lines.append(
        "- Anti-stuffing: integrá las keywords permitidas de manera orgánica sin "
        "repetir términos ni saturar el resumen o los bullets."
    )
    return "\n<taxonomia_keywords>\n" + "\n".join(lines) + "\n</taxonomia_keywords>\n\n"


def _audit_fix_context(fix_request: AuditFixRequest | None) -> str:
    """Formatea las instrucciones de autocorrección post-auditoría para el prompt."""
    if fix_request is None:
        return ""
    lines: list[str] = [
        "La auditoría previa detectó hallazgos críticos que debés corregir en esta regeneración:",
        "- Corregí todos los puntos listados abajo manteniendo estricta fidelidad al perfil.",
        "- NO inventes empresas, cargos, fechas, métricas, tecnologías ni skills ausentes en <perfil>.",
        "- Preservá los `source_ids` válidos y el aislamiento por experiencia.",
    ]
    if fix_request.instructions:
        for item in fix_request.instructions:
            cleaned = item.strip()
            if cleaned:
                lines.append(f"- {cleaned}")
    else:
        for issue in fix_request.issues:
            fix = issue.suggested_fix.strip()
            detail = f" -> Corrección: {fix}" if fix else ""
            lines.append(
                f"- [{issue.category} @ {issue.location}] {issue.explanation}{detail}"
            )
    return f"\n<correccion_auditoria intento=\"{fix_request.attempt}\">\n" + "\n".join(lines) + "\n</correccion_auditoria>\n\n"


def build_user_prompt(
    job_description: str,
    profile: Profile,
    lang: Literal["es", "en"] | None = None,
    company: CompanyBrief | None = None,
    schema: ResolvedSchema | None = None,
    keyword_analysis: KeywordAnalysis | None = None,
    match_report: MatchReport | None = None,
    fix_request: AuditFixRequest | None = None,
) -> str:
    active_schema = schema or resolve_schema("it")
    effective_keywords = keyword_analysis or (
        match_report.keyword_analysis if match_report is not None else None
    )
    if lang == "es":
        language_instruction = "Forzá el idioma del CV en español (lang = \"es\")."
    elif lang == "en":
        language_instruction = "Forzá el idioma del CV en inglés (lang = \"en\")."
    else:
        language_instruction = (
            "Detectá el idioma de la descripción del puesto y usalo para todo el CV."
        )

    company_block = _company_context(company) if company is not None else ""
    taxonomy_block = (
        _keyword_taxonomy_context(effective_keywords)
        if effective_keywords is not None
        else ""
    )
    fix_block = _audit_fix_context(fix_request)
    disabled = [key for key in SECTION_KEYS if not active_schema.has_section(key)]
    schema_lines = [
        f"Esquema activo: {active_schema.name} ({active_schema.id})",
        "Secciones habilitadas: " + ", ".join(active_schema.sections),
    ]
    if disabled:
        schema_lines.append(
            "Secciones desactivadas (devolver vacías): " + ", ".join(disabled)
        )
    schema_block = "<esquema>\n" + "\n".join(schema_lines) + "\n</esquema>\n\n"

    focus_instruction = (
        "Elegí proyectos y tecnologías que cubran las tecnologías del puesto."
        if active_schema.id == "it"
        else (
            "Enfocá el CV en responsabilidades prácticas, atención al cliente, "
            "herramientas administrativas/operativas y habilidades concretas "
            "del puesto respaldadas por el perfil."
        )
    )
    summary_instruction = (
        "El resumen (3 a 5 líneas) debe conectar cualidades respaldadas por "
        "`summary_base` con la experiencia laboral: rol o especialidad, nivel "
        "o tipo de experiencia, las 4 o 5 tecnologías más relevantes para el "
        "puesto que figuren en `summary_base` (nunca tecnologías ausentes "
        "allí), un dato concreto de qué construiste y para quién, y el "
        "objetivo profesional; sumá un diferencial breve si entra."
        if active_schema.id == "it"
        else (
            "El resumen (3 a 5 líneas) debe conectar cualidades respaldadas "
            "por `summary_base` con la experiencia laboral: perfil o área de "
            "interés, experiencia práctica o formación relevante, cualidades "
            "demostradas en el trabajo, las 3 o 4 habilidades o herramientas "
            "clave del puesto que figuren en `summary_base`, y el objetivo "
            "laboral."
        )
    )

    return f"""Adaptá el CV para el puesto.

{schema_block}<perfil>
{redact_profile_json_for_llm(profile)}
</perfil>

<descripcion_puesto>
{job_description.strip()}
</descripcion_puesto>

{company_block}{taxonomy_block}{fix_block}{language_instruction}
Seleccioná solo experiencia, proyectos, educación, certificaciones, idiomas y
referencias que existan en el perfil y correspondan a las secciones habilitadas.
Si una sección figura como desactivada en <esquema>, devolvela vacía ([] o "" en
summary). Si el CV queda en inglés, usá los campos `*_en` del perfil (empresa,
título, proyecto, grado, institución, certificación, referencia e idioma) cuando
existan; si no, mantené el valor base. Copiá sin cambios fechas, ubicaciones,
contactos y links.
{focus_instruction}
Redactá `summary` reformulando exclusivamente `summary_base` para el puesto:
podés reordenar y usar el vocabulario de la descripción, pero no agregues
tecnologías, herramientas, métricas, logros, proyectos, empresas ni experiencia
que no estén en `summary_base`. `summary_base` es solo la fuente: redactalo en
3 a 5 líneas (540 caracteres como máximo), sin copiarlo completo.
{summary_instruction}
Adaptá skills y certificaciones/cursos al puesto: como máximo 4 grupos de skills
con hasta 8 ítems, y 3 certificaciones o cursos. Omití lo que no respalde la
descripción.
No uses adjetivos vacíos ni frases de relleno: reemplazalos por hechos y
resultados verificables del perfil.
Si hay <empresa>, personalizá el resumen para esa empresa y explicá por qué el
candidato aporta, usando solo hechos del perfil. No atribuyas al candidato datos
de la empresa ni agregues experiencia que no esté en el perfil.
Si una experiencia o educación ya terminó, describila en pasado; no la presentes
como actual.
El CV completo debe entrar en una sola página A4. Devolvé únicamente el objeto
JSON del CV."""


def tailor_cv(
    job_description: str,
    profile: Profile,
    *,
    provider: str | None = None,
    model: str | None = None,
    lang: Literal["es", "en"] | None = None,
    company: CompanyBrief | None = None,
    schema: ResolvedSchema | None = None,
    client: LLMProvider | None = None,
    keyword_analysis: KeywordAnalysis | None = None,
    match_report: MatchReport | None = None,
    fix_request: AuditFixRequest | None = None,
) -> TailoredCV:
    """Genera y valida el CV; reintenta una vez informando el error de validación."""
    if not job_description.strip():
        raise TailorError("La descripción del puesto está vacía.")
    if lang not in (None, "es", "en"):
        raise TailorError(f"Idioma no soportado: {lang}")

    active_schema = schema or resolve_schema("it")
    enabled_sections = set(active_schema.sections)
    effective_keywords = keyword_analysis or (
        match_report.keyword_analysis if match_report is not None else None
    )

    active_client: LLMProvider
    if client is None:
        try:
            provider_name, model_name = resolve_provider(provider, model)
            active_client = create_provider(provider_name)
        except ProviderError as exc:
            raise TailorError(str(exc)) from exc
    else:
        active_client = client
        provider_name = provider or getattr(client, "name", "custom")
        model_name = model or os.environ.get("CV_MODEL") or DEFAULT_MODELS.get(
            provider_name, "test-model"
        )

    system_prompt = build_system_prompt(active_schema)
    user_prompt = build_user_prompt(
        job_description,
        profile,
        lang,
        company,
        active_schema,
        keyword_analysis=effective_keywords,
        fix_request=fix_request,
    )
    last_error = ""

    for attempt in range(MAX_ATTEMPTS):
        is_final_attempt = attempt == MAX_ATTEMPTS - 1
        try:
            raw = active_client.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=model_name,
                schema=TailoredCV,
                validation_error=last_error if attempt else None,
            )
        except ProviderOutputError as exc:
            last_error = str(exc)
        except ProviderError as exc:
            raise TailorError(
                f"Error del proveedor '{provider_name}': {exc}"
            ) from exc
        else:
            try:
                if is_final_attempt:
                    raw = _strip_disabled_sections(raw, active_schema)
                    raw = _cap_skill_and_certification_lists(raw)
                    if active_schema.has_section("skills"):
                        raw = _ensure_fallback_skills(raw, profile, job_description)
                    if active_schema.has_section("summary"):
                        raw = _clamp_raw_summary(raw)
                        raw = _sanitize_raw_summary(raw, profile, job_description)
                cv = TailoredCV.model_validate(
                    raw,
                    context={"enabled_sections": enabled_sections},
                )
                if lang is not None and cv.lang != lang:
                    raise ProfileMismatchError(
                        f"Se pidió el idioma '{lang}' pero el CV quedó en '{cv.lang}'."
                    )
                validate_against_profile(
                    cv,
                    profile,
                    job_description,
                    allow_unsupported_skills=is_final_attempt,
                    schema=active_schema,
                    keyword_analysis=effective_keywords,
                )
                return cv
            except (ValidationError, ProfileMismatchError) as exc:
                last_error = str(exc)

    raise TailorError(
        f"El modelo '{model_name}' ({provider_name}) no produjo un CV válido tras "
        f"{MAX_ATTEMPTS} intentos. Último error:\n{last_error}"
    )
