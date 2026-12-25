"""
Admin API routes: login, logout, session state, and cross-job monitoring.

Every route in this router requires a valid admin session via the
:func:`require_admin` dependency, except the login endpoint itself.

The router is mounted at ``/api/admin``. Its routes are registered from
``main.py`` so the application has a single, obvious wiring point.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from . import auth, config, database
from .schemas import AdminLoginRequest, AdminLoginResponse, SessionInfo

logger = logging.getLogger(__name__)

# Mounted under the API prefix so the frontend uses the same base for public and
# protected calls. The separate /admin path serves the dashboard page shell.
router = APIRouter(prefix=f"{config.API_PREFIX}/admin", tags=["admin"])


# --------------------------------------------------------------------------
# Dependencies
# --------------------------------------------------------------------------


def _client_ip(request: Request) -> str:
    """Best-effort client address, honouring X-Forwarded-For only when trusted."""
    if config.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def require_admin(request: Request, session=Depends(database.get_session)):
    """
    FastAPI dependency enforcing a valid admin session.

    Reads the session from the ``HttpOnly`` cookie, falling back to a
    ``Bearer`` token so the API stays usable from scripts and curl.
    """
    token = request.cookies.get(config.ADMIN_COOKIE_NAME)

    if not token:
        authorization = request.headers.get("authorization") or ""
        if authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()

    record = auth.resolve_session(session, token)
    if record is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required. Sign in at /api/admin/login.",
        )

    # Refresh last-seen so idle sessions are observable.
    from datetime import datetime, timezone

    record.last_seen_at = datetime.now(timezone.utc)

    return {"session": record, "token": token, "ip": _client_ip(request)}


# --------------------------------------------------------------------------
# Authentication endpoints
# --------------------------------------------------------------------------


@router.post("/login", response_model=AdminLoginResponse, tags=["auth"])
def admin_login(payload: AdminLoginRequest, request: Request, session=Depends(database.get_session)):
    """
    Exchange credentials for a session cookie.

    Returns a generic "Invalid credentials" message for both an unknown id and a
    wrong password so the response cannot be used to enumerate accounts.
    """
    ip = _client_ip(request)

    if auth.rate_limiter.is_locked(ip):
        wait = auth.rate_limiter.lockout_seconds_remaining(ip)
        raise HTTPException(
            status_code=429,
            detail=(
                f"Too many failed attempts. Try again in {wait} seconds."
            ),
        )

    if not auth.authenticate(payload.admin_id, payload.password):
        auth.rate_limiter.record_failure(ip)
        remaining = auth.rate_limiter.remaining_attempts(ip)
        logger.warning(
            "Failed admin login from %s for id %r (%d attempts left)",
            ip,
            payload.admin_id,
            remaining,
        )
        database.record_audit(
            session, action="login_failed", admin_id=payload.admin_id, ip=ip
        )
        session.commit()

        detail = "Invalid credentials."
        if remaining < config.LOGIN_MAX_ATTEMPTS:
            detail += f" {remaining} attempt(s) remaining."
        raise HTTPException(status_code=401, detail=detail)

    auth.rate_limiter.reset(ip)

    # Housekeeping: drop sessions that can no longer be used.
    auth.purge_expired_sessions(session)
    auth.rate_limiter.purge_expired()

    token, record = auth.create_session(
        session,
        admin_id=config.ADMIN_ID,
        ip=ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    database.record_audit(session, action="login", admin_id=config.ADMIN_ID, ip=ip)
    session.commit()

    response = JSONResponse(
        {
            "authenticated": True,
            "admin": {
                "admin_id": config.ADMIN_ID,
                "session_expires_at": record.expires_at.isoformat()
                if record.expires_at
                else None,
                "session_ttl_minutes": config.ADMIN_SESSION_TTL_MINUTES,
            },
        }
    )
    response.set_cookie(
        key=config.ADMIN_COOKIE_NAME,
        value=token,
        max_age=config.ADMIN_SESSION_TTL_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=config.ADMIN_COOKIE_SECURE,
        path="/",
    )
    return response


@router.post("/logout", tags=["auth"])
def admin_logout(
    request: Request,
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Revoke the current session and clear the cookie."""
    auth.revoke_session(session, admin_session["token"])
    database.record_audit(
        session,
        action="logout",
        admin_id=config.ADMIN_ID,
        ip=admin_session["ip"],
    )
    session.commit()

    response = JSONResponse({"authenticated": False})
    response.delete_cookie(config.ADMIN_COOKIE_NAME, path="/")
    return response


@router.get("/me", response_model=SessionInfo, tags=["auth"])
def admin_session_info(admin_session=Depends(require_admin)):
    """Report the current session, for restoring the dashboard on reload."""
    record = admin_session["session"]
    return {
        "authenticated": True,
        "admin": {
            "admin_id": record.admin_id,
            "session_expires_at": record.expires_at.isoformat() if record.expires_at else None,
            "session_ttl_minutes": config.ADMIN_SESSION_TTL_MINUTES,
            "ip": record.ip,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        },
    }


# --------------------------------------------------------------------------
# Monitoring endpoints
# --------------------------------------------------------------------------


@router.get("/overview", tags=["monitor"])
def admin_overview(
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Aggregate metrics across every resume, job and match."""
    return database.admin_overview(session)


@router.get("/candidates", tags=["monitor"])
def admin_candidates(
    search: Optional[str] = Query(default=None, description="Name, email, filename or job title"),
    job_id: Optional[int] = Query(default=None),
    stage: Optional[str] = Query(default=None),
    skill: Optional[str] = Query(default=None),
    min_score: Optional[float] = Query(default=None, ge=0, le=100),
    max_score: Optional[float] = Query(default=None, ge=0, le=100),
    min_experience: Optional[float] = Query(default=None, ge=0),
    sort: str = Query(
        default="score",
        description="score | score_asc | recent | name | experience | stage",
    ),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """
    Every scored candidate across all jobs in one list.

    Supports search, skill/stage/score filters, sorting and paging so a
    recruiter can monitor the whole pipeline from a single screen.
    """
    if stage and stage not in database.PIPELINE_STAGES:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown stage '{stage}'. Allowed: {database.PIPELINE_STAGES}",
        )

    payload = database.all_candidates(
        session,
        search=search,
        job_id=job_id,
        stage=stage,
        skill=skill,
        min_score=min_score,
        max_score=max_score,
        min_experience=min_experience,
        limit=limit,
        offset=offset,
        sort=sort,
    )
    payload["limit"] = limit
    payload["offset"] = offset
    payload["has_more"] = offset + len(payload["candidates"]) < payload["total"]
    return payload


@router.get("/jobs", tags=["monitor"])
def admin_jobs(
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """All jobs with candidate counts and average scores."""
    overview = database.admin_overview(session)
    return {"jobs": overview["jobs"], "total": len(overview["jobs"])}


@router.get("/audit", tags=["monitor"])
def admin_audit(
    limit: int = Query(default=50, ge=1, le=200),
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Recent administrative actions."""
    records = database.list_audit_log(session, limit=limit)
    return {"entries": [record.to_dict() for record in records]}


@router.get("/resumes/{resume_id}", tags=["monitor"])
def admin_resume_detail(
    resume_id: int,
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Full resume record including raw text."""
    record = database.get_resume(session, resume_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Resume {resume_id} not found.")
    return record.to_dict(include_text=True)


@router.get("/candidates/{match_id}", tags=["monitor"])
def admin_match_detail(
    match_id: int,
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Full explainable result for one candidate/job pair."""
    record = session.get(database.Match, match_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found.")

    return {
        **record.to_dict(include_text=True),
        # Admin detail view includes the raw resume text so a reviewer can
        # verify any extracted field against the source document.
        "resume": record.resume.to_dict(include_text=True) if record.resume else None,
        "job": record.job.to_dict(include_text=True) if record.job else None,
    }


# --------------------------------------------------------------------------
# Administrative actions (audited)
# --------------------------------------------------------------------------


@router.patch("/matches/{match_id}/stage", tags=["admin-actions"])
def admin_update_stage(
    match_id: int,
    payload: Dict[str, Any],
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Move a candidate through the pipeline from the dashboard."""
    stage = payload.get("stage")
    notes = payload.get("notes")

    if not stage:
        raise HTTPException(status_code=422, detail="A 'stage' value is required.")

    try:
        record = database.update_stage(session, match_id, stage, notes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if record is None:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found.")

    database.record_audit(
        session,
        action="update_stage",
        admin_id=config.ADMIN_ID,
        target_type="match",
        target_id=match_id,
        detail=f"stage -> {stage}",
        ip=admin_session["ip"],
    )
    session.commit()
    return record.to_dict()


@router.delete("/resumes/{resume_id}", tags=["admin-actions"])
def admin_delete_resume(
    resume_id: int,
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Delete a resume and all of its matches."""
    record = database.get_resume(session, resume_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Resume {resume_id} not found.")

    name = record.name or record.filename
    stored_path = record.stored_path
    database.delete_resume(session, resume_id)

    database.record_audit(
        session,
        action="delete_resume",
        admin_id=config.ADMIN_ID,
        target_type="resume",
        target_id=resume_id,
        detail=f"deleted {name}",
        ip=admin_session["ip"],
    )
    session.commit()

    from .main import remove_upload_file

    remove_upload_file(stored_path)
    return {"deleted": True, "id": resume_id, "name": name}


@router.delete("/jobs/{job_id}", tags=["admin-actions"])
def admin_delete_job(
    job_id: int,
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Delete a job and all of its matches."""
    record = database.get_job(session, job_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")

    title = record.title
    database.delete_job(session, job_id)

    database.record_audit(
        session,
        action="delete_job",
        admin_id=config.ADMIN_ID,
        target_type="job",
        target_id=job_id,
        detail=f"deleted {title}",
        ip=admin_session["ip"],
    )
    session.commit()
    return {"deleted": True, "id": job_id, "title": title}


@router.delete("/sessions/{session_id}", tags=["admin-actions"])
def admin_revoke_session(
    session_id: int,
    session=Depends(database.get_session),
    admin_session=Depends(require_admin),
):
    """Revoke another administrator session by id."""
    record = session.get(database.AdminSession, session_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found.")

    record.revoked = True
    database.record_audit(
        session,
        action="revoke_session",
        admin_id=config.ADMIN_ID,
        target_type="admin_session",
        target_id=session_id,
        ip=admin_session["ip"],
    )
    session.commit()
    return {"revoked": True, "id": session_id}