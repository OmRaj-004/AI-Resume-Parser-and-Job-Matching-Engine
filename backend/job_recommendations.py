"""
Job recommendation engine.

The mirror image of the matching engine: given one candidate, score them
against *every* stored job and rank the openings by fit.

Reuses :mod:`backend.matching_engine` so the recommendation score is always the
same number the recruiter sees on a per-job analysis. The only addition is
"why" - a human-readable justification per job.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Sequence

from . import matching_engine, semantic
from . import skill_taxonomy as taxonomy
from .job_parser import ParsedJob, parse_job
from .resume_parser import ParsedResume

logger = logging.getLogger(__name__)

#: Similarity is rescaled onto this band so job ranking is not dominated by it.
ROLE_SIMILARITY_FLOOR = 0.15

#: Bumped when the scoring behaviour changes.
ENGINE_VERSION = "1.0"


def _job_from_record(record: Dict[str, Any]) -> ParsedJob:
    """Rebuild a ParsedJob from a stored job record."""
    return parse_job(
        description=record.get("description") or "",
        title=record.get("title") or "",
        company=record.get("company") or "",
        required_skills=record.get("required_skills") or [],
        preferred_skills=record.get("preferred_skills") or [],
        min_experience_years=record.get("min_experience_years") or 0,
        required_education=record.get("education_label") or "",
    )


def _role_affinity(resume: ParsedResume, job: ParsedJob) -> float:
    """
    How similar the two documents are beyond skill overlap.

    Weighted lower than the components in the compatibility score because this
    value only breaks ties between jobs that already score similarly; letting it
    dominate would rank by writing style rather than fit.
    """
    resume_text = matching_engine._resume_for_semantics(resume)
    job_text = job.description or f"{job.title} {' '.join(job.required_skills)}"
    if not resume_text or not job_text:
        return 0.0

    raw, _backend = semantic.similarity_detail(resume_text[:MAX_CHARS], job_text[:MAX_CHARS])
    return max(0.0, min(1.0, (raw - ROLE_SIMILARITY_FLOOR) / (1 - ROLE_SIMILARITY_FLOOR)))


MAX_CHARS = 4000


def _reasons(resume: ParsedResume, job: ParsedJob, result) -> List[str]:
    """Plain-English justification for a recommended job."""
    reasons: List[str] = []

    exact = result.matched_skills
    if exact:
        reasons.append(
            f"Matches {len(exact)} required skill(s) you already have: "
            f"{', '.join(exact[:4])}"
            + ("." if len(exact) <= 4 else ".")
        )

    if result.related_skills:
        reasons.append(
            f"Transferable experience: {'; '.join(result.related_skills[:2])}."
        )

    experience = next((c for c in result.components if c.name == "experience"), None)
    if experience:
        required = job.min_experience_years
        if required and experience.details.get("status") == "met":
            reasons.append(
                f"Meets the experience bar ({resume.total_experience_years:g} years "
                f"against {required:g} required)."
            )
        elif not required:
            reasons.append("No minimum experience requirement stated.")
        else:
            reasons.append(experience.explanation)

    education = next((c for c in result.components if c.name == "education"), None)
    if education and education.details.get("status") == "met":
        reasons.append("Education requirement satisfied.")

    if result.missing_skills:
        reasons.append(
            f"Missing {len(result.missing_skills)} required skill(s): "
            f"{', '.join(result.missing_skills[:3])}."
        )
    elif not result.missing_skills:
        reasons.append("Every required skill is already evidenced.")

    if job.is_remote:
        reasons.append("Remote-friendly role.")

    return reasons


def _blockers(result) -> List[str]:
    """Reasons this job is a poor fit, stated plainly."""
    blockers: List[str] = []
    skills = next((c for c in result.components if c.name == "skills"), None)

    if skills and skills.details.get("missing", 0) >= 4:
        blockers.append(f"{skills.details['missing']} required skills not evidenced.")
    if skills and skills.score < 0.4:
        blockers.append("Fewer than 40% of the required skills are evidenced.")

    experience = next((c for c in result.components if c.name == "experience"), None)
    if experience and experience.details.get("status") == "below requirement":
        blockers.append(experience.explanation)

    return blockers


def recommend_jobs(
    resume: ParsedResume,
    job_records: Sequence[Dict[str, Any]],
    limit: int = 10,
    include_blocked: bool = True,
    use_semantic_tiebreak: bool = True,
) -> Dict[str, Any]:
    """
    Rank stored jobs for one candidate.

    ``job_records`` are the serialised job rows (as returned by
    :func:`backend.database.list_jobs`). Jobs that already have a stored match
    for this resume are annotated with their stage.
    """
    scored: List[Dict[str, Any]] = []

    for record in job_records:
        job_id = record.get("id")
        job = _job_from_record(record)

        result = matching_engine.match(
            resume, job, include_sentence_evidence=False
        )

        affinity = _role_affinity(resume, job) if use_semantic_tiebreak else 0.0
        # Compatibility dominates; affinity only nudges the ordering.
        combined = result.score + affinity * 3.0

        blockers = _blockers(result)

        scored.append(
            {
                "job_id": job_id,
                "title": job.title,
                "company": job.company,
                "score": result.score,
                "verdict": result.verdict,
                "role_affinity": round(affinity * 100, 1),
                "combined_rank_score": round(combined, 2),
                "seniority": job.seniority,
                "is_remote": job.is_remote,
                "min_experience_years": job.min_experience_years,
                "matched_skills": result.matched_skills,
                "related_skills": result.related_skills,
                "missing_skills": result.missing_skills,
                "preferred_matched": result.preferred_matched,
                "preferred_missing": result.preferred_missing,
                "reasons": _reasons(resume, job, result),
                "blockers": blockers,
                "is_blocked": bool(blockers),
                "components": [component.to_dict() for component in result.components],
                "stage": record.get("stage"),
                "created_at": record.get("created_at"),
            }
        )

    scored.sort(
        key=lambda item: (item["is_blocked"], item["combined_rank_score"]),
        reverse=False,
    )
    # Best first, blocked last.
    scored.sort(key=lambda item: item["combined_rank_score"], reverse=True)
    blocked = [item for item in scored if item["is_blocked"]]
    viable = [item for item in scored if not item["is_blocked"]]

    # Blocked jobs are surfaced last, and omitted entirely on request. They are
    # still counted in ``total_blocked`` so the numbers reconcile.
    ordered = viable + blocked if include_blocked else viable
    shown = ordered[:limit]

    for position, item in enumerate(shown, start=1):
        item["rank"] = position

    best = viable[0] if viable else None

    return {
        "candidate": {
            "name": resume.name,
            "experience_years": resume.total_experience_years,
            "education": resume.education_label,
            "skill_count": len(resume.skills),
        },
        "total_jobs_considered": len(job_records),
        "total_recommended": len(shown),
        "total_blocked": len(blocked),
        "top_match": _top_match_summary(best) if best else None,
        "recommendations": shown,
        "summary": _summary(resume, shown, blocked, len(job_records)),
        "engine_version": ENGINE_VERSION,
    }


def _top_match_summary(best: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "job_id": best["job_id"],
        "title": best["title"],
        "company": best["company"],
        "score": best["score"],
        "verdict": best["verdict"],
        "why": best["reasons"][:3],
    }


def _summary(
    resume: ParsedResume, shown: List[Dict[str, Any]], blocked: List[Dict[str, Any]], total: int
) -> str:
    candidate = resume.name or "This candidate"
    if not total:
        return f"No jobs are stored yet, so there is nothing to recommend for {candidate}."

    if not shown:
        return (
            f"{candidate} does not currently fit any of the {total} stored job(s) "
            f"well enough to recommend."
        )

    best = shown[0]
    parts = [
        f"{candidate} best matches {len(shown)} of {total} stored job(s).",
        f"Top recommendation: '{best['title']}' at {best['score']}/100 "
        f"({best['verdict']}).",
    ]
    if blocked:
        parts.append(f"{len(blocked)} job(s) were flagged as blocked by skill gaps.")
    return " ".join(parts)


def recommended_skill_investments(
    resume: ParsedResume,
    job_records: Sequence[Dict[str, Any]],
    top_n: int = 8,
) -> Dict[str, Any]:
    """
    Which missing skills would unlock the most jobs.

    Counter-intuitive but useful: a skill may be required by many roles, so
    learning it opens several doors at once. Ranked by opportunity value, not
    by how often it appears.
    """
    opportunity: Dict[str, Dict[str, Any]] = {}

    for record in job_records:
        job = _job_from_record(record)
        result = matching_engine.match(resume, job, include_sentence_evidence=False)

        for missing in result.missing_skills:
            canonical = taxonomy.canonicalize(missing) or missing.lower()
            entry = opportunity.setdefault(
                canonical,
                {
                    "skill": canonical,
                    "display": taxonomy.display_name(canonical),
                    "category": taxonomy.category_of(canonical),
                    "jobs_blocked": 0,
                    "jobs": [],
                    "best_case_score": 0.0,
                },
            )
            entry["jobs_blocked"] += 1
            entry["jobs"].append({"job_id": record.get("id"), "title": job.title})
            entry["best_case_score"] = max(entry["best_case_score"], result.score)

    ranked = sorted(
        opportunity.values(),
        key=lambda item: (item["jobs_blocked"], item["best_case_score"]),
        reverse=True,
    )[:top_n]

    for entry in ranked:
        entry["why"] = (
            f"Closes a gap in {entry['jobs_blocked']} stored role(s) "
            f"({', '.join(j['title'] for j in entry['jobs'][:2])}"
            + (", ..." if entry["jobs_blocked"] > 2 else "")
            + ")."
        )

    return {
        "total_distinct_gaps": len(opportunity),
        "investments": ranked,
        "note": (
            "Ranked by how many stored roles each skill would unlock, not by how "
            "often it is requested."
        ),
    }