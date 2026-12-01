"""
Skill gap analysis.

Answers a different question from the matching engine. The matcher asks
"how well does this resume fit this role?"; this module asks "what is missing,
how much does each gap cost, and what should the candidate do next?"

Every gap is traceable: the skill comes from the parsed job, the "closest match"
comes from the parsed resume, and each recommendation names a concrete resource.

Pure data in, plain dict out - no I/O, no web dependencies.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Set

from . import config, learning_resources
from . import skill_taxonomy as taxonomy
from .job_parser import ParsedJob, build_requirements
from .resume_parser import ParsedResume

logger = logging.getLogger(__name__)

#: Categories where absence of the skill blocks most backend/platform roles.
CRITICAL_CATEGORIES: Set[str] = {
    "Language",
    "Database",
    "Cloud & DevOps",
    "Data & ML",
}

#: Categories where a substitute or adjacent skill often suffices.
SOFT_CATEGORIES: Set[str] = {"Practice", "Testing", "Other"}

#: Rough weight of one skill category to the overall compatibility score.
CATEGORY_IMPACT: Dict[str, float] = {
    "Language": 1.0,
    "Database": 0.9,
    "Cloud & DevOps": 0.9,
    "Data & ML": 0.9,
    "Backend": 0.85,
    "Frontend": 0.75,
    "Mobile": 0.7,
    "Testing": 0.5,
    "Practice": 0.35,
    "Other": 0.4,
}


def _count_mentions(text: str, skill: str) -> int:
    """How many times a skill is mentioned in the resume."""
    if not text or not skill:
        return 0
    return len(re.findall(taxonomy._alias_pattern(taxonomy.normalize(skill)), (text or "").lower()))


def _is_weak_evidence(resume: ParsedResume, canonical: str) -> bool:
    """
    Detect a skill that is listed but never actually used.

    A skill that appears only in the skills list, and never in an experience
    description, is claimed rather than demonstrated. That is a real and common
    problem, and worth flagging separately from "not mentioned at all".
    """
    if canonical not in resume.skills:
        return False

    # Any mention outside the skills section counts as evidence.
    narrative = "\n".join(
        [resume.summary]
        + [entry.description for entry in resume.experience]
        + [resume.raw_text]
    )
    narrative_mentions = _count_mentions(narrative, canonical)

    return narrative_mentions <= 1


def _severity(requirement_type: str, category: str, weight: float) -> str:
    """Classify how much a missing requirement matters."""
    if requirement_type == "preferred":
        return "nice_to_have"

    if category in CRITICAL_CATEGORIES and weight >= 1.0:
        return "critical"

    return "important"


_SEVERITY_ORDER = {"critical": 0, "important": 1, "nice_to_have": 2}


def analyse_gaps(
    resume: ParsedResume,
    job: ParsedJob,
    include_resources: bool = True,
) -> Dict[str, Any]:
    """
    Produce a full gap analysis for one candidate against one role.

    Returns a plain dictionary suitable for direct JSON serialisation.
    """
    requirements = build_requirements(job)
    resume_skills: Set[str] = set(resume.skills)

    # Total requirement weight, used to express each gap as its true share of
    # the score. Without this the individual impacts sum to more than the whole
    # skills component is worth.
    total_weight = sum(requirement.weight for requirement in requirements) or 1.0
    max_skills_points = config.WEIGHT_SKILLS * 100

    gaps: List[Dict[str, Any]] = []
    strengths: List[Dict[str, Any]] = []

    for requirement in requirements:
        canonical = requirement.skill
        category = requirement.category

        if canonical in resume_skills:
            # --- Present ---------------------------------------------------
            weak = _is_weak_evidence(resume, canonical)
            strengths.append(
                {
                    "skill": canonical,
                    "display": requirement.display,
                    "category": category,
                    "requirement_type": requirement.requirement_type,
                    "evidence_quality": "weak" if weak else "solid",
                    "note": (
                        "Listed as a skill but never demonstrated in your "
                        "experience descriptions. Add a concrete example."
                        if weak
                        else "Evidenced in your experience."
                    ),
                }
            )
            continue

        # --- Absent --------------------------------------------------------
        substitutes = taxonomy.related_skills(canonical) & resume_skills
        closest = sorted(substitutes)[0] if substitutes else None

        severity = _severity(requirement.requirement_type, category, requirement.weight)
        impact = CATEGORY_IMPACT.get(category, 0.5)

        # True share of the final score this gap is responsible for.
        score_impact = (requirement.weight / total_weight) * max_skills_points

        reason = (
            f"{requirement.display} is a "
            f"{'required' if requirement.requirement_type == 'required' else 'preferred'} "
            f"skill for this role and is not evidenced in the resume."
        )
        if closest:
            reason += (
                f" Your closest adjacent skill is "
                f"{taxonomy.display_name(closest)}."
            )

        action = _action_for(requirement, closest, severity)

        gap = {
            "skill": canonical,
            "display": requirement.display,
            "category": category,
            "severity": severity,
            "requirement_type": requirement.requirement_type,
            "weight": round(requirement.weight, 3),
            "category_impact": impact,
            "score_impact": round(score_impact, 2),
            "gap_type": "missing",
            "reason": reason,
            "closest_match": taxonomy.display_name(closest) if closest else None,
            "partial_credit_available": bool(closest),
            "action": action,
            "estimated_effort": learning_resources.effort_for(severity),
        }

        if include_resources:
            gap["resources"] = learning_resources.resources_for(canonical)

        gaps.append(gap)

    # Skills they claim but which the role never asked for: worth a mention so
    # the candidate can decide whether to trim or reposition.
    unmatched = sorted(resume_skills - {r.skill for r in requirements})
    outside_scope = [
        {
            "skill": skill,
            "display": taxonomy.display_name(skill),
            "category": taxonomy.category_of(skill),
            "note": "Not requested by this role. Keep only if it strengthens your pitch.",
        }
        for skill in unmatched
    ][:10]

    gaps.sort(key=lambda g: (_SEVERITY_ORDER[g["severity"]], -g["score_impact"]))

    # --- Readiness -------------------------------------------------------
    blocking_impact = sum(
        gap["score_impact"] for gap in gaps if gap["severity"] != "nice_to_have"
    )
    readiness, readiness_label, readiness_note = _readiness(gaps, blocking_impact)

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for gap in gaps:
        grouped.setdefault(gap["category"], []).append(gap)

    plan = _learning_plan(gaps)
    total_impact = sum(gap["score_impact"] for gap in gaps)

    return {
        "summary": _summary(resume, job, gaps, readiness, readiness_label),
        "readiness_score": readiness,
        "readiness_label": readiness_label,
        "readiness_note": readiness_note,
        "total_gaps": len(gaps),
        "critical_gaps": sum(1 for g in gaps if g["severity"] == "critical"),
        "important_gaps": sum(1 for g in gaps if g["severity"] == "important"),
        "nice_to_have_gaps": sum(1 for g in gaps if g["severity"] == "nice_to_have"),
        # Cannot exceed the 40 points the skills component is worth.
        "recoverable_score_points": round(min(blocking_impact, max_skills_points), 1),
        "total_score_impact": round(total_impact, 1),
        "max_available_points": max_skills_points,
        "gaps": gaps,
        "gaps_by_category": grouped,
        "strengths": strengths,
        "weak_evidence": [s for s in strengths if s["evidence_quality"] == "weak"],
        "outside_scope_skills": outside_scope,
        "learning_plan": plan,
        "estimated_effort_weeks": _effort_weeks(gaps),
    }


def _action_for(requirement, closest: Optional[str], severity: str) -> str:
    """A concrete, specific next step - never generic advice."""
    display = requirement.display

    if closest:
        adjacent = taxonomy.display_name(closest)
        return (
            f"Either learn {display} properly, or make the relationship to "
            f"{adjacent} explicit: say in your resume where the two overlap, "
            f"and where they differ. That alone is often enough for a recruiter."
        )

    if severity == "critical":
        return (
            f"Treat {display} as a blocker. Build one small, real project that "
            f"uses it and describe the outcome with a number."
        )
    if severity == "important":
        return (
            f"Add hands-on {display} evidence. A short project, an internship "
            f"task, or an internal project counts."
        )
    return (
        f"Optional. Only worth pursuing if you can show it. Mentioning "
        f"{display} without evidence does not help you here."
    )


#: Readiness penalty applied per gap severity.
_SEVERITY_PENALTY = {"critical": 18.0, "important": 7.0, "nice_to_have": 2.0}

#: Readiness bands. The label is always derived from the score so the two can
#: never contradict each other.
_READINESS_BANDS = [
    (85, "Ready to apply"),
    (70, "Competitive"),
    (50, "Stretch"),
    (30, "Not yet ready"),
    (0, "Significant preparation needed"),
]


def _readiness(gaps: List[Dict[str, Any]], blocking_impact: float) -> tuple:
    """
    Judge how ready the candidate is to apply for this role.

    The score is penalty-based (a missing core skill costs far more than a
    missing nice-to-have) and the label is derived from that score, so a
    candidate is never shown "81/100" alongside "Not yet ready".
    """
    critical = sum(1 for g in gaps if g["severity"] == "critical")
    important = sum(1 for g in gaps if g["severity"] == "important")
    nice = sum(1 for g in gaps if g["severity"] == "nice_to_have")

    penalty = (
        critical * _SEVERITY_PENALTY["critical"]
        + important * _SEVERITY_PENALTY["important"]
        + nice * _SEVERITY_PENALTY["nice_to_have"]
    )
    readiness = max(0.0, min(100.0, 100.0 - penalty))

    label = next(
        name for threshold, name in _READINESS_BANDS if readiness >= threshold
    )

    # The nuance the score alone cannot express.
    if critical == 0 and important == 0:
        note = "No blocking gaps. Tailor your resume wording and apply."
    elif critical == 0:
        note = (
            f"{important} important gap(s) remain but nothing is blocking. "
            f"Close the top one and this becomes a strong application."
        )
    elif critical == 1:
        note = (
            f"One blocking gap ({', '.join(g['display'] for g in gaps if g['severity'] == 'critical')}). "
            f"Apply anyway if the role is a step up, but close it first."
        )
    else:
        note = (
            f"{critical} blocking gaps ({', '.join(g['display'] for g in gaps if g['severity'] == 'critical')}). "
            f"Either close them or target a role that does not require them."
        )

    return round(readiness, 1), label, note


def _learning_plan(gaps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Turn gaps into an ordered, actionable plan."""
    plan: List[Dict[str, Any]] = []

    for gap in gaps:
        if gap["severity"] == "nice_to_have":
            continue
        plan.append(
            {
                "order": len(plan) + 1,
                "focus": gap["display"],
                "severity": gap["severity"],
                "why": gap["reason"],
                "action": gap["action"],
                "effort": gap["estimated_effort"],
                "resources": gap.get("resources", [])[:2],
                "done_when": _done_when(gap),
            }
        )

    if not plan and not gaps:
        plan.append(
            {
                "order": 1,
                "focus": "Tailor your application",
                "severity": "complete",
                "why": "Every requirement is already evidenced.",
                "action": "Reorder your resume to lead with the role's top three skills.",
                "effort": "A few hours",
                "resources": [],
                "done_when": "A recruiter can find the three most important skills in the first 10 seconds.",
            }
        )

    return plan


def _done_when(gap: Dict[str, Any]) -> str:
    """A concrete definition of done for a gap."""
    display = gap["display"]
    category = gap["category"]

    if category in ("Cloud & DevOps", "Testing"):
        return f"A deployed or automated example of {display} appears in your resume with a measurable outcome."
    if category in ("Data & ML",):
        return f"A project using {display} with a stated metric or evaluation result."
    if category in ("Language", "Backend", "Frontend"):
        return f"A shipped feature or project written with {display} and described in one or two bullets."
    return f"You can discuss {display} concretely, and your resume shows where you used it."


def _effort_weeks(gaps: List[Dict[str, Any]]) -> str:
    """
    A planning range rather than a false-precision number.

    Learning Kubernetes and learning React are not comparable tasks, so a single
    integer would imply an accuracy that does not exist.
    """
    critical = sum(1 for g in gaps if g["severity"] == "critical")
    important = sum(1 for g in gaps if g["severity"] == "important")

    if not critical and not important:
        return "No blocking gaps"

    low = critical * 4 + important * 1.5
    high = critical * 8 + important * 4
    return f"{low:.0f}-{high:.0f} weeks"


def _summary(
    resume: ParsedResume,
    job: ParsedJob,
    gaps: List[Dict[str, Any]],
    readiness: float,
    readiness_label: str,
) -> str:
    candidate = resume.name or "This candidate"

    if not gaps:
        return (
            f"{candidate} evidences every requirement for '{job.title}'. "
            f"No gaps identified - focus on tailoring and applying."
        )

    blocking = [g["display"] for g in gaps if g["severity"] == "critical"][:3]
    optional = [g["display"] for g in gaps if g["severity"] == "nice_to_have"][:3]

    parts = [
        f"{candidate} is '{readiness_label}' for '{job.title}' ({readiness}/100 readiness).",
        f"{len(gaps)} gap(s) found.",
    ]
    if blocking:
        parts.append(f"Blocking: {', '.join(blocking)}.")
    if optional:
        parts.append(f"Optional: {', '.join(optional)}.")

    return " ".join(parts)