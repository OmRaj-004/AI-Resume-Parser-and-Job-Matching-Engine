"""
Regression tests for security, data integrity, and concurrency hardening.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import auth, config, database as db
from backend.main import app


SAMPLE_RESUME = (
    b"Dana Ellis\n"
    b"dana@ellis.dev | (312) 555-0188 | Chicago, IL\n\n"
    b"TECHNICAL SKILLS\n"
    b"Python, FastAPI, PostgreSQL, Docker\n\n"
    b"WORK EXPERIENCE\n"
    b"Backend Engineer, Stripe | Jan 2020 - Present\n"
    b"- Built Python services on AWS.\n"
)


@pytest.fixture
def isolated_client(tmp_path, monkeypatch):
    """TestClient backed by an isolated SQLite DB and upload directory."""
    db_path = tmp_path / "hardening.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "SessionLocal", TestingSession)
    monkeypatch.setattr(config, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(config, "ADMIN_PASSWORD_HASH", auth.hash_password("testpass123", iterations=1000))
    monkeypatch.setattr(config, "REQUIRE_AUTH_FOR_API", False)
    monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", False)

    db.Base.metadata.create_all(bind=engine)

    with TestClient(app) as client:
        yield client, upload_dir, engine

    engine.dispose()


class TestStaticPathTraversal:
    def test_blocks_css_js_and_sample_traversal(self, isolated_client):
        client, _, _ = isolated_client
        for path in (
            "/css/../../backend/config.py",
            "/css/missing-file.css",
            "/js/../../.env",
            "/js/missing-file.js",
            "/samples/../../.env",
            "/samples/does-not-exist.txt",
        ):
            response = client.get(path)
            assert response.status_code == 404, f"Expected 404 for {path}, got {response.status_code}"


class TestUploadHardening:
    def test_rejects_oversized_upload(self, isolated_client, monkeypatch):
        client, _, _ = isolated_client
        monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 64)
        oversized = b"A" * 128

        response = client.post(
            "/api/resumes",
            files={"resume": ("big.txt", io.BytesIO(oversized), "text/plain")},
        )
        assert response.status_code == 413

    def test_delete_resume_removes_stored_file(self, isolated_client):
        client, upload_dir, _ = isolated_client

        upload_resp = client.post(
            "/api/resumes",
            files={"resume": ("dana.txt", io.BytesIO(SAMPLE_RESUME), "text/plain")},
        )
        assert upload_resp.status_code == 201
        resume_id = upload_resp.json()["id"]

        stored_files = list(upload_dir.iterdir())
        assert len(stored_files) == 1

        delete_resp = client.delete(f"/api/resumes/{resume_id}")
        assert delete_resp.status_code == 200
        assert list(upload_dir.iterdir()) == []


class TestAuthAndProxyHardening:
    def test_require_auth_for_api_locks_public_routes(self, isolated_client, monkeypatch):
        client, _, _ = isolated_client
        monkeypatch.setattr(config, "REQUIRE_AUTH_FOR_API", True)

        # Health and login stay accessible.
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/resumes").status_code == 401

        login = client.post(
            "/api/admin/login",
            json={"admin_id": config.ADMIN_ID, "password": "testpass123"},
        )
        assert login.status_code == 200
        assert client.get("/api/resumes").status_code == 200

    def test_client_ip_ignores_xff_unless_trusted(self, isolated_client, monkeypatch):
        from starlette.requests import Request
        from backend.admin import _client_ip

        scope = {
            "type": "http",
            "headers": [(b"x-forwarded-for", b"203.0.113.99, 10.0.0.1")],
            "client": ("127.0.0.1", 12345),
        }
        req = Request(scope)

        monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", False)
        assert _client_ip(req) == "127.0.0.1"

        monkeypatch.setattr(config, "TRUST_PROXY_HEADERS", True)
        assert _client_ip(req) == "203.0.113.99"


class TestDatabaseHardening:
    def test_sqlite_pragmas_enabled(self, tmp_path):
        from sqlalchemy import event

        sqlite_engine = create_engine(
            f"sqlite:///{(tmp_path / 'pragma.db').as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )
        event.listen(sqlite_engine, "connect", db._set_sqlite_pragmas)
        try:
            with sqlite_engine.connect() as conn:
                fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
                mode = conn.execute(text("PRAGMA journal_mode")).scalar()
                assert fk == 1
                assert str(mode).lower() == "wal"
        finally:
            sqlite_engine.dispose()
