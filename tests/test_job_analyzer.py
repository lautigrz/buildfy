from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from src.pipeline import (
    JOB_ANALYSIS_SCHEMA_VERSION,
    JOB_ANALYZER_STAGE,
    JOB_ANALYZER_SYSTEM_PROMPT,
    JOB_ANALYZER_TOOL_NAME,
    JobAnalysis,
    JobRequirement,
    StageCache,
    StageError,
    StageModelConfig,
    analyze_job,
    build_job_analyzer_prompt,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class StubJobClient:
    """Stub de LLMProvider que registra llamadas y devuelve respuestas en cola."""

    def __init__(
        self,
        responses: list[dict[str, Any]],
        *,
        name: str = "openai",
    ) -> None:
        self.name = name
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = "submit_cv",
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model": model,
                "schema": schema,
                "validation_error": validation_error,
                "tool_name": tool_name,
                "tool_description": tool_description,
            }
        )
        if not self._responses:
            raise AssertionError("No hay más respuestas configuradas en StubJobClient.")
        return self._responses.pop(0)


def _it_es_payload() -> dict[str, Any]:
    return {
        "role_title": "Desarrollador Full Stack Junior (Backend Node.js / Java + React)",
        "work_area": "Desarrollo de Software",
        "seniority": "Junior",
        "detected_lang": "es",
        "recommended_schema": "it",
        "responsibilities": [
            "Diseñar y mantener APIs REST con TypeScript sobre Node.js o Java con Spring Boot",
            "Modelar bases de datos relacionales en PostgreSQL",
            "Desarrollar interfaces en React o Angular",
        ],
        "requirements": [
            {
                "id": "req-1",
                "text": "Formación en Tecnicatura en Desarrollo Web, Sistemas o carrera afín",
                "category": "education",
                "priority": "must_have",
                "canonical_terms": ["Desarrollo Web", "Sistemas"],
            },
            {
                "id": "req-2",
                "text": "Experiencia práctica o proyectos reales con TypeScript, Node.js o Java/Spring Boot",
                "category": "technical",
                "priority": "must_have",
                "canonical_terms": ["TypeScript", "Node.js", "Java", "Spring Boot"],
            },
            {
                "id": "req-3",
                "text": "Experiencia con Redis, colas de mensajes (BullMQ o Kafka) o MongoDB",
                "category": "technical",
                "priority": "nice_to_have",
                "canonical_terms": ["Redis", "BullMQ", "Kafka", "MongoDB"],
            },
        ],
        "technical_knowledge": ["APIs REST", "SQL", "Clean Architecture", "SOLID"],
        "soft_skills": ["Trabajo en equipo"],
        "tools_and_technologies": [
            "TypeScript",
            "Node.js",
            "Java",
            "Spring Boot",
            "PostgreSQL",
            "React",
            "Git",
            "Docker",
        ],
        "experience_required": "Experiencia práctica o proyectos reales",
        "education_required": "Tecnicatura en Desarrollo Web, Sistemas o carrera afín",
        "ats_keywords": [
            "TypeScript",
            "Node.js",
            "Java",
            "Spring Boot",
            "PostgreSQL",
            "React",
            "Docker",
        ],
    }


def _general_es_payload() -> dict[str, Any]:
    return {
        "role_title": "Repositor y Auxiliar de Depósito",
        "work_area": "Logística y Supermercado",
        "seniority": "Operativo",
        "detected_lang": "es",
        "recommended_schema": "general",
        "responsibilities": [
            "Realizar la reposición continua de mercadería en góndolas",
            "Controlar fechas de vencimiento y rotación de stock",
            "Colaborar en recepción, clasificación y orden de mercadería en depósito",
        ],
        "requirements": [
            {
                "id": "req-1",
                "text": "Secundario completo con analítico disponible",
                "category": "education",
                "priority": "must_have",
                "canonical_terms": ["Secundario completo"],
            },
            {
                "id": "req-2",
                "text": "Experiencia previa comprobable en reposición o depósito",
                "category": "experience",
                "priority": "must_have",
                "canonical_terms": ["reposición", "control de stock", "depósito"],
            },
            {
                "id": "req-3",
                "text": "Conocimientos básicos de herramientas informáticas (Office / Google Workspace)",
                "category": "technical",
                "priority": "nice_to_have",
                "canonical_terms": ["Microsoft Office", "Google Workspace"],
            },
        ],
        "technical_knowledge": ["Control de stock", "Rotación de mercadería"],
        "soft_skills": ["Trabajo en equipo", "Orden"],
        "tools_and_technologies": ["Zorra manual", "Microsoft Office", "Google Workspace"],
        "experience_required": "Experiencia previa comprobable en reposición o depósito",
        "education_required": "Secundario completo",
        "ats_keywords": ["reposición", "control de stock", "depósito", "turnos rotativos"],
    }


def _it_en_payload() -> dict[str, Any]:
    return {
        "role_title": "Senior Python Backend Engineer",
        "work_area": "Backend Engineering",
        "seniority": "Senior",
        "detected_lang": "en",
        "recommended_schema": "it",
        "responsibilities": [
            "Design and scale distributed REST and gRPC services in Python",
            "Mentor engineers and lead architecture reviews",
        ],
        "requirements": [
            {
                "id": "req-1",
                "text": "5+ years building production APIs with Python and FastAPI",
                "category": "experience",
                "priority": "must_have",
                "canonical_terms": ["Python", "FastAPI"],
            },
            {
                "id": "req-2",
                "text": "Experience with Kubernetes or Terraform",
                "category": "technical",
                "priority": "nice_to_have",
                "canonical_terms": ["Kubernetes", "Terraform"],
            },
        ],
        "technical_knowledge": ["Distributed Systems", "PostgreSQL"],
        "soft_skills": ["Mentorship", "Technical communication"],
        "tools_and_technologies": ["Python", "FastAPI", "PostgreSQL", "Docker"],
        "experience_required": "5+ years",
        "education_required": None,
        "ats_keywords": ["Python", "FastAPI", "PostgreSQL", "Docker"],
    }


def test_analyze_job_parses_real_it_spanish_sample() -> None:
    job_text = (REPO_ROOT / "jobs" / "it-alto-encaje.txt").read_text(encoding="utf-8")
    client = StubJobClient([_it_es_payload()])

    result = analyze_job(job_text, client=client, model="gpt-4o-mini")

    assert result.metrics.stage == JOB_ANALYZER_STAGE
    assert result.metrics.cached is False
    assert result.metrics.attempts == 1
    assert result.metrics.model == "gpt-4o-mini"
    assert result.data.detected_lang == "es"
    assert result.data.recommended_schema == "it"
    assert len(result.data.must_have) == 2
    assert len(result.data.nice_to_have) == 1
    assert [req.id for req in result.data.must_have] == ["req-1", "req-2"]
    assert [req.id for req in result.data.nice_to_have] == ["req-3"]


def test_analyze_job_parses_real_general_spanish_sample() -> None:
    job_text = (REPO_ROOT / "jobs" / "general-alto-encaje.txt").read_text(encoding="utf-8")
    client = StubJobClient([_general_es_payload()])

    result = analyze_job(job_text, client=client, model="gpt-4o-mini")

    assert result.data.detected_lang == "es"
    assert result.data.recommended_schema == "general"
    assert result.data.seniority == "Operativo"
    assert len(result.data.must_have) == 2
    assert len(result.data.nice_to_have) == 1


def test_analyze_job_parses_english_it_job_and_forwards_tool_name() -> None:
    job_text = (
        "Senior Python Backend Engineer\n"
        "We are looking for a Senior Python Backend Engineer with 5+ years "
        "of FastAPI and PostgreSQL experience. Kubernetes is a plus."
    )
    client = StubJobClient([_it_en_payload()], name="anthropic")

    result = analyze_job(job_text, client=client, model="claude-sonnet-4-5")

    assert result.data.detected_lang == "en"
    assert result.data.recommended_schema == "it"
    assert result.data.education_required is None
    assert len(client.calls) == 1
    call = client.calls[0]
    assert call["tool_name"] == JOB_ANALYZER_TOOL_NAME
    assert call["tool_name"] == "submit_job_analysis"
    assert call["schema"] is JobAnalysis
    assert call["system_prompt"] == JOB_ANALYZER_SYSTEM_PROMPT
    assert call["user_prompt"] == build_job_analyzer_prompt(job_text)


def test_job_analysis_strict_forbids_extra_fields_and_duplicate_ids() -> None:
    payload = _it_en_payload()
    payload["unexpected_field"] = "nope"
    with pytest.raises(ValidationError):
        JobAnalysis.model_validate(payload)

    with pytest.raises(ValidationError):
        JobRequirement(
            id="req-1",
            text="Python",
            category="technical",
            priority="must_have",
            extra_key=True,  # type: ignore[call-arg]
        )

    with pytest.raises(ValidationError):
        JobRequirement(
            id="   ",
            text="Python",
            category="technical",
            priority="must_have",
        )

    with pytest.raises(ValidationError):
        JobRequirement(
            id="req-1",
            text="   ",
            category="technical",
            priority="must_have",
        )

    dup_payload = _it_en_payload()
    dup_payload["requirements"] = [
        {
            "id": "req-1",
            "text": "Python",
            "category": "technical",
            "priority": "must_have",
        },
        {
            "id": " req-1 ",
            "text": "FastAPI",
            "category": "technical",
            "priority": "nice_to_have",
        },
    ]
    with pytest.raises(ValidationError, match="duplicados"):
        JobAnalysis.model_validate(dup_payload)


def test_analyze_job_uses_cache_on_repeat_and_bypasses_when_disabled(
    tmp_path: Path,
) -> None:
    job_text = (REPO_ROOT / "jobs" / "it-alto-encaje.txt").read_text(encoding="utf-8")
    cache = StageCache(root=tmp_path)

    first_client = StubJobClient([_it_es_payload()])
    first = analyze_job(job_text, client=first_client, model="gpt-4o-mini", cache=cache)
    assert first.metrics.cached is False
    assert first.metrics.attempts == 1
    assert len(first_client.calls) == 1

    expected_key = StageCache.make_key(
        JOB_ANALYZER_STAGE,
        JOB_ANALYSIS_SCHEMA_VERSION,
        {"job_description": job_text.strip(), "model": "gpt-4o-mini"},
    )
    assert cache.get(JOB_ANALYZER_STAGE, expected_key, JobAnalysis) == first.data

    class NeverCallClient:
        name = "openai"

        def generate(self, **kwargs: Any) -> dict[str, Any]:
            raise AssertionError("No debería invocarse al proveedor cuando hay caché.")

    cached_result = analyze_job(
        job_text,
        client=NeverCallClient(),
        model="gpt-4o-mini",
        cache=cache,
        use_cache=True,
    )
    assert cached_result.metrics.cached is True
    assert cached_result.metrics.attempts == 0
    assert cached_result.data == first.data

    bypass_client = StubJobClient([_it_es_payload()])
    bypass_result = analyze_job(
        job_text,
        client=bypass_client,
        model="gpt-4o-mini",
        cache=cache,
        use_cache=False,
    )
    assert bypass_result.metrics.cached is False
    assert bypass_result.metrics.attempts == 1
    assert len(bypass_client.calls) == 1


def test_analyze_job_retries_invalid_output_and_recovers() -> None:
    invalid_first_attempt = {
        "role_title": "Backend Developer",
        "work_area": "Engineering",
        "seniority": "Mid",
        "detected_lang": "fr",  # inválido: solo es | en
        "recommended_schema": "it",
    }
    valid_second_attempt = _it_en_payload()
    client = StubJobClient([invalid_first_attempt, valid_second_attempt])

    result = analyze_job(
        "Backend Developer role with Python and FastAPI.",
        client=client,
        model="gpt-4o-mini",
        max_attempts=2,
    )

    assert result.metrics.attempts == 2
    assert result.data.detected_lang == "en"
    assert len(client.calls) == 2
    assert client.calls[0]["validation_error"] is None
    assert client.calls[1]["validation_error"] is not None
    assert "detected_lang" in client.calls[1]["validation_error"]


@pytest.mark.parametrize("bad_input", ["", "   \n\t  "])
def test_analyze_job_rejects_empty_description_before_calling_provider(
    bad_input: str,
) -> None:
    class FailingClient:
        name = "openai"

        def generate(self, **kwargs: Any) -> dict[str, Any]:
            raise AssertionError("No debe llamarse al LLM si la descripción está vacía.")

    with pytest.raises(StageError, match="vacía"):
        analyze_job(bad_input, client=FailingClient(), model="gpt-4o-mini")


def test_analyze_job_respects_stage_overrides() -> None:
    client = StubJobClient([_it_en_payload()])
    overrides = {
        JOB_ANALYZER_STAGE: StageModelConfig(
            provider="anthropic",
            model="claude-haiku-4-5",
        )
    }

    result = analyze_job(
        "Python Backend Engineer with FastAPI.",
        client=client,
        model="gpt-4o-mini",
        stage_overrides=overrides,
    )

    assert result.metrics.model == "claude-haiku-4-5"
    assert client.calls[0]["model"] == "claude-haiku-4-5"
