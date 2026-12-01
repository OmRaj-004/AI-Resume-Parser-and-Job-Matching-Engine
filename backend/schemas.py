"""
Pydantic request/response schemas.

These define the public HTTP contract. The frontend talks only to these
shapes, so the internals of the engine can change without breaking the UI.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


# --------------------------------------------------------------------------
# Resumes
# --------------------------------------------------------------------------


class ResumeSummary(BaseModel):
    id: int
    filename: str
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    skills: List[str] = []
    skill_display: List[str] = []
    skills_by_category: Dict[str, List[str]] = {}
    certifications: List[str] = []
    experience_years: float = 0.0
    education_label: str = ""
    education_level: int = 0
    word_count: int = 0
    created_at: Optional[str] = None


class ResumeDetail(ResumeSummary):
    summary: str = ""
    links: List[str] = []
    sections_found: List[str] = []
    parser_backend: str = ""
    raw_text: str = ""
    parsed: Dict[str, Any] = {}


# --------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------


class JobSummary(BaseModel):
    id: int
    title: str
    company: str = ""
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    min_experience_years: float = 0.0
    education_label: str = ""
    seniority: str = ""
    is_remote: bool = False
    created_at: Optional[str] = None


class JobCreate(BaseModel):
    title: str = Field(default="", max_length=255)
    company: str = Field(default="", max_length=160)
    description: str = ""
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    min_experience_years: Optional[float] = Field(default=None, ge=0, le=60)
    required_education: str = ""


class JobDetail(JobSummary):
    description: str = ""
    detected_skills: List[str] = []
    skills_by_category: Dict[str, List[str]] = {}
    certifications: List[str] = []
    responsibilities: List[str] = []
    parsed: Dict[str, Any] = {}


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------


class ScoreComponentModel(BaseModel):
    name: str
    label: str
    weight: float
    score: float
    contribution: float
    percentage: float
    explanation: str
    details: Dict[str, Any] = {}


class RequirementModel(BaseModel):
    skill: str
    display: str
    category: str
    requirement_type: str
    weight: float
    matched: bool
    matched_via: str
    related_skill: str = ""
    evidence: str = ""


class MatchResponse(BaseModel):
    """Explainable single-candidate match result."""

    score: float
    verdict: str
    candidate: Dict[str, Any] = {}
    job: Dict[str, Any] = {}
    matched_skills: List[str] = []
    related_skills: List[str] = []
    missing_skills: List[str] = []
    preferred_matched: List[str] = []
    preferred_missing: List[str] = []
    components: List[ScoreComponentModel] = []
    requirements: List[RequirementModel] = []
    strengths: List[str] = []
    gaps: List[str] = []
    recommendations: List[str] = []
    semantic_matches: List[Dict[str, Any]] = []
    summary: str = ""
    engine_version: str = ""
    resume_id: Optional[int] = None
    job_id: Optional[int] = None
    saved: bool = False


class RankedCandidate(BaseModel):
    rank: int
    score: float
    verdict: str
    skills_score: float = 0.0
    candidate: Dict[str, Any] = {}
    matched_skills: List[str] = []
    missing_skills: List[str] = []
    components: List[ScoreComponentModel] = []
    resume_id: Optional[int] = None
    match_id: Optional[int] = None
    stage: str = "applied"
    notes: str = ""
    created_at: Optional[str] = None


class BatchMatchResponse(BaseModel):
    job: Dict[str, Any] = {}
    total_candidates: int
    ranked: List[RankedCandidate] = []
    score_distribution: Dict[str, int] = {}


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------


class StageUpdate(BaseModel):
    stage: str
    notes: Optional[str] = None

    @field_validator("stage")
    @classmethod
    def _check_stage(cls, value: str) -> str:
        allowed = {"applied", "under_review", "interview", "offer", "rejected"}
        if value not in allowed:
            raise ValueError(f"stage must be one of {sorted(allowed)}")
        return value


# --------------------------------------------------------------------------
# Utility responses
# --------------------------------------------------------------------------


class SkillTaxonomyResponse(BaseModel):
    total_skills: int
    by_category: Dict[str, List[str]]


class HealthResponse(BaseModel):
    status: str
    version: str
    database: Dict[str, Any] = {}
    models: Dict[str, Any] = {}
    weights: Dict[str, float] = {}
    auth: Dict[str, Any] = {}


class AnalyticsResponse(BaseModel):
    total_resumes: int
    total_jobs: int
    total_matches: int
    average_score: float
    top_skills: List[Dict[str, Any]] = []
    pipeline: Dict[str, int] = {}


class ErrorResponse(BaseModel):
    detail: str
    hint: str = ""


# --------------------------------------------------------------------------
# Admin authentication
# --------------------------------------------------------------------------


class AdminLoginRequest(BaseModel):
    admin_id: str = Field(..., min_length=1, max_length=100)
    password: str = Field(..., min_length=1, max_length=256)


class AdminIdentity(BaseModel):
    admin_id: str
    session_expires_at: Optional[str] = None
    session_ttl_minutes: int = 0
    ip: Optional[str] = None
    created_at: Optional[str] = None


class AdminLoginResponse(BaseModel):
    authenticated: bool
    admin: AdminIdentity = AdminIdentity(admin_id="")


class SessionInfo(BaseModel):
    authenticated: bool
    admin: AdminIdentity = AdminIdentity(admin_id="")


class AdminCandidate(BaseModel):
    match_id: int
    resume_id: int
    job_id: int
    score: float
    verdict: str
    stage: str = "applied"
    notes: str = ""
    created_at: Optional[str] = None
    skills_score: float = 0.0
    candidate: Dict[str, Any] = {}
    job: Dict[str, Any] = {}
    matched_skills: List[str] = []
    missing_skills: List[str] = []
    components: List[ScoreComponentModel] = []


class AdminCandidateList(BaseModel):
    total: int
    candidates: List[AdminCandidate] = []
    limit: int = 50
    offset: int = 0
    has_more: bool = False


class AdminOverview(BaseModel):
    totals: Dict[str, Any] = {}
    score_bands: Dict[str, int] = {}
    pipeline: Dict[str, int] = {}
    top_skills: List[Dict[str, Any]] = []
    top_gaps: List[Dict[str, Any]] = []
    jobs: List[Dict[str, Any]] = []
    highest_scoring: Optional[Dict[str, Any]] = None
    lowest_scoring: Optional[Dict[str, Any]] = None
    recent_matches: List[Dict[str, Any]] = []


# --------------------------------------------------------------------------
# Future enhancements: gap analysis, recommendations, improvement, interview,
# semantic search
# --------------------------------------------------------------------------


class AnalysisContext(BaseModel):
    """Identifies which resume and job an enhancement should operate on."""

    resume_id: Optional[int] = Field(
        default=None, description="Stored resume id. Omit when uploading a file."
    )
    job_id: Optional[int] = Field(
        default=None, description="Stored job id. Omit when supplying job fields."
    )
    job_description: str = ""
    job_title: str = ""
    required_skills: List[str] = []
    preferred_skills: List[str] = []
    min_experience_years: Optional[float] = None
    required_education: str = ""


class GapAnalysisResponse(BaseModel):
    summary: str
    readiness_score: float
    readiness_label: str
    readiness_note: str
    total_gaps: int
    critical_gaps: int
    important_gaps: int
    nice_to_have_gaps: int
    recoverable_score_points: float
    total_score_impact: float
    max_available_points: float
    estimated_effort_weeks: str
    gaps: List[Dict[str, Any]] = []
    gaps_by_category: Dict[str, List[Dict[str, Any]]] = {}
    strengths: List[Dict[str, Any]] = []
    weak_evidence: List[Dict[str, Any]] = []
    outside_scope_skills: List[Dict[str, Any]] = []
    learning_plan: List[Dict[str, Any]] = []
    candidate: Dict[str, Any] = {}
    job: Dict[str, Any] = {}


class JobRecommendation(BaseModel):
    rank: int
    job_id: Optional[int] = None
    title: str
    company: str = ""
    score: float
    verdict: str
    role_affinity: float = 0.0
    seniority: str = ""
    is_remote: bool = False
    min_experience_years: float = 0.0
    matched_skills: List[str] = []
    related_skills: List[str] = []
    missing_skills: List[str] = []
    reasons: List[str] = []
    blockers: List[str] = []
    is_blocked: bool = False
    stage: Optional[str] = None


class RecommendationResponse(BaseModel):
    summary: str
    candidate: Dict[str, Any] = {}
    total_jobs_considered: int = 0
    total_recommended: int = 0
    total_blocked: int = 0
    top_match: Optional[Dict[str, Any]] = None
    recommendations: List[JobRecommendation] = []
    investments: Dict[str, Any] = {}


class ImprovementResponse(BaseModel):
    summary: str
    quality_score: int
    quality_label: str
    total_suggestions: int
    high_priority: int
    medium_priority: int
    low_priority: int
    suggestions: List[Dict[str, Any]] = []
    keyword_coverage: Dict[str, Any] = {}
    quantification: Dict[str, Any] = {}
    strengths: List[str] = []
    sections_present: List[str] = []
    job_analysed: Optional[str] = None
    before_after: List[Dict[str, Any]] = []
    candidate: Dict[str, Any] = {}
    job: Dict[str, Any] = {}


class InterviewQuestion(BaseModel):
    kind: str
    question: str
    why: str
    difficulty: str = "mid"
    skill: str = ""
    follow_ups: List[str] = []
    focus: str = ""


class InterviewGroup(BaseModel):
    kind: str
    title: str
    description: str
    questions: List[InterviewQuestion] = []


class InterviewGuideResponse(BaseModel):
    summary: str
    total_questions: int
    estimated_minutes: int
    groups: List[InterviewGroup] = []
    coverage: Dict[str, Any] = {}
    focus_areas: Dict[str, List[str]] = {}
    role: Dict[str, Any] = {}
    candidate: Dict[str, Any] = {}


class CandidateSearchHit(BaseModel):
    resume_id: Optional[int] = None
    filename: str = ""
    name: str
    email: Optional[str] = None
    location: Optional[str] = None
    relevance: float
    relevance_label: str = ""
    experience_years: float = 0.0
    education: str = ""
    skills: List[str] = []
    summary: str = ""
    matched_terms: List[Dict[str, Any]] = []
    backend: str = ""


class CandidateSearchResponse(BaseModel):
    query: str
    backend: str
    total_searched: int = 0
    total_matched: int = 0
    explanation: str = ""
    filters_applied: Dict[str, Any] = {}
    results: List[CandidateSearchHit] = []
    suggested_queries: List[str] = []