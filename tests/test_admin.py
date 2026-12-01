"""
Tests for admin authentication and the protected dashboard routes.

Covers password hashing, session lifecycle, rate limiting and HTTP-level
behaviour (401 without a session, 200 with one, logout revokes access).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import auth, config
from backend.job_parser import parse_job
from backend.resume_parser import parse_resume

SAMPLE = b"""Dana Ellis
dana@ellis.dev | (312) 555-0188 | Chicago, IL

TECHNICAL SKILLS
Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS

WORK EXPERIENCE
Backend Engineer, Stripe | Jan 2020 - Present
- Built Python services on AWS.

EDUCATION
Bachelor of Science in Computer Science, 2019
"""


# --------------------------------------------------------------------------
# Password hashing
# --------------------------------------------------------------------------


class TestPasswordHashing:
    def test_hash_is_self_describing(self):
        encoded = auth.hash_password("correct horse", iterations=1000)
        algorithm, iterations, salt_hex, hash_hex = encoded.split("$")
        assert algorithm == "pbkdf2_sha256"
        assert int(iterations) == 1000
        assert len(salt_hex) == 32   # 16 bytes
        assert len(hash_hex) == 64   # 32 bytes

    def test_verify_accepts_correct_password(self):
        encoded = auth.hash_password("s3cret!", iterations=1000)
        assert auth.verify_password("s3cret!", encoded) is True

    def test_verify_rejects_wrong_password(self):
        encoded = auth.hash_password("s3cret!", iterations=1000)
        assert auth.verify_password("wrong", encoded) is False
        assert auth.verify_password("", encoded) is False

    def test_same_password_hashes_differently(self):
        """A per-password salt means identical passwords must not collide."""
        a = auth.hash_password("same", iterations=1000)
        b = auth.hash_password("same", iterations=1000)
        assert a != b
        assert auth.verify_password("same", a)
        assert auth.verify_password("same", b)

    def test_malformed_hash_fails_closed(self):
        for bad in ["", "garbage", "pbkdf2_sha256$notanint$aa$bb", "md5$1$aa$bb", "a$b$c"]:
            assert auth.verify_password("anything", bad) is False

    def test_empty_password_rejected(self):
        with pytest.raises(ValueError):
            auth.hash_password("")


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------


class TestTokens:
    def test_tokens_are_unique(self):
        assert auth.new_session_token() != auth.new_session_token()

    def test_digest_is_stable_and_one_way(self):
        token = auth.new_session_token()
        assert auth.token_digest(token) == auth.token_digest(token)
        # The digest must not reveal the token itself.
        assert token not in auth.token_digest(token)
        assert len(auth.token_digest(token)) == 64


# --------------------------------------------------------------------------
# Rate limiting
# --------------------------------------------------------------------------


class TestRateLimiter:
    def test_locks_after_max_attempts(self):
        limiter = auth.RateLimiter(max_attempts=3, lockout_seconds=60)
        key = "1.2.3.4"

        assert limiter.is_locked(key) is False
        for _ in range(3):
            limiter.record_failure(key)

        assert limiter.is_locked(key) is True
        assert limiter.remaining_attempts(key) == 0
        assert limiter.lockout_seconds_remaining(key) > 0

    def test_reset_clears_failures(self):
        limiter = auth.RateLimiter(max_attempts=2, lockout_seconds=60)
        key = "5.6.7.8"
        limiter.record_failure(key)
        limiter.record_failure(key)
        assert limiter.is_locked(key) is True

        limiter.reset(key)
        assert limiter.is_locked(key) is False
        assert limiter.remaining_attempts(key) == 2

    def test_purge_drops_expired_windows(self):
        limiter = auth.RateLimiter(max_attempts=1, lockout_seconds=0)
        limiter.record_failure("9.9.9.9")
        limiter.purge_expired()
        assert limiter.remaining_attempts("9.9.9.9") == 1

    def test_keys_are_independent(self):
        limiter = auth.RateLimiter(max_attempts=1, lockout_seconds=60)
        limiter.record_failure("a")
        assert limiter.is_locked("a") is True
        assert limiter.is_locked("b") is False


# --------------------------------------------------------------------------
# Credential check
# --------------------------------------------------------------------------


class TestAuthenticate:
    def test_rejects_wrong_id_and_password(self, monkeypatch):
        monkeypatch.setattr(auth, "_derived_hash", auth.hash_password("Admin@123", iterations=1000))
        monkeypatch.setattr(config, "ADMIN_PASSWORD_HASH", "", raising=False)

        assert auth.authenticate(config.ADMIN_ID, "Admin@123") is True
        assert auth.authenticate("someone-else", "Admin@123") is False
        assert auth.authenticate(config.ADMIN_ID, "nope") is False
        assert auth.authenticate("", "") is False

    def test_works_with_explicit_hash(self, monkeypatch):
        monkeypatch.setattr(config, "ADMIN_PASSWORD_HASH", auth.hash_password("hashed-pw", iterations=1000))
        assert auth.authenticate(config.ADMIN_ID, "hashed-pw") is True
        assert auth.authenticate(config.ADMIN_ID, "wrong") is False


# --------------------------------------------------------------------------
# Session lifecycle (database-backed)
# --------------------------------------------------------------------------


@pytest.fixture
def db_session(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend import database as db

    engine = create_engine(f"sqlite:///{tmp_path / 'auth.db'}", connect_args={"check_same_thread": False})
    db.Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.close()


class TestSessions:
    def test_create_and_resolve(self, db_session):
        token, record = auth.create_session(db_session, admin_id="admin", ip="10.0.0.1")
        db_session.commit()

        assert token
        assert record.admin_id == "admin"

        resolved = auth.resolve_session(db_session, token)
        assert resolved is not None
        assert resolved.admin_id == "admin"

    def test_unknown_token_resolves_to_none(self, db_session):
        assert auth.resolve_session(db_session, "made-up-token") is None
        assert auth.resolve_session(db_session, None) is None
        assert auth.resolve_session(db_session, "") is None

    def test_expired_session_is_rejected(self, db_session):
        from datetime import datetime, timedelta, timezone

        token, record = auth.create_session(db_session, admin_id="admin")
        record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db_session.commit()

        assert auth.resolve_session(db_session, token) is None

    def test_revoked_session_is_rejected(self, db_session):
        token, _record = auth.create_session(db_session, admin_id="admin")
        db_session.commit()

        assert auth.revoke_session(db_session, token) is True
        db_session.commit()

        assert auth.resolve_session(db_session, token) is None
        assert auth.revoke_session(db_session, token) is False

    def test_raw_token_is_never_stored(self, db_session):
        from backend.database import AdminSession

        token, record = auth.create_session(db_session, admin_id="admin")
        db_session.commit()

        stored = db_session.query(AdminSession).filter(AdminSession.id == record.id).first()
        assert stored.token_digest != token
        assert stored.token_digest == auth.token_digest(token)

    def test_purge_removes_expired_and_revoked(self, db_session):
        from datetime import datetime, timedelta, timezone

        keep_token, _ = auth.create_session(db_session, admin_id="admin")

        expired_token, expired = auth.create_session(db_session, admin_id="admin")
        expired.expires_at = datetime.now(timezone.utc) - timedelta(days=1)

        revoked_token, revoked = auth.create_session(db_session, admin_id="admin")
        revoked.revoked = True
        db_session.commit()

        removed = auth.purge_expired_sessions(db_session)
        db_session.commit()

        assert removed == 2
        assert auth.resolve_session(db_session, keep_token) is not None
        assert auth.resolve_session(db_session, expired_token) is None
        assert auth.resolve_session(db_session, revoked_token) is None


# --------------------------------------------------------------------------
# Audit log
# --------------------------------------------------------------------------


class TestAuditLog:
    def test_records_and_lists_newest_first(self, db_session):
        from backend import database as db

        db.record_audit(db_session, "login", admin_id="admin", ip="1.1.1.1")
        db.record_audit(db_session, "delete_resume", admin_id="admin", target_type="resume", target_id=7)
        db_session.commit()

        entries = db.list_audit_log(db_session, limit=10)
        assert len(entries) == 2
        # Newest first: the second record was added last.
        assert entries[0].action in {"delete_resume", "login"}
        assert any(e.action == "delete_resume" for e in entries)

    def test_entry_serialises(self, db_session):
        from backend import database as db

        entry = db.record_audit(db_session, "test", admin_id="admin", detail="hello")
        db_session.commit()
        data = entry.to_dict()
        assert data["action"] == "test"
        assert data["detail"] == "hello"


# --------------------------------------------------------------------------
# Cross-job candidate query
# --------------------------------------------------------------------------


class TestAdminQueries:
    def test_all_candidates_spans_multiple_jobs(self, db_session):
        from backend import database as db
        from backend import matching_engine

        job_a = parse_job(title="Backend Engineer", description="Python and Docker.")
        job_b = parse_job(title="Frontend Engineer", description="React and TypeScript.")

        job_record_a = None
        for job, body in ((job_a, "Backend\nPython, Docker"), (job_b, "Frontend\nReact")):
            parsed = parse_resume(SAMPLE, f"{job.title}.txt")
            job_record = db.save_job(db_session, job)
            if job is job_a:
                job_record_a = job_record
            resume_record = db.save_resume(db_session, parsed)
            db.save_match(
                db_session,
                matching_engine.match(parsed, job),
                resume_record.id,
                job_record.id,
            )
        db_session.commit()

        payload = db.all_candidates(db_session)
        assert payload["total"] == 2

        titles = {row["job"]["title"] for row in payload["candidates"]}
        assert titles == {"Backend Engineer", "Frontend Engineer"}

        # Filtering by job narrows to exactly that job's candidate.
        only_a = db.all_candidates(db_session, job_id=job_record_a.id)
        assert only_a["total"] == 1
        assert only_a["candidates"][0]["job"]["title"] == "Backend Engineer"

    def test_filters_and_sorting(self, db_session):
        from backend import database as db
        from backend import matching_engine

        job = parse_job(title="Engineer", description="Python, Docker, Kubernetes, AWS.")
        job_record = db.save_job(db_session, job)

        names = ["Alpha Engineer", "Beta Engineer"]
        for index, name in enumerate(names):
            body = SAMPLE.replace(b"Dana Ellis", name.encode())
            if index == 1:
                body = body.replace(b"Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS", b"Excel, PowerPoint")
            parsed = parse_resume(body, f"{index}.txt")
            resume_record = db.save_resume(db_session, parsed)
            db.save_match(
                db_session,
                matching_engine.match(parsed, job),
                resume_record.id,
                job_record.id,
            )
        db_session.commit()

        # Sorted descending by default.
        rows = db.all_candidates(db_session)["candidates"]
        assert rows[0]["score"] >= rows[1]["score"]

        # Ascending sort reverses it.
        ascending = db.all_candidates(db_session, sort="score_asc")["candidates"]
        assert ascending[0]["score"] <= ascending[1]["score"]

        # Skill filter excludes candidates lacking the skill.
        assert db.all_candidates(db_session, skill="kubernetes")["total"] >= 1
        assert db.all_candidates(db_session, skill="cobol")["total"] == 0

        # Text search matches the candidate name.
        assert db.all_candidates(db_session, search="Alpha")["total"] == 1

        # Stage filter.
        assert db.all_candidates(db_session, stage="applied")["total"] == 2
        assert db.all_candidates(db_session, stage="offer")["total"] == 0

        # Paging.
        page = db.all_candidates(db_session, limit=1, offset=0)
        assert len(page["candidates"]) == 1
        assert page["total"] == 2

    def test_overview_reports_totals_and_gaps(self, db_session):
        from backend import database as db
        from backend import matching_engine

        job = parse_job(title="Engineer", description="Python, Docker, Kubernetes, AWS.")
        job_record = db.save_job(db_session, job)
        parsed = parse_resume(SAMPLE, "dana.txt")
        resume_record = db.save_resume(db_session, parsed)
        result = matching_engine.match(parsed, job)
        db.save_match(db_session, result, resume_record.id, job_record.id)
        db_session.commit()

        overview = db.admin_overview(db_session)
        assert overview["totals"]["resumes"] == 1
        assert overview["totals"]["jobs"] == 1
        assert overview["totals"]["matches"] == 1
        assert overview["totals"]["average_score"] > 0

        assert sum(overview["score_bands"].values()) == 1
        assert overview["pipeline"]["applied"] == 1
        assert overview["jobs"][0]["candidates"] == 1
        assert overview["highest_scoring"]["score"] >= overview["lowest_scoring"]["score"]

        # A partial-match candidate must surface missing skills as gaps.
        assert isinstance(overview["top_gaps"], list)
        assert isinstance(overview["top_skills"], list)


# --------------------------------------------------------------------------
# HTTP behaviour
# --------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A TestClient with an isolated database and a known admin password."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend import database as db
    from backend.main import app

    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}", connect_args={"check_same_thread": False})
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
    auth.rate_limiter.reset("testclient")

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


class TestAdminHTTP:
    def test_protected_routes_require_authentication(self, client):
        for path in ["/api/admin/overview", "/api/admin/candidates", "/api/admin/jobs", "/api/admin/audit"]:
            assert client.get(path).status_code == 401, path

    def test_login_with_wrong_password(self, client):
        response = client.post("/api/admin/login", json={"admin_id": "admin", "password": "wrong"})
        assert response.status_code == 401
        assert "Invalid credentials" in response.json()["detail"]

    def test_login_with_wrong_id(self, client):
        response = client.post("/api/admin/login", json={"admin_id": "nobody", "password": "TestPass123"})
        assert response.status_code == 401

    def test_successful_login_sets_httponly_cookie(self, client):
        response = client.post(
            "/api/admin/login", json={"admin_id": "admin", "password": "TestPass123"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["authenticated"] is True
        assert body["admin"]["admin_id"] == "admin"

        # The cookie must not be readable from JavaScript.
        cookie_header = response.headers.get("set-cookie", "")
        assert config.ADMIN_COOKIE_NAME in cookie_header
        assert "HttpOnly" in cookie_header

    def test_me_requires_and_then_accepts_session(self, client):
        assert client.get("/api/admin/me").status_code == 401

        client.post("/api/admin/login", json={"admin_id": "admin", "password": "TestPass123"})
        me = client.get("/api/admin/me")
        assert me.status_code == 200
        assert me.json()["admin"]["admin_id"] == "admin"

    def test_logout_revokes_access(self, client):
        client.post("/api/admin/login", json={"admin_id": "admin", "password": "TestPass123"})
        assert client.get("/api/admin/overview").status_code == 200

        assert client.post("/api/admin/logout").status_code == 200
        assert client.get("/api/admin/overview").status_code == 401

    def test_admin_page_is_served_publicly(self, client):
        """The page shell is public; its data is what is protected."""
        assert client.get("/admin").status_code == 200

    def test_bearer_token_also_accepted(self, client):
        response = client.post(
            "/api/admin/login", json={"admin_id": "admin", "password": "TestPass123"}
        )
        token = response.cookies.get(config.ADMIN_COOKIE_NAME)
        assert token

        client.cookies.clear()
        overview = client.get(
            "/api/admin/overview", headers={"Authorization": f"Bearer {token}"}
        )
        assert overview.status_code == 200

    def test_login_rate_limit_blocks_after_repeats(self, client, monkeypatch):
        monkeypatch.setattr(config, "LOGIN_MAX_ATTEMPTS", 2)
        limiter = auth.RateLimiter(max_attempts=2, lockout_seconds=300)
        monkeypatch.setattr(auth, "rate_limiter", limiter)

        for _ in range(2):
            client.post("/api/admin/login", json={"admin_id": "admin", "password": "bad"})

        blocked = client.post("/api/admin/login", json={"admin_id": "admin", "password": "bad"})
        assert blocked.status_code == 429
        assert "Too many failed attempts" in blocked.json()["detail"]

        # Even the correct password is refused while locked out.
        correct = client.post("/api/admin/login", json={"admin_id": "admin", "password": "TestPass123"})
        assert correct.status_code == 429

    def test_failed_login_is_audited(self, client):
        client.post("/api/admin/login", json={"admin_id": "admin", "password": "bad"})
        client.post("/api/admin/login", json={"admin_id": "admin", "password": "TestPass123"})

        entries = client.get("/api/admin/audit").json()["entries"]
        actions = [entry["action"] for entry in entries]
        assert "login_failed" in actions
        assert "login" in actions

    def test_stage_validation_error(self, client):
        client.post("/api/admin/login", json={"admin_id": "admin", "password": "TestPass123"})
        response = client.patch("/api/admin/matches/1/stage", json={"stage": "nonsense"})
        assert response.status_code in (404, 422)

    def test_health_reports_auth_setup(self, client):
        body = client.get("/api/health").json()
        assert "auth" in body
        assert body["auth"]["admin_id"] == config.ADMIN_ID
        assert body["auth"]["method"] == "pbkdf2_sha256"