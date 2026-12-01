"""
The compatibility scoring engine.

This module is deliberately independent of the web interface and the database:
it takes two in-memory objects and returns a plain result dictionary. That
keeps new AI models and scoring strategies pluggable without touching the
frontend or the API layer.

Scoring is a weighted sum of five independent components:

    skills          40%   requirement coverage, incl. related-skill credit
    experience      20%   years vs. requirement (capped, no cliff at the top)
    semantic        20%   embedding / TF-IDF similarity of the two documents
    education       10%   degree level vs. requirement
    certifications  10%   certification overlap

Every component returns both a number and the evidence behind it, so the final
score is always explainable.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from . import config, semantic
from . import skill_taxonomy as taxonomy
from .job_parser import ParsedJob, Requirement, build_requirements
from .resume_parser import ParsedResume

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------
# Configuration validation
# --------------------------------------------------------------------------


def validate_weights(weights: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """Validate and normalise score weights (they must sum to 1.0)."""
    weights = dict(weights or config.SCORE_WEIGHTS)
    total = sum(weights.values())
    if abs(total - 1.0) > 1e-6:
        raise ValueError(f"Score weights must sum to 1.0, got {total:.4f}")
    for key in weights:
        if weights[key] < 0:
            raise ValueError(f"Weight for '{key}' cannot be negative")
    return weights


# --------------------------------------------------------------------------
# Result containers
# --------------------------------------------------------------------------


@dataclass
class ScoreComponent:
    """One weighted contribution to the final score, with its rationale."""

    name: str
    label: str
    weight: float
    score: float                 # 0.0 - 1.0 raw component score
    contribution: float          # weight * score, as a share of the total
    percentage: float            # contribution expressed 0-100
    explanation: str
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "weight": round(self.weight, 4),
            "score": round(self.score, 4),
            "contribution": round(self.contribution, 4),
            "percentage": round(self.percentage, 2),
            "explanation": self.explanation,
            "details": self.details,
        }


@dataclass
class MatchResult:
    """Full, explainable output of one resume/job comparison."""

    score: float
    verdict: str
    matched_skills: List[str] = field(default_factory=list)
    related_skills: List[str] = field(default_factory=list)
    missing_skills: List[str] = field(default_factory=list)
    preferred_matched: List[str] = field(default_factory=list)
    preferred_missing: List[str] = field(default_factory=list)
    components: List[ScoreComponent] = field(default_factory=list)
    requirements: List[Requirement] = field(default_factory=list)
    strengths: List[str] = field(default_factory=list)
    gaps: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    semantic_matches: List[dict] = field(default_factory=list)
    summary: str = ""
    engine_version: str = "1.0"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score,
            "verdict": self.verdict,
            "matched_skills": self.matched_skills,
            "related_skills": self.related_skills,
            "missing_skills": self.missing_skills,
            "preferred_matched": self.preferred_matched,
            "preferred_missing": self.preferred_missing,
            "components": [component.to_dict() for component in self.components],
            "requirements": [
                {
                    "skill": requirement.skill,
                    "display": requirement.display,
                    "category": requirement.category,
                    "requirement_type": requirement.requirement_type,
                    "weight": round(requirement.weight, 4),
                    "matched": requirement.matched,
                    "matched_via": requirement.matched_via,
                    "related_skill": requirement.related_skill,
                    "evidence": requirement.evidence,
                }
                for requirement in self.requirements
            ],
            "strengths": self.strengths,
            "gaps": self.gaps,
            "recommendations": self.recommendations,
            "semantic_matches": self.semantic_matches,
            "summary": self.summary,
            "engine_version": self.engine_version,
        }


# --------------------------------------------------------------------------
# Evidence extraction
# --------------------------------------------------------------------------

_MAX_EVIDENCE_CHARS = 220


def find_evidence(resume_text: str, needles: List[str]) -> str:
    """
    Return the first resume line mentioning any of ``needles``.

    This is what makes a match explainable: the UI can quote the exact line
    that proves the candidate has the skill.
    """
    if not resume_text or not needles:
        return ""

    lowered_needles = [needle.lower() for needle in needles if needle]
    for line in resume_text.split("\n"):
        cleaned = line.strip(" -•\t")
        if not cleaned:
            continue
        lowered = cleaned.lower()
        if any(needle in lowered for needle in lowered_needles):
            if len(cleaned) > _MAX_EVIDENCE_CHARS:
                cleaned = cleaned[:_MAX_EVIDENCE_CHARS].rsplit(" ", 1)[0] + "..."
            return cleaned
    return ""


# --------------------------------------------------------------------------
# Component 1: Skills
# --------------------------------------------------------------------------


def score_skills(
    resume: ParsedResume,
    requirements: List[Requirement],
) -> ScoreComponent:
    """
    Weighted coverage of the job's requirements.

    A skill may be satisfied exactly, or partially through a related skill
    (partial credit), which captures genuinely transferable experience.
    """
    resume_skills: Set[str] = set(resume.skills)
    matched: List[str] = []
    related: List[str] = []
    missing: List[str] = []

    total_weight = 0.0
    earned_weight = 0.0

    for requirement in requirements:
        total_weight += requirement.weight

        if requirement.skill in resume_skills:
            requirement.matched = True
            requirement.matched_via = "exact"
            requirement.evidence = find_evidence(
                resume.raw_text, [requirement.skill, requirement.display]
            )
            earned_weight += requirement.weight
            matched.append(requirement.display)
            continue

        substitutes = taxonomy.related_skills(requirement.skill) & resume_skills
        if substitutes:
            # sorted() for determinism: sets have no intrinsic order, so the
            # reported substitute and its evidence must not vary between runs.
            best = sorted(substitutes)[0]
            requirement.matched = True
            requirement.matched_via = "related"
            requirement.related_skill = taxonomy.display_name(best)
            requirement.evidence = find_evidence(
                resume.raw_text,
                [taxonomy.display_name(best), best],
            )
            earned_weight += requirement.weight * config.RELATED_SKILL_CREDIT
            related.append(f"{requirement.display} (via {requirement.related_skill})")
            continue

        requirement.matched = False
        requirement.matched_via = "missing"
        missing.append(requirement.display)

    score = (earned_weight / total_weight) if total_weight else 1.0

    if total_weight == 0:
        explanation = "No skill requirements were specified for this role."
    else:
        explanation = (
            f"{len(matched)} of {len(requirements)} requirements matched exactly, "
            f"{len(related)} matched through related skills "
            f"({score * 100:.0f}% of required weight)."
        )

    return ScoreComponent(
        name="skills",
        label="Skill match",
        weight=config.WEIGHT_SKILLS,
        score=score,
        contribution=config.WEIGHT_SKILLS * score,
        percentage=config.WEIGHT_SKILLS * score * 100,
        explanation=explanation,
        details={
            "total_requirements": len(requirements),
            "matched": len(matched),
            "related": len(related),
            "missing": len(missing),
            "total_weight": round(total_weight, 4),
            "earned_weight": round(earned_weight, 4),
            "resume_skill_count": len(resume_skills),
        },
    )


# --------------------------------------------------------------------------
# Component 2: Experience
# --------------------------------------------------------------------------


def score_experience(resume: ParsedResume, job: ParsedJob) -> ScoreComponent:
    """
    Compare years of experience against the job's requirement.

    Uses a saturating curve rather than a step function so being slightly under
    the bar is not punished as harshly as being far under it.
    """
    candidate_years = resume.total_experience_years
    required_years = job.min_experience_years

    if required_years <= 0:
        # No requirement: only reward if the candidate has some experience.
        score = min(candidate_years / 4.0, 1.0) if candidate_years > 0 else 0.5
        explanation = (
            "This role does not state a minimum experience level; a neutral score "
            "was applied."
        )
        status = "not specified"
    elif candidate_years >= required_years:
        # Fully met. Extra experience gives diminishing extra credit.
        ratio = candidate_years / required_years
        score = min(1.0, 0.85 + 0.15 * min(1.0, (ratio - 1) / 2))
        explanation = (
            f"{candidate_years:g} years of experience detected against a "
            f"{required_years:g}-year requirement."
        )
        status = "met"
    else:
        ratio = candidate_years / required_years
        score = ratio ** 1.5
        shortfall = required_years - candidate_years
        explanation = (
            f"{candidate_years:g} years detected, {shortfall:g} year"
            f"{'s' if shortfall != 1 else ''} short of the "
            f"{required_years:g}-year requirement."
        )
        status = "below requirement"

    return ScoreComponent(
        name="experience",
        label="Experience",
        weight=config.WEIGHT_EXPERIENCE,
        score=score,
        contribution=config.WEIGHT_EXPERIENCE * score,
        percentage=config.WEIGHT_EXPERIENCE * score * 100,
        explanation=explanation,
        details={
            "candidate_years": candidate_years,
            "required_years": required_years,
            "max_years": job.max_experience_years,
            "status": status,
            "positions_found": len(resume.experience),
        },
    )


# --------------------------------------------------------------------------
# Component 3: Semantic similarity
# --------------------------------------------------------------------------


def score_semantic(resume: ParsedResume, job: ParsedJob, top_k: int = 4) -> ScoreComponent:
    """
    Compare the full documents, not just keyword overlap.

    Rescale the raw cosine so the score spreads across the usable range:
    embedding cosines for related professional text typically sit around
    0.3-0.7, so a linear mapping would bunch everyone into the middle.
    """
    resume_text = _resume_for_semantics(resume)
    job_text = job.description or " ".join(
        [job.title, *job.required_skills, *job.detected_skills]
    )

    if not resume_text or not job_text:
        return ScoreComponent(
            name="semantic",
            label="Semantic similarity",
            weight=config.WEIGHT_SEMANTIC,
            score=0.0,
            contribution=0.0,
            percentage=0.0,
            explanation="Not enough text on one side to compare semantically.",
            details={"raw_similarity": 0.0, "backend": "unavailable"},
        )

    raw, backend = semantic.similarity_detail(resume_text, job_text)

    # Rescale using the band calibrated for whichever backend produced the raw
    # cosine, otherwise the TF-IDF fallback would score ~0 against everything.
    low, high = semantic.thresholds_for(backend)
    score = (raw - low) / (high - low) if high > low else raw
    score = max(0.0, min(1.0, score))

    evidence = semantic.sentence_overlap(resume.raw_text, job_text, top_k=top_k)

    if raw >= high:
        strength = "strong"
    elif raw >= low:
        strength = "partial"
    else:
        strength = "weak"

    return ScoreComponent(
        name="semantic",
        label="Semantic similarity",
        weight=config.WEIGHT_SEMANTIC,
        score=score,
        contribution=config.WEIGHT_SEMANTIC * score,
        percentage=config.WEIGHT_SEMANTIC * score * 100,
        explanation=(
            f"Documents show {strength} semantic alignment "
            f"(raw similarity {raw:.2f}, {backend}). This captures transferable "
            f"experience that keyword matching misses."
        ),
        details={
            "raw_similarity": round(raw, 4),
            "strength": strength,
            "backend": backend,
            "threshold_band": [round(low, 3), round(high, 3)],
            "top_sentence_pairs": len(evidence),
        },
    )


def _resume_for_semantics(resume: ParsedResume) -> str:
    """Prefer the summary and experience descriptions over the whole document."""
    parts: List[str] = []
    if resume.summary:
        parts.append(resume.summary)
    for entry in resume.experience[:6]:
        if entry.title:
            parts.append(f"{entry.title} at {entry.company}".strip(" at"))
        if entry.description:
            parts.append(entry.description[:400])
    parts.append(" ".join(resume.skill_display))
    return "\n".join(part for part in parts if part)[:6000]


# --------------------------------------------------------------------------
# Component 4: Education
# --------------------------------------------------------------------------


def score_education(resume: ParsedResume, job: ParsedJob) -> ScoreComponent:
    """Compare highest degree level against the role's requirement."""
    candidate_level = resume.highest_education_level
    required_level = job.required_education_level

    if required_level == 0:
        score = 0.6 if candidate_level >= 3 else 0.5
        explanation = "No education requirement was specified for this role."
        status = "not specified"
    elif candidate_level >= required_level:
        score = 1.0 if candidate_level == required_level else 0.9
        explanation = (
            f"Held level meets the requirement "
            f"({resume.education_label} vs {job.education_label})."
        )
        status = "met"
    elif candidate_level == 0:
        score = 0.3
        explanation = (
            f"{job.education_label} required, but no degree was detected in the resume."
        )
        status = "not detected"
    else:
        # One level below still scores partially (experience can compensate).
        score = 0.45
        explanation = (
            f"{resume.education_label} detected against a {job.education_label} requirement."
        )
        status = "below requirement"

    return ScoreComponent(
        name="education",
        label="Education",
        weight=config.WEIGHT_EDUCATION,
        score=score,
        contribution=config.WEIGHT_EDUCATION * score,
        percentage=config.WEIGHT_EDUCATION * score * 100,
        explanation=explanation,
        details={
            "candidate_level": candidate_level,
            "candidate_label": resume.education_label,
            "required_level": required_level,
            "required_label": job.education_label,
            "status": status,
        },
    )


# --------------------------------------------------------------------------
# Component 5: Certifications
# --------------------------------------------------------------------------


def score_certifications(resume: ParsedResume, job: ParsedJob) -> ScoreComponent:
    """Overlap between required certifications and those found in the resume."""
    required_text = " ".join(job.certifications).lower()
    if not required_text:
        score = 0.7 if resume.certifications else 0.5
        explanation = "No specific certifications were requested for this role."
        return ScoreComponent(
            name="certifications",
            label="Certifications",
            weight=config.WEIGHT_CERTIFICATIONS,
            score=score,
            contribution=config.WEIGHT_CERTIFICATIONS * score,
            percentage=config.WEIGHT_CERTIFICATIONS * score * 100,
            explanation=explanation,
            details={"required": [], "matched": [], "status": "not specified"},
        )

    resume_blob = f"{' '.join(resume.certifications)}\n{resume.raw_text}".lower()
    matched: List[str] = []
    for certification in job.certifications:
        tokens = [token for token in re.findall(r"[A-Za-z0-9]{3,}", certification) if token.lower() not in {"and", "the", "for"}]
        if not tokens:
            continue
        hits = sum(1 for token in tokens if token.lower() in resume_blob)
        if hits / len(tokens) >= 0.5:
            matched.append(certification)

    score = len(matched) / len(job.certifications) if job.certifications else 0.0
    explanation = (
        f"{len(matched)} of {len(job.certifications)} requested certifications "
        f"were found in the resume."
    )

    return ScoreComponent(
        name="certifications",
        label="Certifications",
        weight=config.WEIGHT_CERTIFICATIONS,
        score=score,
        contribution=config.WEIGHT_CERTIFICATIONS * score,
        percentage=config.WEIGHT_CERTIFICATIONS * score * 100,
        explanation=explanation,
        details={
            "required": job.certifications,
            "matched": matched,
            "found_in_resume": resume.certifications,
            "status": "met" if matched else "not found",
        },
    )


# --------------------------------------------------------------------------
# Verdict + narrative
# --------------------------------------------------------------------------


def classify(score: float) -> str:
    """Map a 0-100 score to a human verdict."""
    if score >= 85:
        return "Excellent match"
    if score >= 70:
        return "Strong match"
    if score >= 55:
        return "Good match"
    if score >= 40:
        return "Partial match"
    return "Weak match"


def build_strengths(result_components: List[ScoreComponent], skills_component: ScoreComponent) -> List[str]:
    strengths: List[str] = []
    for component in result_components:
        if component.score >= 0.75 and component.name != "skills":
            strengths.append(f"{component.label}: {component.explanation}")
    if skills_component.score >= 0.75:
        strengths.append(f"Skill match: {skills_component.explanation}")
    return strengths[:6]


def build_gaps(result_components: List[ScoreComponent], missing_skills: List[str]) -> List[str]:
    gaps: List[str] = []
    if missing_skills:
        shown = ", ".join(missing_skills[:8])
        suffix = f" (+{len(missing_skills) - 8} more)" if len(missing_skills) > 8 else ""
        gaps.append(f"Missing required skills: {shown}{suffix}")
    for component in result_components:
        if component.score < 0.5:
            gaps.append(f"{component.label}: {component.explanation}")
    return gaps[:6]


def build_recommendations(
    result_components: List[ScoreComponent],
    missing_skills: List[str],
    preferred_missing: List[str],
) -> List[str]:
    """Actionable next steps for a recruiter reviewing this candidate."""
    recommendations: List[str] = []
    by_name = {component.name: component for component in result_components}

    if missing_skills:
        shown = ", ".join(missing_skills[:5])
        recommendations.append(
            f"Verify the candidate's hands-on depth in: {shown} - these are required "
            f"but not evidenced in the resume."
        )
    if preferred_missing:
        shown = ", ".join(preferred_missing[:4])
        recommendations.append(
            f"Treat these as differentiators rather than filters: {shown}."
        )

    experience = by_name.get("experience")
    if experience and experience.details.get("status") == "below requirement":
        recommendations.append(
            "Confirm whether adjacent experience or equivalent projects compensate "
            "for the experience shortfall."
        )

    semantic_component = by_name.get("semantic")
    if semantic_component and semantic_component.details.get("strength") == "weak":
        recommendations.append(
            "Overall document alignment is low; review the resume's focus and "
            "keyword positioning for this role."
        )

    certifications = by_name.get("certifications")
    if certifications and certifications.details.get("status") == "not found":
        recommendations.append(
            "Requested certifications were not detected; confirm whether they are mandatory."
        )

    if not recommendations:
        recommendations.append(
            "Strong alignment across all components. Consider moving this candidate "
            "to interview."
        )
    return recommendations[:6]


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------


def match(
    resume: ParsedResume,
    job: ParsedJob,
    weights: Optional[Dict[str, float]] = None,
    include_sentence_evidence: bool = True,
) -> MatchResult:
    """
    Score a resume against a job and explain the result.

    This is the single public API of the engine. It performs no I/O, so it can
    be unit-tested in isolation or reused from a CLI, worker or notebook.
    """
    weights = validate_weights(weights)

    requirements = build_requirements(job)

    components: List[ScoreComponent] = [
        score_skills(resume, requirements),
        score_experience(resume, job),
        score_semantic(resume, job),
        score_education(resume, job),
        score_certifications(resume, job),
    ]

    total = sum(component.contribution for component in components)
    final_score = round(total * 100, 1)

    skills_component = components[0]
    required_matched = [
        requirement.display
        for requirement in requirements
        if requirement.matched and requirement.requirement_type == "required"
    ]
    required_missing = [
        requirement.display
        for requirement in requirements
        if not requirement.matched and requirement.requirement_type == "required"
    ]
    preferred_matched = [
        requirement.display
        for requirement in requirements
        if requirement.matched and requirement.requirement_type == "preferred"
    ]
    preferred_missing = [
        requirement.display
        for requirement in requirements
        if not requirement.matched and requirement.requirement_type == "preferred"
    ]
    related = [
        f"{requirement.display} \u2192 {requirement.related_skill}"
        for requirement in requirements
        if requirement.matched_via == "related"
    ]

    sentence_evidence = []
    if include_sentence_evidence:
        sentence_evidence = semantic.sentence_overlap(
            resume.raw_text, job.description or job.title, top_k=4
        )

    result = MatchResult(
        score=final_score,
        verdict=classify(final_score),
        matched_skills=required_matched,
        related_skills=related,
        missing_skills=required_missing,
        preferred_matched=preferred_matched,
        preferred_missing=preferred_missing,
        components=components,
        requirements=requirements,
        strengths=build_strengths(components, skills_component),
        gaps=build_gaps(components, required_missing),
        recommendations=build_recommendations(components, required_missing, preferred_missing),
        semantic_matches=sentence_evidence,
        summary=_build_summary(resume, job, final_score, required_matched, required_missing),
    )
    return result


def _build_summary(
    resume: ParsedResume,
    job: ParsedJob,
    score: float,
    matched: List[str],
    missing: List[str],
) -> str:
    """One-paragraph plain-English summary of the match."""
    candidate = resume.name or "This candidate"
    matched_text = ", ".join(matched[:5]) if matched else "none of the listed skills"
    if missing:
        missing_text = ", ".join(missing[:5])
        if len(missing) > 5:
            missing_text += f" and {len(missing) - 5} more"
    else:
        missing_text = "none"

    return (
        f"{candidate} scores {score:.1f}/100 against the "
        f"'{job.title}' role. Matched: {matched_text}. Not evidenced: {missing_text}. "
        f"Experience detected: {resume.total_experience_years:g} years."
    )


def rank_candidates(
    results: List[tuple],  # [(resume_obj, match_result), ...]
    weights: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """
    Rank candidates by score, with a deterministic tie-break.

    ``results`` is a list of ``(resume, MatchResult)`` pairs.
    """
    validate_weights(weights)

    enriched = []
    for resume, result in results:
        # Tie-break on skills, then experience: a candidate who matches every
        # required skill outranks an equally-scoring candidate who does not.
        skills_score = next(
            (component.score for component in result.components if component.name == "skills"),
            0.0,
        )
        enriched.append((result.score, skills_score, resume.total_experience_years, resume, result))

    enriched.sort(key=lambda item: (item[0], item[1], item[2], item[3].name or ""), reverse=True)

    ranked: List[Dict[str, Any]] = []
    for position, (score, skills_score, _years, resume, result) in enumerate(enriched, start=1):
        payload = result.to_dict()
        payload["rank"] = position
        payload["candidate"] = {
            "name": resume.name or f"Candidate {position}",
            "email": resume.email,
            "filename": resume.filename,
            "skills": resume.skill_display,
            "skills_by_category": resume.skills_by_category,
            "experience_years": resume.total_experience_years,
            "education": resume.education_label,
            "sections_found": resume.sections_found,
        }
        payload["skills_score"] = round(skills_score, 4)
        ranked.append(payload)

    return ranked