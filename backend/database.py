"""
Database layer.

SQLAlchemy ORM with a SQLite default. The URL is configurable via
``ARM_DATABASE_URL`` so the same models run on PostgreSQL without code changes
(change ``sqlite://`` to ``postgresql://`` and install ``psycopg2-binary``).
"""

from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Generator, Iterable, List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
    func,
    select,
)
from sqlalchemy.orm import Session, declarative_base, joinedload, relationship, sessionmaker

from . import config

logger = logging.getLogger(__name__)

Base = declarative_base()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------
# Engine / session
# --------------------------------------------------------------------------

_connect_args: Dict[str, Any] = {}
if config.DATABASE_URL.startswith("sqlite"):
    # FastAPI runs handlers in a thread pool; SQLite needs this to be safe.
    _connect_args = {"check_same_thread": False}

engine = create_engine(
    config.DATABASE_URL,
    connect_args=_connect_args,
    pool_pre_ping=not config.DATABASE_URL.startswith("sqlite"),
    echo=False,
    future=True,
)

def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


if config.DATABASE_URL.startswith("sqlite"):
    event.listen(engine, "connect", _set_sqlite_pragmas)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def init_db() -> None:
    """Create tables if they do not exist. Safe to call repeatedly."""
    Base.metadata.create_all(bind=engine)
    logger.info("Database ready at %s", config.DATABASE_URL)


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Transactional session context manager."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a session per request."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


# --------------------------------------------------------------------------
# Models
# --------------------------------------------------------------------------


class Resume(Base):
    """A parsed resume."""

    __tablename__ = "resumes"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    stored_path = Column(String(512), default="")

    name = Column(String(160), index=True)
    email = Column(String(255), index=True)
    phone = Column(String(64))
    location = Column(String(160))

    raw_text = Column(Text, default="")
    word_count = Column(Integer, default=0)

    skills = Column(Text, default="[]")            # JSON list of canonical keys
    skill_display = Column(Text, default="[]")     # JSON list of display names
    skills_by_category = Column(Text, default="{}")
    certifications = Column(Text, default="[]")
    links = Column(Text, default="[]")
    summary = Column(Text, default="")

    experience_years = Column(Float, default=0.0)
    education_level = Column(Integer, default=0)
    education_label = Column(String(80), default="")
    sections_found = Column(Text, default="[]")
    parser_backend = Column(String(64), default="")

    # Full structured payload, so a parsing change never loses past data.
    parsed_json = Column(Text, default="{}")

    created_at = Column(DateTime(timezone=True), default=_utcnow, index=True)

    matches = relationship("Match", back_populates="resume", cascade="all, delete-orphan")

    @property
    def skill_list(self) -> List[str]:
        return _loads(self.skills, [])

    @property
    def display_skills(self) -> List[str]:
        return _loads(self.skill_display, [])

    @property
    def grouped_skills(self) -> Dict[str, List[str]]:
        return _loads(self.skills_by_category, {})

    @property
    def certification_list(self) -> List[str]:
        return _loads(self.certifications, [])

    @property
    def link_list(self) -> List[str]:
        return _loads(self.links, [])

    def to_dict(self, include_text: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "filename": self.filename,
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "location": self.location,
            "word_count": self.word_count,
            "skills": self.skill_list,
            "skill_display": self.display_skills,
            "skills_by_category": self.grouped_skills,
            "certifications": self.certification_list,
            "links": self.link_list,
            "summary": self.summary,
            "experience_years": self.experience_years,
            "education_level": self.education_level,
            "education_label": self.education_label,
            "sections_found": _loads(self.sections_found, []),
            "parser_backend": self.parser_backend,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_text:
            data["raw_text"] = self.raw_text
            data["parsed"] = _loads(self.parsed_json, {})
        return data


class Job(Base):
    """A job description."""

    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    company = Column(String(160), default="")
    description = Column(Text, default="")

    required_skills = Column(Text, default="[]")
    preferred_skills = Column(Text, default="[]")
    detected_skills = Column(Text, default="[]")
    skills_by_category = Column(Text, default="{}")
    certifications = Column(Text, default="[]")
    responsibilities = Column(Text, default="[]")

    min_experience_years = Column(Float, default=0.0)
    max_experience_years = Column(Float, default=0.0)
    education_level = Column(Integer, default=0)
    education_label = Column(String(80), default="")
    seniority = Column(String(40), default="")
    is_remote = Column(Boolean, default=False)

    parsed_json = Column(Text, default="{}")

    created_at = Column(DateTime(timezone=True), default=_utcnow, index=True)

    matches = relationship("Match", back_populates="job", cascade="all, delete-orphan")

    @property
    def required_skill_list(self) -> List[str]:
        return _loads(self.required_skills, [])

    @property
    def preferred_skill_list(self) -> List[str]:
        return _loads(self.preferred_skills, [])

    @property
    def certification_list(self) -> List[str]:
        return _loads(self.certifications, [])

    def to_dict(self, include_text: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "company": self.company,
            "required_skills": self.required_skill_list,
            "preferred_skills": self.preferred_skill_list,
            "detected_skills": _loads(self.detected_skills, []),
            "skills_by_category": _loads(self.skills_by_category, {}),
            "certifications": self.certification_list,
            "responsibilities": _loads(self.responsibilities, []),
            "min_experience_years": self.min_experience_years,
            "max_experience_years": self.max_experience_years,
            "education_level": self.education_level,
            "education_label": self.education_label,
            "seniority": self.seniority,
            "is_remote": self.is_remote,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_text:
            data["description"] = self.description
            data["parsed"] = _loads(self.parsed_json, {})
        return data


class Match(Base):
    """A stored compatibility score between one resume and one job."""

    __tablename__ = "matches"
    __table_args__ = (
        Index("ix_matches_job_score", "job_id", "score"),
    )

    id = Column(Integer, primary_key=True, index=True)
    resume_id = Column(Integer, ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), index=True)

    score = Column(Float, default=0.0, index=True)
    verdict = Column(String(40), default="")
    rank = Column(Integer, default=0)

    matched_skills = Column(Text, default="[]")
    missing_skills = Column(Text, default="[]")
    components = Column(Text, default="[]")
    result_json = Column(Text, default="{}")

    # Recruiter workflow state.
    stage = Column(String(40), default="applied", index=True)
    notes = Column(Text, default="")

    created_at = Column(DateTime(timezone=True), default=_utcnow, index=True)

    resume = relationship("Resume", back_populates="matches")
    job = relationship("Job", back_populates="matches")

    def to_dict(self, include_text: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "resume_id": self.resume_id,
            "job_id": self.job_id,
            "score": self.score,
            "verdict": self.verdict,
            "rank": self.rank,
            "stage": self.stage,
            "notes": self.notes,
            "matched_skills": _loads(self.matched_skills, []),
            "missing_skills": _loads(self.missing_skills, []),
            "components": _loads(self.components, []),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
        if include_text:
            data["result"] = _loads(self.result_json, {})
        return data


#: Allowed pipeline stages for a candidate.
PIPELINE_STAGES = ["applied", "under_review", "interview", "offer", "rejected"]


class AdminSession(Base):
    """
    An administrator login session.

    Only the SHA-256 digest of the session token is stored, so a database dump
    cannot be replayed as a valid cookie.
    """

    __tablename__ = "admin_sessions"

    id = Column(Integer, primary_key=True, index=True)
    token_digest = Column(String(64), unique=True, index=True, nullable=False)
    admin_id = Column(String(100), nullable=False, index=True)

    created_at = Column(DateTime(timezone=True), default=_utcnow, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    revoked = Column(Boolean, default=False, index=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)

    ip = Column(String(64), default="")
    user_agent = Column(String(255), default="")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "admin_id": self.admin_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "revoked": self.revoked,
            "ip": self.ip,
            "user_agent": self.user_agent,
        }


class AuditLog(Base):
    """Record of administrative actions, for accountability."""

    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    admin_id = Column(String(100), default="")
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(40), default="")
    target_id = Column(Integer, nullable=True)
    detail = Column(Text, default="")
    ip = Column(String(64), default="")
    created_at = Column(DateTime(timezone=True), default=_utcnow, index=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "admin_id": self.admin_id,
            "action": self.action,
            "target_type": self.target_type,
            "target_id": self.target_id,
            "detail": self.detail,
            "ip": self.ip,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def record_audit(
    session: Session,
    action: str,
    admin_id: str = "",
    target_type: str = "",
    target_id: Optional[int] = None,
    detail: str = "",
    ip: str = "",
) -> AuditLog:
    """Append an entry to the audit log."""
    entry = AuditLog(
        admin_id=admin_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
        ip=ip[:64],
    )
    session.add(entry)
    return entry


def list_audit_log(session: Session, limit: int = 50) -> List[AuditLog]:
    query = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
    return list(session.execute(query).scalars().all())


# --------------------------------------------------------------------------
# Admin: cross-job candidate monitoring
# --------------------------------------------------------------------------


def all_candidates(
    session: Session,
    search: Optional[str] = None,
    job_id: Optional[int] = None,
    stage: Optional[str] = None,
    skill: Optional[str] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    min_experience: Optional[float] = None,
    limit: int = 100,
    offset: int = 0,
    sort: str = "score",
) -> Dict[str, Any]:
    """
    Every scored candidate across all jobs, with filtering, sorting and paging.

    This is the admin dashboard's main data source: one row per match, joined to
    its resume and job, so a recruiter can compare candidates side by side
    rather than job by job.
    """
    query = (
        select(Match, Resume, Job)
        .join(Resume, Match.resume_id == Resume.id)
        .join(Job, Match.job_id == Job.id)
    )

    if job_id is not None:
        query = query.where(Match.job_id == job_id)
    if stage:
        query = query.where(Match.stage == stage)
    if min_score is not None:
        query = query.where(Match.score >= min_score)
    if max_score is not None:
        query = query.where(Match.score <= max_score)
    if min_experience is not None:
        query = query.where(Resume.experience_years >= min_experience)
    if skill:
        query = query.where(Resume.skills.like(f'%"{skill.lower()}"%'))
    if search:
        pattern = f"%{search.lower()}%"
        query = query.where(
            (func.lower(Resume.name).like(pattern))
            | (func.lower(Resume.email).like(pattern))
            | (func.lower(Resume.filename).like(pattern))
            | (func.lower(Job.title).like(pattern))
        )

    # --- Total before paging, so the UI can show "showing X of Y" ----------
    total = session.execute(
        query.with_only_columns(func.count(Match.id))
    ).scalar() or 0

    order = {
        "score": Match.score.desc(),
        "score_asc": Match.score.asc(),
        "recent": Match.created_at.desc(),
        "name": func.lower(Resume.name).asc(),
        "experience": Resume.experience_years.desc(),
        "stage": Match.stage.asc(),
    }.get(sort, Match.score.desc())

    rows = session.execute(
        query.order_by(order, Match.id.desc()).limit(limit).offset(offset)
    ).all()

    candidates: List[Dict[str, Any]] = []
    for match, resume, job in rows:
        result = loads_json(match.result_json, {})
        candidates.append(
            {
                "match_id": match.id,
                "resume_id": resume.id,
                "job_id": job.id,
                "score": match.score,
                "verdict": match.verdict,
                "stage": match.stage,
                "notes": match.notes,
                "created_at": match.created_at.isoformat() if match.created_at else None,
                "candidate": {
                    "name": resume.name or f"Candidate #{resume.id}",
                    "email": resume.email,
                    "phone": resume.phone,
                    "location": resume.location,
                    "filename": resume.filename,
                    "skills": resume.display_skills,
                    "skills_by_category": resume.grouped_skills,
                    "experience_years": resume.experience_years,
                    "education": resume.education_label,
                },
                "job": {
                    "id": job.id,
                    "title": job.title,
                    "company": job.company,
                    "seniority": job.seniority,
                },
                "matched_skills": loads_json(match.matched_skills, []),
                "missing_skills": loads_json(match.missing_skills, []),
                "components": loads_json(match.components, []),
                "skills_score": next(
                    (
                        c.get("score", 0)
                        for c in result.get("components", [])
                        if c.get("name") == "skills"
                    ),
                    0.0,
                ),
            }
        )

    return {"total": total, "candidates": candidates}


def admin_overview(session: Session) -> Dict[str, Any]:
    """
    Aggregate statistics across every resume, job and match.

    Includes the skill-gap analysis that identifies the most frequently missing
    requirements across the whole pipeline.
    """
    total_resumes = session.execute(select(func.count(Resume.id))).scalar() or 0
    total_jobs = session.execute(select(func.count(Job.id))).scalar() or 0
    total_matches = session.execute(select(func.count(Match.id))).scalar() or 0

    average_score = float(
        session.execute(select(func.avg(Match.score))).scalar() or 0.0
    )

    highest = session.execute(
        select(Match, Resume, Job)
        .join(Resume, Match.resume_id == Resume.id)
        .join(Job, Match.job_id == Job.id)
        .order_by(Match.score.desc())
        .limit(1)
    ).first()
    lowest = session.execute(
        select(Match, Resume, Job)
        .join(Resume, Match.resume_id == Resume.id)
        .join(Job, Match.job_id == Job.id)
        .order_by(Match.score.asc())
        .limit(1)
    ).first()

    # --- Score bands ----------------------------------------------------
    scores = [row[0] for row in session.execute(select(Match.score)).all()]
    bands = {"0-20": 0, "20-40": 0, "40-60": 0, "60-80": 0, "80-100": 0}
    for score in scores:
        if score < 20:
            bands["0-20"] += 1
        elif score < 40:
            bands["20-40"] += 1
        elif score < 60:
            bands["40-60"] += 1
        elif score < 80:
            bands["60-80"] += 1
        else:
            bands["80-100"] += 1

    # --- Pipeline -------------------------------------------------------
    stage_rows = session.execute(
        select(Match.stage, func.count(Match.id)).group_by(Match.stage)
    ).all()
    pipeline = {stage: stages for stage, stages in stage_rows}
    pipeline = {stage: pipeline.get(stage, 0) for stage in PIPELINE_STAGES}

    # --- Skill demand (present in resumes) and gaps (missing from them) ---
    skill_counts: Dict[str, int] = {}
    for raw in session.execute(
        select(Resume.skills).where(Resume.skills != "[]")
    ).scalars().all():
        for skill in loads_json(raw, []):
            skill_counts[skill] = skill_counts.get(skill, 0) + 1

    gap_counts: Dict[str, int] = {}
    for raw in session.execute(
        select(Match.missing_skills).where(Match.missing_skills != "[]")
    ).scalars().all():
        for skill in loads_json(raw, []):
            gap_counts[skill] = gap_counts.get(skill, 0) + 1

    def _decorate(name: str, count: int) -> Dict[str, Any]:
        from . import skill_taxonomy as taxonomy

        canonical = taxonomy.canonicalize(name) or name.lower()
        return {
            "skill": name,
            "canonical": canonical,
            "category": taxonomy.category_of(canonical),
            "count": count,
        }

    top_skills = [
        _decorate(skill, count)
        for skill, count in sorted(skill_counts.items(), key=lambda i: i[1], reverse=True)[:12]
    ]
    top_gaps = [
        _decorate(skill, count)
        for skill, count in sorted(gap_counts.items(), key=lambda i: i[1], reverse=True)[:12]
    ]

    # --- Per-job rollup --------------------------------------------------
    job_rows = session.execute(
        select(
            Job.id,
            Job.title,
            Job.company,
            func.count(Match.id),
            func.avg(Match.score),
        )
        .join(Match, Match.job_id == Job.id)
        .group_by(Job.id)
        .order_by(func.count(Match.id).desc())
    ).all()

    jobs = [
        {
            "id": job_id,
            "title": title,
            "company": company,
            "candidates": candidates,
            "average_score": round(float(avg or 0.0), 1),
        }
        for job_id, title, company, candidates, avg in job_rows
    ]

    def _extreme(row) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        match, resume, job = row
        return {
            "match_id": match.id,
            "resume_id": resume.id,
            "name": resume.name or f"Candidate #{resume.id}",
            "job_title": job.title,
            "score": match.score,
            "verdict": match.verdict,
        }

    recent_matches = session.execute(
        select(Match, Resume, Job)
        .join(Resume, Match.resume_id == Resume.id)
        .join(Job, Match.job_id == Job.id)
        .order_by(Match.created_at.desc())
        .limit(8)
    ).all()

    return {
        "totals": {
            "resumes": total_resumes,
            "jobs": total_jobs,
            "matches": total_matches,
            "average_score": round(average_score, 1),
            "active_sessions": session.execute(
                select(func.count(AdminSession.id)).where(
                    AdminSession.revoked.is_(False)
                )
            ).scalar()
            or 0,
        },
        "score_bands": bands,
        "pipeline": pipeline,
        "top_skills": top_skills,
        "top_gaps": top_gaps,
        "jobs": jobs,
        "highest_scoring": _extreme(highest),
        "lowest_scoring": _extreme(lowest),
        "recent_matches": [
            {
                "match_id": match.id,
                "name": resume.name or f"Candidate #{resume.id}",
                "job_title": job.title,
                "score": match.score,
                "verdict": match.verdict,
                "created_at": match.created_at.isoformat() if match.created_at else None,
            }
            for match, resume, job in recent_matches
        ],
    }


# --------------------------------------------------------------------------
# JSON helpers
# --------------------------------------------------------------------------


def _loads(value: Any, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def loads_json(value: Any, default: Any = None) -> Any:
    """
    Public JSON decoder for the TEXT columns.

    The API layer uses this to read stored JSON without depending on private
    helpers. ``default`` is returned for empty or malformed input.
    """
    return _loads(value, default if default is not None else [])


def dumps_json(value: Any) -> str:
    """Public JSON encoder for the TEXT columns."""
    return _dumps(value)


def _dumps(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return json.dumps([] if isinstance(value, (list, dict)) else str(value))


# --------------------------------------------------------------------------
# Persistence helpers
# --------------------------------------------------------------------------


def save_resume(session: Session, parsed) -> Resume:
    """Persist a :class:`~backend.resume_parser.ParsedResume`."""
    resume = Resume(
        filename=parsed.filename,
        name=parsed.name,
        email=parsed.email,
        phone=parsed.phone,
        location=parsed.location,
        raw_text=parsed.raw_text,
        word_count=parsed.word_count,
        skills=_dumps(parsed.skills),
        skill_display=_dumps(parsed.skill_display),
        skills_by_category=_dumps(parsed.skills_by_category),
        certifications=_dumps(parsed.certifications),
        links=_dumps(parsed.links),
        summary=parsed.summary,
        experience_years=parsed.total_experience_years,
        education_level=parsed.highest_education_level,
        education_label=parsed.education_label,
        sections_found=_dumps(parsed.sections_found),
        parser_backend=parsed.parser_backend,
        parsed_json=_dumps(parsed.to_dict()),
    )
    session.add(resume)
    session.flush()
    return resume


def save_job(session: Session, parsed) -> Job:
    """Persist a :class:`~backend.job_parser.ParsedJob`."""
    job = Job(
        title=parsed.title,
        company=parsed.company,
        description=parsed.description,
        required_skills=_dumps(parsed.required_skills),
        preferred_skills=_dumps(parsed.preferred_skills),
        detected_skills=_dumps(parsed.detected_skills),
        skills_by_category=_dumps(parsed.skills_by_category),
        certifications=_dumps(parsed.certifications),
        responsibilities=_dumps(parsed.responsibilities),
        min_experience_years=parsed.min_experience_years,
        max_experience_years=parsed.max_experience_years,
        education_level=parsed.required_education_level,
        education_label=parsed.education_label,
        seniority=parsed.seniority,
        is_remote=parsed.is_remote,
        parsed_json=_dumps(parsed.to_dict()),
    )
    session.add(job)
    session.flush()
    return job


def save_match(session: Session, result, resume_id: int, job_id: int, rank: int = 0) -> Match:
    """Persist a :class:`~backend.matching_engine.MatchResult`."""
    match = Match(
        resume_id=resume_id,
        job_id=job_id,
        score=result.score,
        verdict=result.verdict,
        rank=rank,
        matched_skills=_dumps(result.matched_skills),
        missing_skills=_dumps(result.missing_skills),
        components=_dumps([component.to_dict() for component in result.components]),
        result_json=_dumps(result.to_dict()),
    )
    session.add(match)
    session.flush()
    return match


def list_resumes(
    session: Session,
    search: Optional[str] = None,
    skill: Optional[str] = None,
    min_experience: Optional[float] = None,
    max_experience: Optional[float] = None,
    min_education_level: Optional[int] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[Resume]:
    """
    Query resumes with the dashboard filters applied.

    Skill filtering reads the JSON column with a LIKE because SQLite has no
    JSON functions enabled by default; the canonical key is quoted in the
    stored JSON so this stays unambiguous.
    """
    query = select(Resume)

    if search:
        pattern = f"%{search.lower()}%"
        query = query.where(
            (func.lower(Resume.name).like(pattern))
            | (func.lower(Resume.email).like(pattern))
            | (func.lower(Resume.filename).like(pattern))
        )

    if skill:
        query = query.where(Resume.skills.like(f'%"{skill.lower()}"%'))

    if min_experience is not None:
        query = query.where(Resume.experience_years >= min_experience)
    if max_experience is not None:
        query = query.where(Resume.experience_years <= max_experience)
    if min_education_level is not None:
        query = query.where(Resume.education_level >= min_education_level)

    query = query.order_by(Resume.created_at.desc()).limit(limit).offset(offset)
    return list(session.execute(query).scalars().all())


def list_jobs(session: Session, limit: int = 100, offset: int = 0) -> List[Job]:
    query = select(Job).order_by(Job.created_at.desc()).limit(limit).offset(offset)
    return list(session.execute(query).scalars().all())


def matches_for_job(session: Session, job_id: int) -> List[Match]:
    """All stored matches for a job, best score first."""
    query = (
        select(Match)
        .options(joinedload(Match.resume))
        .where(Match.job_id == job_id)
        .order_by(Match.score.desc(), Match.created_at.desc())
    )
    return list(session.execute(query).scalars().all())


def find_identical_job(session: Session, title: str, description: str) -> Optional[Job]:
    """
    Find an existing job with the same title and description.

    Analysing the same posting twice should attach to the same job rather than
    creating a duplicate row, otherwise the Jobs list fills with copies.
    """
    if not title and not description:
        return None

    query = select(Job).where(
        Job.title == (title or "Untitled role"),
        Job.description == (description or ""),
    )
    return session.execute(query.limit(1)).scalars().first()


def get_resume(session: Session, resume_id: int) -> Optional[Resume]:
    return session.get(Resume, resume_id)


def get_job(session: Session, job_id: int) -> Optional[Job]:
    return session.get(Job, job_id)


def delete_resume(session: Session, resume_id: int) -> bool:
    resume = session.get(Resume, resume_id)
    if resume is None:
        return False
    session.delete(resume)
    return True


def delete_job(session: Session, job_id: int) -> bool:
    job = session.get(Job, job_id)
    if job is None:
        return False
    session.delete(job)
    return True


def update_stage(session: Session, match_id: int, stage: str, notes: Optional[str] = None) -> Optional[Match]:
    """Move a candidate through the pipeline."""
    match = session.get(Match, match_id)
    if match is None:
        return None
    if stage not in PIPELINE_STAGES:
        raise ValueError(f"Unknown stage '{stage}'. Allowed: {PIPELINE_STAGES}")
    match.stage = stage
    if notes is not None:
        match.notes = notes
    return match


def analytics(session: Session) -> Dict[str, Any]:
    """Lightweight recruitment analytics for the dashboard."""
    total_resumes = session.execute(select(func.count(Resume.id))).scalar() or 0
    total_jobs = session.execute(select(func.count(Job.id))).scalar() or 0
    total_matches = session.execute(select(func.count(Match.id))).scalar() or 0

    average_score = session.execute(select(func.avg(Match.score))).scalar() or 0.0

    rows = session.execute(
        select(Resume.skills).where(Resume.skills != "[]")
    ).scalars().all()

    skill_counts: Dict[str, int] = {}
    for raw in rows:
        for skill in _loads(raw, []):
            skill_counts[skill] = skill_counts.get(skill, 0) + 1

    top_skills = sorted(skill_counts.items(), key=lambda item: item[1], reverse=True)[:15]

    stage_rows = session.execute(
        select(Match.stage, func.count(Match.id)).group_by(Match.stage)
    ).all()
    stages = {stage: count for stage, count in stage_rows}

    return {
        "total_resumes": total_resumes,
        "total_jobs": total_jobs,
        "total_matches": total_matches,
        "average_score": round(float(average_score), 2),
        "top_skills": [
            {"skill": skill, "count": count} for skill, count in top_skills
        ],
        "pipeline": {stage: stages.get(stage, 0) for stage in PIPELINE_STAGES},
    }


def iter_all_resumes(session: Session) -> Iterable[Resume]:
    """Stream every resume (used by batch ranking)."""
    return session.execute(select(Resume).order_by(Resume.id)).scalars().all()