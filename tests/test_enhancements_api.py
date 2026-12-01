"""
HTTP-level tests for the future-enhancement endpoints.

These use a TestClient with an isolated database, so they cover the route
wiring and the stored-resume round-trip that unit tests cannot.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RESUME_TEXT = """Jordan Patel
jordan.patel@email.com | (206) 555-0184 | Seattle, WA

TECHNICAL SKILLS
JavaScript, TypeScript, React, Node.js, PostgreSQL, Docker, AWS

WORK EXPERIENCE
Full Stack Engineer, Stripe | Feb 2023 - Present
- Built onboarding flows in React, lifting conversion 18%.

EDUCATION
Bachelor of Science in Computer Science, University of Washington, 2021
"""

JOB_TEXT = """Job Title: Senior Backend Engineer

Responsibilities
- Build services in Python and FastAPI on Kubernetes and AWS
- Mentor junior engineers

Requirements
- 5+ years of experience
- Strong Python, FastAPI, PostgreSQL and Docker skills
"""


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend import auth, config, database as db
    from backend.main import app

    engine = create_engine(f"sqlite:///{tmp_path / 'enh.db'}", connect_args={"check_same_thread": False})
    db.Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[db.get_session] = override
    monkeypatch.setattr(config, "ADMIN_PASSWORD_HASH", auth.hash_password("TestPass123", iterations=1000))
    monkeypatch.setattr(auth, "_derived_hash", None)

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def seeded(client):
    """Store one resume and one job, returning their ids."""
    upload = client.post(
        "/api/resumes",
        files={"resume": ("jordan.txt", RESUME_TEXT.encode(), "text/plain")},
    )
    assert upload.status_code == 201, upload.text

    job = client.post(
        "/api/jobs",
        json={"title": "Senior Backend Engineer", "description": JOB_TEXT},
    )
    assert job.status_code == 201, job.text

    return upload.json()["id"], job.json()["id"]


class TestGapAnalysisEndpoint:
    def test_requires_a_resume(self, client):
        response = client.post("/api/gaps", data={"job_title": "Backend Engineer"})
        assert response.status_code == 422
        assert "resume" in response.json()["detail"].lower()

    def test_requires_a_job(self, client, seeded):
        resume_id, _ = seeded
        response = client.post("/api/gaps", data={"resume_id": resume_id})
        assert response.status_code == 422
        assert "job" in response.json()["detail"].lower()

    def test_missing_resume_is_404(self, client):
        response = client.post(
            "/api/gaps", data={"resume_id": 9999, "job_title": "Backend"}
        )
        assert response.status_code == 404

    def test_missing_job_is_404(self, client, seeded):
        resume_id, _ = seeded
        response = client.post("/api/gaps", data={"resume_id": resume_id, "job_id": 9999})
        assert response.status_code == 404

    def test_stored_resume_and_job(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/gaps", data={"resume_id": resume_id, "job_id": job_id}
        )
        assert response.status_code == 200, response.text
        body = response.json()

        assert "readiness_score" in body
        assert body["total_gaps"] > 0
        assert body["summary"]
        assert body["candidate"]["name"] == "Jordan Patel"

    def test_uploaded_resume(self, client):
        response = client.post(
            "/api/gaps",
            files={"resume": ("j.txt", RESUME_TEXT.encode(), "text/plain")},
            data={"job_title": "Senior Backend Engineer", "job_description": JOB_TEXT},
        )
        assert response.status_code == 200, response.text
        assert response.json()["total_gaps"] > 0

    def test_resources_can_be_disabled(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/gaps",
            data={"resume_id": resume_id, "job_id": job_id, "include_resources": "false"},
        )
        assert response.status_code == 200
        assert all("resources" not in gap for gap in response.json()["gaps"])


class TestStoredResumeRoundTrip:
    """Regression: stored resumes must rebuild with nested dataclasses intact."""

    def test_experience_entries_are_objects(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/gaps", data={"resume_id": resume_id, "job_id": job_id}
        )
        assert response.status_code == 200, response.text

    def test_interview_questions_from_stored_resume(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/interview-questions",
            data={"resume_id": resume_id, "job_id": job_id},
        )
        assert response.status_code == 200, response.text
        assert response.json()["total_questions"] > 0

    def test_recommendations_from_stored_resume(self, client, seeded):
        resume_id, _ = seeded
        response = client.post("/api/recommendations/jobs", data={"resume_id": resume_id})
        assert response.status_code == 200, response.text

    def test_improvements_from_stored_resume(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/improvements", data={"resume_id": resume_id, "job_id": job_id}
        )
        assert response.status_code == 200, response.text
        assert response.json()["quality_score"] >= 0


class TestRecommendationsEndpoint:
    def test_no_jobs_returns_guidance(self, client):
        # A resume but no stored job: the endpoint must explain, not fail.
        upload = client.post(
            "/api/resumes",
            files={"resume": ("solo.txt", RESUME_TEXT.encode(), "text/plain")},
        )
        resume_id = upload.json()["id"]

        response = client.post("/api/recommendations/jobs", data={"resume_id": resume_id})
        assert response.status_code == 200
        body = response.json()
        assert body["total_jobs_considered"] == 0
        assert body["recommendations"] == []
        assert "No jobs" in body["summary"]

    def test_ranks_stored_jobs(self, client, seeded):
        resume_id, _ = seeded
        response = client.post("/api/recommendations/jobs", data={"resume_id": resume_id})
        assert response.status_code == 200
        body = response.json()
        assert body["total_jobs_considered"] >= 1
        assert body["recommendations"]

    def test_limit_is_respected(self, client, seeded):
        resume_id, _ = seeded
        response = client.post(
            "/api/recommendations/jobs", data={"resume_id": resume_id, "limit": "1"}
        )
        assert response.status_code == 200
        assert len(response.json()["recommendations"]) <= 1

    def test_requires_a_resume(self, client):
        response = client.post("/api/recommendations/jobs")
        assert response.status_code == 422


class TestImprovementsEndpoint:
    def test_without_a_job(self, client, seeded):
        resume_id, _ = seeded
        response = client.post("/api/improvements", data={"resume_id": resume_id})
        assert response.status_code == 200
        body = response.json()
        assert body["keyword_coverage"]["job_analysed"] is False
        assert body["job"] == {}

    def test_with_a_job(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/improvements", data={"resume_id": resume_id, "job_id": job_id}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["keyword_coverage"]["job_analysed"] is True
        assert body["job"]["title"]

    def test_requires_a_resume(self, client):
        assert client.post("/api/improvements").status_code == 422


class TestInterviewEndpoint:
    def test_generates_questions(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/interview-questions", data={"resume_id": resume_id, "job_id": job_id}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total_questions"] > 0
        assert body["groups"]
        assert body["coverage"]["coverage_rate"] > 0

    def test_per_skill_and_behavioural_limits(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/interview-questions",
            data={
                "resume_id": resume_id, "job_id": job_id,
                "per_skill": "2", "behavioural_limit": "2",
            },
        )
        assert response.status_code == 200
        assert len(response.json()["groups"][1]["questions"]) <= 2

    def test_rejects_out_of_range_per_skill(self, client, seeded):
        resume_id, job_id = seeded
        response = client.post(
            "/api/interview-questions",
            data={"resume_id": resume_id, "job_id": job_id, "per_skill": "99"},
        )
        assert response.status_code == 422

    def test_requires_a_job(self, client, seeded):
        resume_id, _ = seeded
        assert client.post(
            "/api/interview-questions", data={"resume_id": resume_id}
        ).status_code == 422


class TestSearchEndpoint:
    def test_finds_stored_resumes(self, client, seeded):
        response = client.post(
            "/api/search/candidates", data={"query": "React front end developer"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total_searched"] >= 1
        assert body["results"]
        assert body["results"][0]["name"] == "Jordan Patel"
        assert body["backend"] in {"sentence-transformers", "tf-idf"}

    def test_query_is_required(self, client):
        assert client.post("/api/search/candidates", data={}).status_code == 422

    def test_empty_pool(self, client):
        response = client.post("/api/search/candidates", data={"query": "anything"})
        assert response.status_code == 200
        body = response.json()
        assert body["total_searched"] == 0
        assert "no resumes" in body["explanation"].lower()

    def test_skill_filter(self, client, seeded):
        response = client.post(
            "/api/search/candidates", data={"query": "engineer", "skills": "react"}
        )
        assert response.status_code == 200
        assert response.json()["results"]

    def test_skill_filter_excluding_everything(self, client, seeded):
        response = client.post(
            "/api/search/candidates", data={"query": "engineer", "skills": "cobol"}
        )
        assert response.status_code == 200
        assert response.json()["results"] == []

    def test_suggested_queries_present(self, client, seeded):
        response = client.post("/api/search/candidates", data={"query": "engineer"})
        assert response.json()["suggested_queries"]

    def test_relevance_scale(self, client, seeded):
        response = client.post("/api/search/candidates", data={"query": "react"})
        for hit in response.json()["results"]:
            assert 0 <= hit["relevance"] <= 100

    def test_limit_validation(self, client):
        response = client.post(
            "/api/search/candidates", data={"query": "x", "limit": "500"}
        )
        assert response.status_code == 422

    def test_corpus_refreshes_after_upload(self, client, seeded):
        before = client.post("/api/search/candidates", data={"query": "React"}).json()
        assert before["total_searched"] >= 1

        client.post(
            "/api/resumes",
            files={"resume": ("two.txt", b"Taylor Quinn\n\nSKILLS\nScala, Spark\n", "text/plain")},
        )
        after = client.post("/api/search/candidates", data={"query": "React"}).json()
        assert after["total_searched"] == before["total_searched"] + 1

    def test_min_relevance_filter(self, client, seeded):
        response = client.post(
            "/api/search/candidates",
            data={"query": "React", "min_relevance": "99"},
        )
        assert response.status_code == 200
        assert response.json()["results"] == []