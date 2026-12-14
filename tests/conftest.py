from __future__ import annotations

from pathlib import Path

import pytest

from src.main import build_payload
from src.schema import Profile, TailoredCV

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "tests" / "fixtures" / "profile.json"
TEMPLATE_PATH = ROOT / "templates" / "cv.typ"
JOB_PATH = ROOT / "jobs" / "ejemplo.txt"


@pytest.fixture
def profile_path() -> Path:
    return PROFILE_PATH


@pytest.fixture
def template_path() -> Path:
    return TEMPLATE_PATH


@pytest.fixture
def job_path() -> Path:
    return JOB_PATH


@pytest.fixture
def job_text() -> str:
    return JOB_PATH.read_text(encoding="utf-8")


@pytest.fixture
def profile() -> Profile:
    return Profile.model_validate_json(PROFILE_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def tailored_cv() -> TailoredCV:
    return TailoredCV(
        lang="en",
        summary=(
            "Backend engineer with 7 years of experience building Python services."
        ),
        experience=[
            {
                "company": "Nimbus Labs",
                "title": "Senior Backend Engineer",
                "start": "2022-03",
                "end": None,
                "location": "Buenos Aires, Argentina (Remote)",
                "bullets": [
                    "Led the migration of a monolithic Django service to FastAPI microservices, cutting p95 latency by 38% and unblocking 3 backend engineers.",
                    "Designed and operated GitHub Actions CI/CD pipelines with Docker, blue-green deploys and rollback, reducing release time from 4 hours to 18 minutes.",
                    "Modeled PostgreSQL schemas and added Redis caching for high-traffic endpoints, sustaining 2,500 requests per second on AWS.",
                    "Mentored 4 junior engineers and introduced code review guidelines plus OpenTelemetry and Grafana observability.",
                ],
            },
            {
                "company": "Acme Retail",
                "title": "Backend Engineer",
                "start": "2019-06",
                "end": "2022-02",
                "location": "Buenos Aires, Argentina",
                "bullets": [
                    "Built REST APIs in Python and Flask for inventory and order management used by 120 stores.",
                    "Automated reconciliation jobs with Celery and PostgreSQL, eliminating 15 hours per week of manual work.",
                    "Containerized services with Docker and deployed them to AWS ECS, reducing environment setup from 2 days to 30 minutes.",
                ],
            },
            {
                "company": "DataForge",
                "title": "Junior Software Engineer",
                "start": "2017-08",
                "end": "2019-05",
                "location": "Córdoba, Argentina (Remote)",
                "bullets": [
                    "Developed internal tools in Python and JavaScript that reduced support ticket resolution time by 25%.",
                    "Added unit and integration tests with pytest, raising coverage from 41% to 78%.",
                    "Maintained ETL jobs and SQL reports over MySQL for the operations and finance teams.",
                ],
            },
        ],
        projects=[
            {
                "name": "FleetPulse",
                "description": "Real-time fleet tracking API for small logistics companies.",
                "technologies": ["Python", "FastAPI", "PostgreSQL", "Redis", "Docker"],
                "link": "https://github.com/luciafernandez/fleetpulse",
                "bullets": [
                    "Processes telemetry from 300 vehicles with a FastAPI ingestion endpoint and PostgreSQL time-series tables.",
                    "Caches live vehicle positions in Redis, keeping dashboard reads under 80 ms.",
                    "Packaged with Docker Compose and documented with OpenAPI examples.",
                ],
            }
        ],
        skills=[
            {"category": "Languages", "items": ["Python", "SQL", "JavaScript"]},
            {"category": "Frameworks", "items": ["FastAPI", "Django", "Flask"]},
            {"category": "Cloud & DevOps", "items": ["AWS", "Docker", "CI/CD", "GitHub Actions"]},
            {"category": "Databases", "items": ["PostgreSQL", "Redis", "MySQL"]},
        ],
        education=[
            {
                "institution": "Universidad Tecnológica Nacional",
                "degree": "BSc in Information Systems Engineering",
                "dates": "2013 - 2019",
                "location": "Córdoba, Argentina",
            }
        ],
        certifications=[
            {
                "name": "AWS Certified Solutions Architect - Associate",
                "issuer": "Amazon Web Services",
                "date": "2023",
            }
        ],
        languages=[
            {"name": "Spanish", "level": "Native"},
            {"name": "English", "level": "C1"},
        ],
        ats_keywords_matched=[
            "Python",
            "FastAPI",
            "PostgreSQL",
            "CI/CD",
            "GitHub Actions",
            "AWS",
            "Docker",
            "Redis",
            "microservices",
        ],
        gaps=["Kubernetes", "Terraform", "Kafka", "GraphQL"],
    )


@pytest.fixture
def payload(profile: Profile, tailored_cv: TailoredCV) -> dict:
    return build_payload(profile, tailored_cv)
