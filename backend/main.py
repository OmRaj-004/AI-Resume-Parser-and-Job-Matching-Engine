"""
FastAPI application for the AI Resume Parser & Job Matching Engine.

Endpoints are grouped under ``/api`` and the frontend is served as static files
from the same process, so ``uvicorn backend.main:app`` is all that is needed to
run the whole application.

Run with:  python -m uvicorn backend.main:app --reload --port 80
"""

from __future__ import annotations

import logging
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import (
    auth,
    candidate_search,
    config,
    database,
    gap_analysis,
    interview_generator,
    job_recommendations,
    matching_engine,
    resume_improvement,
    schemas,
    semantic,
    skill_taxonomy,
)
from .admin import router as admin_router
from .job_parser import parse_job
from .resume_parser import (
    DocumentParseError,
    EducationEntry,
    ExperienceEntry,
    ParsedResume,
    parse_resume,
)

# --------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("arm")

APP_VERSION = "1.0.0"

# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------

@asynccontextmanager
async def _lifespan(_app: FastAPI):
    database.init_db()
    semantic.warm_up()
    logger.info("Ready. Docs at /api/docs  |  UI at /  |  Admin at /admin")
    logger.info("Score weights: %s", config.SCORE_WEIGHTS)

    if config.USING_DEFAULT_ADMIN_PASSWORD:
        logger.warning("=" * 70)
        logger.warning(
            "ADMIN DASHBOARD IS USING THE DEFAULT PASSWORD (%s / Admin@123).",
            config.ADMIN_ID,
        )
        logger.warning(
            "Set ARM_ADMIN_PASSWORD_HASH (see: python -m backend.auth --generate)"
        )
        logger.warning("=" * 70)

    # Drop sessions that can no longer authenticate anyone.
    try:
        with database.session_scope() as session:
            removed = auth.purge_expired_sessions(session)
        if removed:
            logger.info("Purged %d expired admin session(s).", removed)
    except Exception as exc:  # pragma: no cover
        logger.debug("Session purge skipped: %s", exc)

    yield


app = FastAPI(
    title="AI Resume Parser & Job Matching Engine",
    description=(
        "Upload a resume and a job description to receive an explainable "
        "compatibility score, matched skills, missing requirements and ranked "
        "candidates."
    ),
    version=APP_VERSION,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in config.CORS_ORIGINS if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_AUTH_EXEMPT_PATHS = {
    f"{config.API_PREFIX}/health",
    f"{config.API_PREFIX}/admin/login",
    f"{config.API_PREFIX}/docs",
    f"{config.API_PREFIX}/redoc",
    f"{config.API_PREFIX}/openapi.json",
}


@app.middleware("http")
async def _enforce_api_auth(request: Request, call_next):
    """Enforce session auth on /api/* when ARM_REQUIRE_AUTH=1."""
    path = request.url.path
    if (
        config.REQUIRE_AUTH_FOR_API
        and request.method != "OPTIONS"
        and path.startswith(f"{config.API_PREFIX}/")
        and path not in _AUTH_EXEMPT_PATHS
    ):
        token = request.cookies.get(config.ADMIN_COOKIE_NAME)
        if not token:
            authorization = request.headers.get("authorization") or ""
            if authorization.lower().startswith("bearer "):
                token = authorization[7:].strip()

        with database.session_scope() as session:
            record = auth.resolve_session(session, token)
        if record is None:
            return JSONResponse(
                status_code=401,
                content={"detail": "Authentication required. Sign in at /api/admin/login."},
            )
    return await call_next(request)


@app.exception_handler(DocumentParseError)
def _handle_document_error(_request, exc: DocumentParseError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc), "hint": "Try a text-based PDF, DOCX or TXT file."})


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def _read_upload(upload: UploadFile, required: bool = True) -> bytes:
    """Read an upload, enforcing the size limit and extension allow-list."""
    if upload is None:
        if required:
            raise HTTPException(status_code=422, detail="A resume file is required.")
        return b""

    filename = upload.filename or ""
    extension = ("." + filename.rsplit(".", 1)[1].lower()) if "." in filename else ""

    if extension not in config.ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(config.ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{extension or 'unknown'}'. Allowed: {allowed}.",
        )

    data = upload.file.read(config.MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail=f"'{filename}' is empty.")
    if len(data) > config.MAX_UPLOAD_BYTES:
        limit_mb = config.MAX_UPLOAD_BYTES / 1024 / 1024
        raise HTTPException(
            status_code=413,
            detail=f"'{filename}' exceeds the {limit_mb:.0f} MB upload limit.",
        )
    return data


def _save_upload(data: bytes, filename: str) -> str:
    """Write the raw file to the uploads directory; returns the stored path."""
    suffix = Path(filename).suffix.lower()
    stored = f"{uuid.uuid4().hex}{suffix}"
    path = config.UPLOAD_DIR / stored
    path.write_bytes(data)
    return str(path)


def remove_upload_file(stored_path: Optional[str]) -> None:
    """Remove a stored upload file if it resides inside UPLOAD_DIR."""
    if not stored_path:
        return
    try:
        upload_root = config.UPLOAD_DIR.resolve()
        target = Path(stored_path).resolve()
        if target.is_relative_to(upload_root) and target.is_file():
            target.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("Failed to remove upload file %s: %s", stored_path, exc)


def _candidate_payload(parsed: ParsedResume) -> Dict[str, Any]:
    return {
        "name": parsed.name or "Unknown candidate",
        "email": parsed.email,
        "phone": parsed.phone,
        "location": parsed.location,
        "filename": parsed.filename,
        "skills": parsed.skill_display,
        "skills_by_category": parsed.skills_by_category,
        "certifications": parsed.certifications,
        "experience_years": parsed.total_experience_years,
        "education": parsed.education_label,
        "summary": parsed.summary,
        "links": parsed.links,
        "sections_found": parsed.sections_found,
        "parser_backend": parsed.parser_backend,
    }


def _job_payload(parsed) -> Dict[str, Any]:
    return {
        "title": parsed.title,
        "company": parsed.company,
        "required_skills": parsed.required_skills,
        "preferred_skills": parsed.preferred_skills,
        "detected_skills": parsed.detected_skills,
        "min_experience_years": parsed.min_experience_years,
        "education": parsed.education_label,
        "seniority": parsed.seniority,
        "is_remote": parsed.is_remote,
    }


# ==========================================================================
# Health & meta
# ==========================================================================


@app.get(f"{config.API_PREFIX}/health", response_model=schemas.HealthResponse, tags=["meta"])
def health() -> Dict[str, Any]:
    """Report service status, including which ML backends actually loaded."""
    db_ok = True
    try:
        with database.session_scope() as session:
            session.execute(text("SELECT 1"))
    except Exception as exc:  # pragma: no cover
        logger.error("Database health check failed: %s", exc)
        db_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "version": APP_VERSION,
        "database": {"url": config.DATABASE_URL.split("://")[0], "connected": db_ok},
        "models": semantic.model_status(),
        "weights": config.SCORE_WEIGHTS,
        "auth": auth.describe_config(),
    }


# --------------------------------------------------------------------------
# Admin dashboard API (login + protected monitoring routes)
# --------------------------------------------------------------------------

app.include_router(admin_router)


@app.get(f"{config.API_PREFIX}/skills", response_model=schemas.SkillTaxonomyResponse, tags=["meta"])
def get_skills() -> Dict[str, Any]:
    """Return the full skill taxonomy, grouped by category."""
    grouped = skill_taxonomy.all_skills_by_category()
    return {
        "total_skills": len(skill_taxonomy.SKILL_DEFINITIONS),
        "by_category": grouped,
    }


@app.get(f"{config.API_PREFIX}/analytics", response_model=schemas.AnalyticsResponse, tags=["meta"])
def analytics(session=Depends(database.get_session)) -> Dict[str, Any]:
    """Recruitment analytics: volumes, average score, skill demand, pipeline."""
    return database.analytics(session)


# ==========================================================================
# Resumes
# ==========================================================================


@app.post(f"{config.API_PREFIX}/resumes", response_model=schemas.ResumeDetail, tags=["resumes"], status_code=201)
async def upload_resume(
    resume: UploadFile = File(..., description="PDF, DOCX or TXT resume"),
    persist: bool = Form(default=True),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """Parse a resume and store it."""
    data = _read_upload(resume)
    filename = resume.filename or "resume.txt"

    try:
        parsed = parse_resume(data, filename)
    except DocumentParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    stored_path = _save_upload(data, filename)

    if not persist:
        return schemas.ResumeDetail(**{**parsed.to_dict(), "id": 0}).model_dump()

    record = database.save_resume(session, parsed)
    record.stored_path = stored_path
    session.commit()

    payload = record.to_dict(include_text=True)
    payload["parsed"] = parsed.to_dict()
    return payload


@app.get(f"{config.API_PREFIX}/resumes", response_model=List[schemas.ResumeSummary], tags=["resumes"])
def list_resumes(
    search: Optional[str] = Query(default=None, description="Name, email or filename"),
    skill: Optional[str] = Query(default=None, description="Filter by canonical skill"),
    min_experience: Optional[float] = Query(default=None, ge=0),
    max_experience: Optional[float] = Query(default=None, ge=0),
    min_education: Optional[int] = Query(default=None, ge=0, le=5),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session=Depends(database.get_session),
) -> List[Dict[str, Any]]:
    """List stored resumes with optional search and filtering."""
    records = database.list_resumes(
        session,
        search=search,
        skill=skill,
        min_experience=min_experience,
        max_experience=max_experience,
        min_education_level=min_education,
        limit=limit,
        offset=offset,
    )
    return [record.to_dict() for record in records]


@app.get(f"{config.API_PREFIX}/resumes/{{resume_id}}", response_model=schemas.ResumeDetail, tags=["resumes"])
def get_resume(resume_id: int, session=Depends(database.get_session)) -> Dict[str, Any]:
    """Fetch one resume, including its raw text."""
    record = database.get_resume(session, resume_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Resume {resume_id} not found.")
    return record.to_dict(include_text=True)


@app.delete(f"{config.API_PREFIX}/resumes/{{resume_id}}", tags=["resumes"])
def delete_resume(resume_id: int, session=Depends(database.get_session)) -> Dict[str, Any]:
    """Delete a resume and its stored matches."""
    record = database.get_resume(session, resume_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Resume {resume_id} not found.")
    stored_path = record.stored_path
    database.delete_resume(session, resume_id)
    session.commit()
    remove_upload_file(stored_path)
    return {"deleted": True, "id": resume_id}


# ==========================================================================
# Jobs
# ==========================================================================


@app.post(f"{config.API_PREFIX}/jobs", response_model=schemas.JobDetail, tags=["jobs"], status_code=201)
def create_job(payload: schemas.JobCreate, session=Depends(database.get_session)) -> Dict[str, Any]:
    """Create a job from free text and/or explicit structured fields."""
    parsed = parse_job(
        description=payload.description,
        title=payload.title,
        company=payload.company,
        required_skills=payload.required_skills,
        preferred_skills=payload.preferred_skills,
        min_experience_years=payload.min_experience_years,
        required_education=payload.required_education,
    )
    record = database.save_job(session, parsed)
    session.commit()

    data = record.to_dict(include_text=True)
    data["parsed"] = parsed.to_dict()
    return data


@app.get(f"{config.API_PREFIX}/jobs", response_model=List[schemas.JobSummary], tags=["jobs"])
def list_jobs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session=Depends(database.get_session),
) -> List[Dict[str, Any]]:
    """List stored jobs, newest first."""
    return [record.to_dict() for record in database.list_jobs(session, limit, offset)]


@app.get(f"{config.API_PREFIX}/jobs/{{job_id}}", response_model=schemas.JobDetail, tags=["jobs"])
def get_job(job_id: int, session=Depends(database.get_session)) -> Dict[str, Any]:
    """Fetch one job description."""
    record = database.get_job(session, job_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
    return record.to_dict(include_text=True)


@app.delete(f"{config.API_PREFIX}/jobs/{{job_id}}", tags=["jobs"])
def delete_job(job_id: int, session=Depends(database.get_session)) -> Dict[str, Any]:
    """Delete a job and its stored matches."""
    if not database.delete_job(session, job_id):
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
    session.commit()
    return {"deleted": True, "id": job_id}


# ==========================================================================
# Matching
# ==========================================================================


@app.post(f"{config.API_PREFIX}/match", response_model=schemas.MatchResponse, tags=["match"])
async def match_single(
    resume: UploadFile = File(..., description="PDF, DOCX or TXT resume"),
    job_description: str = Form(default="", description="Full job description text"),
    job_title: str = Form(default=""),
    job_company: str = Form(default=""),
    required_skills: str = Form(default="", description="Comma-separated list"),
    preferred_skills: str = Form(default="", description="Comma-separated list"),
    min_experience: Optional[float] = Form(default=None),
    required_education: str = Form(default=""),
    persist: bool = Form(default=True),
    include_evidence: bool = Form(default=True),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Analyse one resume against one job description.

    This is the primary endpoint: the frontend posts multipart form data with
    the resume file plus whichever job fields the user filled in.
    """
    data = _read_upload(resume)
    filename = resume.filename or "resume.txt"

    if not job_description and not job_title and not required_skills:
        raise HTTPException(
            status_code=422,
            detail="Provide a job description, a job title, or at least one required skill.",
        )

    try:
        parsed_resume = parse_resume(data, filename)
    except DocumentParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    parsed_job = parse_job(
        description=job_description,
        title=job_title,
        company=job_company,
        required_skills=_split_csv(required_skills),
        preferred_skills=_split_csv(preferred_skills),
        min_experience_years=min_experience,
        required_education=required_education,
    )

    result = matching_engine.match(parsed_resume, parsed_job, include_sentence_evidence=include_evidence)

    response: Dict[str, Any] = {
        **result.to_dict(),
        "candidate": _candidate_payload(parsed_resume),
        "job": _job_payload(parsed_job),
        "resume_id": None,
        "job_id": None,
        "saved": False,
    }

    if persist:
        stored_path = _save_upload(data, filename)
        resume_record = database.save_resume(session, parsed_resume)
        resume_record.stored_path = stored_path

        # Reuse an identical posting instead of duplicating it.
        job_record = database.find_identical_job(session, parsed_job.title, parsed_job.description)
        if job_record is None:
            job_record = database.save_job(session, parsed_job)

        database.save_match(session, result, resume_record.id, job_record.id, rank=1)
        session.commit()

        response["resume_id"] = resume_record.id
        response["job_id"] = job_record.id
        response["saved"] = True

    return response


def _split_csv(value: str) -> List[str]:
    """Split a comma or newline separated form field into a clean list."""
    if not value:
        return []
    if isinstance(value, list):
        items: List[str] = []
        for entry in value:
            items.extend(_split_csv(entry))
        return items

    parts = [part.strip() for chunk in str(value).split("\n") for part in chunk.split(",")]
    return [part for part in parts if part]


# ==========================================================================
# Future enhancements
# ==========================================================================
# Skill gap analysis, job recommendations, resume improvement, interview
# question generation and semantic candidate search.
#
# All five share the same resolution logic: identify a resume (uploaded or
# stored) and a job (stored or supplied inline), then hand two in-memory
# objects to a pure engine module.


def _resolve_resume(
    session,
    resume_id: Optional[int],
    upload: Optional[UploadFile],
):
    """Return a ParsedResume from either a stored id or an uploaded file."""
    if upload is not None:
        data = _read_upload(upload)
        try:
            return parse_resume(data, upload.filename or "resume.txt")
        except DocumentParseError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    if resume_id is None:
        raise HTTPException(
            status_code=422,
            detail="Provide either a 'resume' file upload or a stored 'resume_id'.",
        )

    record = database.get_resume(session, resume_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Resume {resume_id} not found.")

    # Rebuild the structured payload saved at upload time. Falling back to the
    # stored raw text keeps this working even if the parser has changed since.
    parsed_data = database.loads_json(record.parsed_json, {})
    if parsed_data:
        try:
            return ParsedResume(**_resume_payload_fields(parsed_data))
        except (TypeError, ValueError) as exc:
            logger.debug("Stored resume payload unusable (%s); reparsing.", exc)

    if not record.raw_text:
        raise HTTPException(
            status_code=422,
            detail="Stored resume has no text. Upload the file again.",
        )
    return parse_resume(record.raw_text.encode("utf-8"), record.filename)


def _resume_payload_fields(parsed_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Rebuild a :class:`ParsedResume` keyword set from stored JSON.

    ``to_dict()`` flattens the nested dataclasses to plain dicts, so the nested
    lists must be converted back - otherwise downstream code that reads
    ``entry.title`` fails on a dict.
    """
    fields = ParsedResume.__dataclass_fields__
    data = {key: value for key, value in parsed_data.items() if key in fields}

    def _rebuild(items, dataclass_type):
        if not isinstance(items, list):
            return items
        allowed = dataclass_type.__dataclass_fields__
        return [
            dataclass_type(**{k: v for k, v in item.items() if k in allowed})
            if isinstance(item, dict)
            else item
            for item in items
        ]

    data["experience"] = _rebuild(data.get("experience"), ExperienceEntry)
    data["education"] = _rebuild(data.get("education"), EducationEntry)
    return data


def _resolve_job(session, job_id: Optional[int], **fields):
    """Return a ParsedJob from a stored id or the supplied inline fields."""
    if job_id is not None:
        record = database.get_job(session, job_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
        return parse_job(
            description=record.description,
            title=record.title,
            company=record.company,
            required_skills=record.required_skill_list,
            preferred_skills=record.preferred_skill_list,
            min_experience_years=record.min_experience_years,
            required_education=record.education_label,
        )

    if not any(
        fields.get(key)
        for key in ("job_description", "job_title", "required_skills")
    ):
        raise HTTPException(
            status_code=422,
            detail="Provide a 'job_id', or a job description, title, or required skills.",
        )

    return parse_job(
        description=fields.get("job_description") or "",
        title=fields.get("job_title") or "",
        company=fields.get("job_company") or "",
        required_skills=fields.get("required_skills") or [],
        preferred_skills=fields.get("preferred_skills") or [],
        min_experience_years=fields.get("min_experience_years"),
        required_education=fields.get("required_education") or "",
    )


def _candidate_summary(parsed_resume: ParsedResume) -> Dict[str, Any]:
    return {
        "name": parsed_resume.name,
        "experience_years": parsed_resume.total_experience_years,
        "education": parsed_resume.education_label,
        "skill_count": len(parsed_resume.skills),
        "skills": parsed_resume.skill_display,
    }


def _job_summary(parsed_job) -> Dict[str, Any]:
    return {
        "title": parsed_job.title,
        "company": parsed_job.company,
        "required_skills": [
            skill_taxonomy.display_name(skill) for skill in parsed_job.required_skills
        ],
        "min_experience_years": parsed_job.min_experience_years,
        "seniority": parsed_job.seniority,
    }


@app.post(f"{config.API_PREFIX}/gaps", response_model=schemas.GapAnalysisResponse, tags=["enhancements"])
async def analyse_skill_gaps(
    resume: Optional[UploadFile] = File(default=None, description="PDF, DOCX or TXT resume"),
    resume_id: Optional[int] = Form(default=None),
    job_id: Optional[int] = Form(default=None),
    job_description: str = Form(default=""),
    job_title: str = Form(default=""),
    job_company: str = Form(default=""),
    required_skills: str = Form(default=""),
    preferred_skills: str = Form(default=""),
    min_experience: Optional[float] = Form(default=None),
    required_education: str = Form(default=""),
    include_resources: bool = Form(default=True),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Identify what is missing for a role, how much each gap costs, and what to
    do about it.
    """
    parsed_resume = _resolve_resume(session, resume_id, resume)
    parsed_job = _resolve_job(
        session,
        job_id,
        job_description=job_description,
        job_title=job_title,
        job_company=job_company,
        required_skills=_split_csv(required_skills),
        preferred_skills=_split_csv(preferred_skills),
        min_experience_years=min_experience,
        required_education=required_education,
    )

    analysis = gap_analysis.analyse_gaps(
        parsed_resume, parsed_job, include_resources=include_resources
    )
    analysis["candidate"] = _candidate_summary(parsed_resume)
    analysis["job"] = _job_summary(parsed_job)
    return analysis


@app.post(f"{config.API_PREFIX}/recommendations/jobs", response_model=schemas.RecommendationResponse, tags=["enhancements"])
async def recommend_jobs_endpoint(
    resume: Optional[UploadFile] = File(default=None),
    resume_id: Optional[int] = Form(default=None),
    limit: int = Form(default=10, ge=1, le=50),
    include_blocked: bool = Form(default=True),
    include_investments: bool = Form(default=True),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Rank every stored job for one candidate, with the reasoning.

    Also reports which single skill would unlock the most roles.
    """
    parsed_resume = _resolve_resume(session, resume_id, resume)

    jobs = database.list_jobs(session, limit=500)
    job_records = [job.to_dict() for job in jobs]

    if not job_records:
        return {
            "summary": "No jobs are stored yet, so there is nothing to recommend. "
            "Analyse a resume against a job description first.",
            "candidate": _candidate_summary(parsed_resume),
            "total_jobs_considered": 0,
            "total_recommended": 0,
            "total_blocked": 0,
            "top_match": None,
            "recommendations": [],
            "investments": {"total_distinct_gaps": 0, "investments": []},
        }

    payload = job_recommendations.recommend_jobs(
        parsed_resume, job_records, limit=limit, include_blocked=include_blocked
    )

    if include_investments:
        payload["investments"] = job_recommendations.recommended_skill_investments(
            parsed_resume, job_records
        )
    else:
        payload["investments"] = {"total_distinct_gaps": 0, "investments": []}

    return payload


@app.post(f"{config.API_PREFIX}/improvements", response_model=schemas.ImprovementResponse, tags=["enhancements"])
async def improve_resume(
    resume: Optional[UploadFile] = File(default=None),
    resume_id: Optional[int] = Form(default=None),
    job_id: Optional[int] = Form(default=None),
    job_description: str = Form(default=""),
    job_title: str = Form(default=""),
    job_company: str = Form(default=""),
    required_skills: str = Form(default=""),
    preferred_skills: str = Form(default=""),
    min_experience: Optional[float] = Form(default=None),
    required_education: str = Form(default=""),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Review a resume and return prioritised, evidence-backed suggestions.

    Supplying a job adds keyword coverage against that role.
    """
    parsed_resume = _resolve_resume(session, resume_id, resume)

    parsed_job = None
    if job_id is not None or job_description or job_title or required_skills:
        parsed_job = _resolve_job(
            session,
            job_id,
            job_description=job_description,
            job_title=job_title,
            job_company=job_company,
            required_skills=_split_csv(required_skills),
            preferred_skills=_split_csv(preferred_skills),
            min_experience_years=min_experience,
            required_education=required_education,
        )

    review = resume_improvement.review_resume(parsed_resume, parsed_job)
    review["before_after"] = resume_improvement.before_after_examples(review["suggestions"])
    review["candidate"] = _candidate_summary(parsed_resume)
    review["job"] = _job_summary(parsed_job) if parsed_job else {}
    return review


@app.post(f"{config.API_PREFIX}/interview-questions", response_model=schemas.InterviewGuideResponse, tags=["enhancements"])
async def interview_questions(
    resume: Optional[UploadFile] = File(default=None),
    resume_id: Optional[int] = Form(default=None),
    job_id: Optional[int] = Form(default=None),
    job_description: str = Form(default=""),
    job_title: str = Form(default=""),
    job_company: str = Form(default=""),
    required_skills: str = Form(default=""),
    preferred_skills: str = Form(default=""),
    min_experience: Optional[float] = Form(default=None),
    required_education: str = Form(default=""),
    per_skill: int = Form(default=1, ge=1, le=3),
    behavioural_limit: int = Form(default=5, ge=0, le=10),
    include_candidate_specific: bool = Form(default=True),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Generate a role-specific interview guide.

    Questions are derived from the role's requirements and framed by what this
    candidate has and has not demonstrated.
    """
    parsed_resume = _resolve_resume(session, resume_id, resume)
    parsed_job = _resolve_job(
        session,
        job_id,
        job_description=job_description,
        job_title=job_title,
        job_company=job_company,
        required_skills=_split_csv(required_skills),
        preferred_skills=_split_csv(preferred_skills),
        min_experience_years=min_experience,
        required_education=required_education,
    )

    return interview_generator.generate_questions(
        parsed_resume,
        parsed_job,
        per_skill=per_skill,
        behavioural_limit=behavioural_limit,
        include_candidate_specific=include_candidate_specific,
    )


# --------------------------------------------------------------------------
# Semantic candidate search
# --------------------------------------------------------------------------

#: Cached corpus so repeated searches do not re-embed every resume.
_SEARCH_CORPUS_LOCK = threading.Lock()
_SEARCH_CORPUS: Optional[Any] = None
_SEARCH_CORPUS_SIGNATURE: Optional[Tuple[int, ...]] = None


def _build_search_corpus(session) -> Any:
    """
    Build (or reuse) a searchable snapshot of the stored resumes.

    Rebuilding is cheap relative to embedding, so the cache is invalidated
    whenever the set of resume IDs changes - which keeps results correct after
    an upload, deletion, or swap without a manual refresh.
    """
    global _SEARCH_CORPUS, _SEARCH_CORPUS_SIGNATURE

    records = list(database.list_resumes(session, limit=500))
    signature = tuple(record.id for record in records)

    with _SEARCH_CORPUS_LOCK:
        if signature == _SEARCH_CORPUS_SIGNATURE and _SEARCH_CORPUS is not None:
            return _SEARCH_CORPUS

        payloads = [record.to_dict(include_text=True) for record in records]
        documents = [candidate_search.SearchCorpus.document_for(payload) for payload in payloads]
        _SEARCH_CORPUS = candidate_search.SearchCorpus(documents, payloads)
        _SEARCH_CORPUS_SIGNATURE = signature
        return _SEARCH_CORPUS


@app.post(f"{config.API_PREFIX}/search/candidates", response_model=schemas.CandidateSearchResponse, tags=["enhancements"])
def search_candidates_endpoint(
    query: str = Form(..., description="Describe the candidate you are looking for"),
    limit: int = Form(default=10, ge=1, le=50),
    min_relevance: float = Form(default=0.0, ge=0.0, le=100.0),
    skills: str = Form(default="", description="Comma-separated skills that must be present"),
    min_experience: Optional[float] = Form(default=None, ge=0),
    min_education_level: Optional[int] = Form(default=None, ge=0, le=5),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Find candidates by describing them in plain language.

    Ranked by meaning rather than exact keywords, so "someone who has run
    Kubernetes in production" also surfaces resumes that say "container
    orchestration at scale".
    """
    corpus = _build_search_corpus(session)

    result = candidate_search.search_candidates(
        query,
        corpus,
        limit=limit,
        # The API expresses relevance as a 0-100 percentage.
        min_score=(min_relevance / 100.0) if min_relevance else 0.0,
        required_skills=_split_csv(skills),
        min_experience=min_experience,
        min_education_level=min_education_level,
    )
    result["suggested_queries"] = candidate_search.suggest_queries(corpus.records)
    return result


@app.post(f"{config.API_PREFIX}/match/batch", response_model=schemas.BatchMatchResponse, tags=["match"])
async def match_batch(
    resumes: List[UploadFile] = File(..., description="Up to 50 resumes"),
    job_id: Optional[int] = Form(default=None),
    job_description: str = Form(default=""),
    job_title: str = Form(default=""),
    required_skills: str = Form(default=""),
    preferred_skills: str = Form(default=""),
    min_experience: Optional[float] = Form(default=None),
    required_education: str = Form(default=""),
    persist: bool = Form(default=True),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Score many resumes against one job and return a ranked leaderboard.

    Provide either an existing ``job_id`` or the job fields directly.
    """
    if not resumes:
        raise HTTPException(status_code=422, detail="Upload at least one resume.")
    if len(resumes) > config.MAX_BATCH_RESUMES:
        raise HTTPException(
            status_code=422,
            detail=f"Too many resumes. The limit is {config.MAX_BATCH_RESUMES}.",
        )

    # ---- Resolve the job -------------------------------------------------
    job_record = None
    if job_id is not None:
        job_record = database.get_job(session, job_id)
        if job_record is None:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")
        parsed_job = parse_job(
            description=job_record.description,
            title=job_record.title,
            company=job_record.company,
            required_skills=job_record.required_skill_list,
            preferred_skills=job_record.preferred_skill_list,
            min_experience_years=job_record.min_experience_years,
            required_education=job_record.education_label,
        )
    else:
        if not job_description and not job_title and not required_skills:
            raise HTTPException(
                status_code=422,
                detail="Provide either a job_id or the job description fields.",
            )
        parsed_job = parse_job(
            description=job_description,
            title=job_title,
            required_skills=_split_csv(required_skills),
            preferred_skills=_split_csv(preferred_skills),
            min_experience_years=min_experience,
            required_education=required_education,
        )

    # ---- Parse and score every resume ------------------------------------
    scored = []
    for upload in resumes:
        try:
            data = _read_upload(upload)
        except HTTPException as exc:
            logger.warning("Skipping %s: %s", upload.filename, exc.detail)
            continue

        try:
            parsed_resume = parse_resume(data, upload.filename or "resume.txt")
        except DocumentParseError as exc:
            logger.warning("Skipping %s: %s", upload.filename, exc)
            continue

        result = matching_engine.match(parsed_resume, parsed_job, include_sentence_evidence=False)
        scored.append((parsed_resume, result, data, upload.filename or "resume.txt"))

    if not scored:
        raise HTTPException(
            status_code=422,
            detail="None of the uploaded files could be read as resumes.",
        )

    ranked = matching_engine.rank_candidates([(resume, result) for resume, result, _, _ in scored])

    # ---- Persist ---------------------------------------------------------
    job_id_out = job_record.id if job_record else None
    if persist:
        if job_record is None:
            existing = database.find_identical_job(session, parsed_job.title, parsed_job.description)
            job_record = existing or database.save_job(session, parsed_job)
            session.flush()
            job_id_out = job_record.id

        resume_id_by_rank = {}
        for position, (parsed_resume, result, data, filename) in enumerate(scored, start=1):
            stored_path = _save_upload(data, filename)
            resume_record = database.save_resume(session, parsed_resume)
            resume_record.stored_path = stored_path
            session.flush()
            match_record = database.save_match(
                session, result, resume_record.id, job_record.id, rank=position
            )
            session.flush()
            resume_id_by_rank[position] = (resume_record.id, match_record.id)

        session.commit()

        for entry in ranked:
            position = entry["rank"]
            if position in resume_id_by_rank:
                entry["resume_id"], entry["match_id"] = resume_id_by_rank[position]

    # ---- Score distribution for the histogram ----------------------------
    distribution = {"0-20": 0, "20-40": 0, "40-60": 0, "60-80": 0, "80-100": 0}
    for entry in ranked:
        score = entry["score"]
        if score < 20:
            distribution["0-20"] += 1
        elif score < 40:
            distribution["20-40"] += 1
        elif score < 60:
            distribution["40-60"] += 1
        elif score < 80:
            distribution["60-80"] += 1
        else:
            distribution["80-100"] += 1

    return {
        "job": {**_job_payload(parsed_job), "id": job_id_out},
        "total_candidates": len(ranked),
        "ranked": ranked,
        "score_distribution": distribution,
    }


@app.get(f"{config.API_PREFIX}/jobs/{{job_id}}/candidates", response_model=schemas.BatchMatchResponse, tags=["match"])
def ranked_candidates(
    job_id: int,
    min_score: Optional[float] = Query(default=None, ge=0, le=100),
    max_score: Optional[float] = Query(default=None, ge=0, le=100),
    skill: Optional[str] = Query(default=None, description="Candidate must have this skill"),
    min_experience: Optional[float] = Query(default=None, ge=0),
    stage: Optional[str] = Query(default=None, description="Pipeline stage filter"),
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """
    Read the stored leaderboard for a job, with search and filtering.

    This is what powers the candidate dashboard.
    """
    job_record = database.get_job(session, job_id)
    if job_record is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found.")

    records = database.matches_for_job(session, job_id)
    ranked: List[Dict[str, Any]] = []

    for match in records:
        if match.resume is None:
            continue

        if min_score is not None and match.score < min_score:
            continue
        if max_score is not None and match.score > max_score:
            continue
        if min_experience is not None and (match.resume.experience_years or 0) < min_experience:
            continue
        if stage and match.stage != stage:
            continue

        resume_skills = match.resume.skill_list
        if skill and skill.lower() not in resume_skills:
            continue

        result = database.loads_json(match.result_json, {})
        entry: Dict[str, Any] = {
            "rank": 0,
            "score": match.score,
            "verdict": match.verdict,
            "skills_score": next(
                (c.get("score", 0) for c in result.get("components", []) if c.get("name") == "skills"),
                0.0,
            ),
            "candidate": {
                "name": match.resume.name or f"Candidate #{match.resume_id}",
                "email": match.resume.email,
                "filename": match.resume.filename,
                "skills": match.resume.display_skills,
                "skills_by_category": match.resume.grouped_skills,
                "experience_years": match.resume.experience_years,
                "education": match.resume.education_label,
                "location": match.resume.location,
            },
            "matched_skills": database.loads_json(match.matched_skills, []),
            "missing_skills": database.loads_json(match.missing_skills, []),
            "components": database.loads_json(match.components, []),
            "resume_id": match.resume_id,
            "match_id": match.id,
            "stage": match.stage,
            "notes": match.notes,
            "created_at": match.created_at.isoformat() if match.created_at else None,
        }
        ranked.append(entry)

    ranked.sort(key=lambda item: item["score"], reverse=True)
    for position, entry in enumerate(ranked, start=1):
        entry["rank"] = position

    distribution = {"0-20": 0, "20-40": 0, "40-60": 0, "60-80": 0, "80-100": 0}
    for entry in ranked:
        score = entry["score"]
        if score < 20:
            distribution["0-20"] += 1
        elif score < 40:
            distribution["20-40"] += 1
        elif score < 60:
            distribution["40-60"] += 1
        elif score < 80:
            distribution["60-80"] += 1
        else:
            distribution["80-100"] += 1

    return {
        "job": job_record.to_dict(),
        "total_candidates": len(ranked),
        "ranked": ranked,
        "score_distribution": distribution,
    }


@app.get(f"{config.API_PREFIX}/matches/{{match_id}}", tags=["match"])
def get_match(match_id: int, session=Depends(database.get_session)) -> Dict[str, Any]:
    """Fetch the full stored explainable result for one match."""
    record = session.get(database.Match, match_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found.")

    return {
        **record.to_dict(include_text=True),
        "resume": record.resume.to_dict() if record.resume else None,
        "job": record.job.to_dict(include_text=True) if record.job else None,
    }


@app.patch(f"{config.API_PREFIX}/matches/{{match_id}}/stage", tags=["match"])
def update_stage(
    match_id: int,
    payload: schemas.StageUpdate,
    session=Depends(database.get_session),
) -> Dict[str, Any]:
    """Move a candidate through the pipeline and attach reviewer notes."""
    try:
        record = database.update_stage(session, match_id, payload.stage, payload.notes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if record is None:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found.")
    session.commit()
    return record.to_dict()


# ==========================================================================
# Static frontend
# ==========================================================================

_FRONTEND_DIR = config.PROJECT_ROOT / "frontend"
_ASSETS_DIR = _FRONTEND_DIR / "assets"

def _safe_static_file(root: Path, rel_path: str, not_found_detail: str = "Not found.") -> FileResponse:
    """Serve a file only if it resolves inside ``root`` and exists."""
    root_resolved = root.resolve()
    target = (root_resolved / rel_path).resolve()
    if not target.is_relative_to(root_resolved) or not target.is_file():
        raise HTTPException(status_code=404, detail=not_found_detail)
    return FileResponse(target)


if _FRONTEND_DIR.is_dir():
    if _ASSETS_DIR.is_dir():
        app.mount("/assets", StaticFiles(directory=_ASSETS_DIR), name="assets")
    else:
        logger.warning("Frontend assets directory not found at %s", _ASSETS_DIR)

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(_FRONTEND_DIR / "index.html")

    @app.get("/admin", include_in_schema=False)
    @app.get("/admin/", include_in_schema=False)
    def serve_admin() -> FileResponse:
        """The admin dashboard. Data access is gated by the API, not this page."""
        return FileResponse(_FRONTEND_DIR / "admin.html")

    @app.get("/css/{path:path}", include_in_schema=False)
    def serve_css(path: str) -> FileResponse:
        return _safe_static_file(_FRONTEND_DIR / "css", path, "Stylesheet not found.")

    @app.get("/js/{path:path}", include_in_schema=False)
    def serve_js(path: str) -> FileResponse:
        return _safe_static_file(_FRONTEND_DIR / "js", path, "Script not found.")
else:  # pragma: no cover
    logger.warning("Frontend directory not found at %s", _FRONTEND_DIR)


# Sample resumes and job descriptions, served so the UI can offer a
# "load sample" affordance without the user hunting for files on disk.
_SAMPLES_DIR = config.PROJECT_ROOT / "samples"

if _SAMPLES_DIR.is_dir():
    @app.get("/samples", include_in_schema=False)
    def list_samples() -> Dict[str, List[str]]:
        return {
            "resumes": sorted(p.name for p in _SAMPLES_DIR.glob("*resume*")),
            "jobs": sorted(p.name for p in _SAMPLES_DIR.glob("*job*")),
        }

    @app.get("/samples/{path:path}", include_in_schema=False)
    def serve_sample(path: str) -> FileResponse:
        return _safe_static_file(_SAMPLES_DIR, path, "Sample not found.")


def run() -> None:  # pragma: no cover
    """Convenience entry point: ``python -m backend.main``."""
    import uvicorn

    uvicorn.run("backend.main:app", host=config.APP_HOST, port=config.APP_PORT, reload=False)


if __name__ == "__main__":  # pragma: no cover
    run()