"""
AI resume improvement assistant.

Produces targeted, actionable feedback on a resume - optionally aimed at a
specific job. Every suggestion is grounded in the candidate's own text: the
"before" strings are real lines from their resume, so nothing here is generic
career advice.

Checks performed:

* contact block completeness
* section structure
* bullet quality (weak verbs, length, punctuation)
* quantification - the single highest-impact fix for most resumes
* keyword coverage against the target role
* date consistency and experience descriptions

Pure data in, plain dict out.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from . import skill_taxonomy as taxonomy
from .job_parser import ParsedJob, build_requirements
from .resume_parser import ParsedResume

# --------------------------------------------------------------------------
# Lexical resources
# --------------------------------------------------------------------------

#: Verbs that show ownership and impact.
STRONG_VERBS: Set[str] = {
    "architected", "automated", "built", "consolidated", "created", "cut", "delivered",
    "deployed", "designed", "developed", "drove", "eliminated", "engineered",
    "established", "executed", "expanded", "generated", "grew", "implemented",
    "improved", "increased", "introduced", "launched", "led", "lowered", "maintained",
    "managed", "mentored", "migrated", "modernised", "modernized", "optimised",
    "optimized", "orchestrated", "owned", "planned", "reduced", "refactored",
    "released", "resolved", "revamped", "scaled", "shipped", "simplified", "spearheaded",
    "standardised", "standardized", "streamlined", "supported", "transformed", "upgraded",
}

#: Phrases that signal a passive role with no measurable outcome.
WEAK_PHRASES: Dict[str, str] = {
    "responsible for": "Led",
    "in charge of": "Led",
    "worked on": "Built",
    "worked with": "Partnered with",
    "helped with": "Contributed to",
    "helped to": "Contributed to",
    "assisted with": "Supported",
    "involved in": "Delivered",
    "participated in": "Contributed to",
    "duties included": "Delivered",
    "tasked with": "Owned",
    "assigned to": "Owned",
    "familiar with": "Experienced in",
    "exposure to": "Hands-on with",
}

#: A metric is a number, a percentage, a currency amount or a multiple.
METRIC_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*%)|(\$\s?\d)|(\b\d+(?:\.\d+)?\s?(?:x\b|times|k\b|m\b|million|billion))|"
    r"(\b\d{2,}\b)",
    re.IGNORECASE,
)

#: Lines the candidate should never leave on a resume.
BOILERPLATE_RE = re.compile(
    r"(references available upon request|available upon request|"
    r"hard[- ]working|team player|self[- ]starter|detail[- ]oriented|"
    r"think outside the box|go[- ]getter|dyno|passionate about|"
    r"responsible for|references will be provided)",
    re.IGNORECASE,
)

#: Sections a modern resume should contain.
EXPECTED_SECTIONS: List[Tuple[str, str]] = [
    ("summary", "Summary"),
    ("skills", "Skills"),
    ("experience", "Experience"),
    ("education", "Education"),
]

#: A reasonable resume length in words.
MIN_WORDS, IDEAL_WORDS, MAX_WORDS = 250, 600, 1100

_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}


def _suggestion(
    category: str,
    severity: str,
    issue: str,
    fix: str,
    before: str = "",
    after: str = "",
    evidence: str = "",
) -> Dict[str, Any]:
    return {
        "category": category,
        "severity": severity,
        "issue": issue,
        "fix": fix,
        "example_before": before,
        "example_after": after,
        "evidence": evidence,
    }


def _bullets(resume: ParsedResume) -> List[Tuple[str, str]]:
    """Return ``(owner, bullet_text)`` pairs from experience descriptions."""
    out: List[Tuple[str, str]] = []
    for entry in resume.experience:
        for line in (entry.description or "").split("\n"):
            cleaned = line.strip(" -*•\t")
            if cleaned:
                out.append((entry.title or entry.company or "Experience", cleaned))
    return out


def _check_contact(resume: ParsedResume) -> List[Dict[str, Any]]:
    suggestions: List[Dict[str, Any]] = []

    if not resume.name:
        suggestions.append(
            _suggestion(
                "contact",
                "high",
                "No candidate name was detected.",
                "Your name must be the first thing on the page. Add it as a clear heading.",
            )
        )
    if not resume.email:
        suggestions.append(
            _suggestion(
                "contact",
                "high",
                "No email address was detected.",
                "Add a professional email address in the header block.",
            )
        )
    if not resume.phone:
        suggestions.append(
            _suggestion(
                "contact",
                "low",
                "No phone number was detected.",
                "Add a phone number if you want recruiters to be able to call you.",
            )
        )
    if not resume.links:
        suggestions.append(
            _suggestion(
                "contact",
                "medium",
                "No LinkedIn or GitHub profile was found.",
                "Add a LinkedIn URL, and a GitHub link if you write code. Recruiters "
                "check them.",
                after="linkedin.com/in/your-name | github.com/your-handle",
            )
        )

    return suggestions


def _check_sections(resume: ParsedResume) -> List[Dict[str, Any]]:
    suggestions: List[Dict[str, Any]] = []
    found = set(resume.sections_found)

    for key, label in EXPECTED_SECTIONS:
        if key not in found:
            severity = "high" if key in ("experience", "skills") else "medium"
            suggestions.append(
                _suggestion(
                    "structure",
                    severity,
                    f"No '{label}' section was detected.",
                    f"Recruiters scan for '{label}' by name. Add an explicit "
                    f"'{label.upper()}' heading.",
                )
            )

    if not resume.experience:
        suggestions.append(
            _suggestion(
                "structure",
                "high",
                "No employment entries were detected.",
                "Add your roles with company, title and dates, even for "
                "unpaid or personal projects.",
            )
        )
    elif not any(entry.description for entry in resume.experience):
        suggestions.append(
            _suggestion(
                "structure",
                "high",
                "Your experience entries have no descriptions.",
                "Each role needs bullets describing what you built and what changed "
                "as a result.",
            )
        )

    return suggestions


def _check_length(resume: ParsedResume) -> List[Dict[str, Any]]:
    words = resume.word_count
    if words < MIN_WORDS:
        return [
            _suggestion(
                "length",
                "medium",
                f"This resume is only {words} words, which is thin.",
                f"Aim for roughly {MIN_WORDS}-{IDEAL_WORDS} words. Expand the "
                f"weakest role with concrete outcomes.",
            )
        ]
    if words > MAX_WORDS:
        return [
            _suggestion(
                "length",
                "medium",
                f"This resume is {words} words, which is long for a single page.",
                f"Cut to roughly {IDEAL_WORDS} words: remove roles older than "
                f"10 years and compress early bullets.",
            )
        ]
    return []


def _check_quantification(resume: ParsedResume) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """The highest-value check: how many bullets carry a number?"""
    suggestions: List[Dict[str, Any]] = []
    bullets = _bullets(resume)

    if not bullets:
        return suggestions, {"total": 0, "with_metrics": 0, "rate": 0.0}

    with_metrics = [text for _owner, text in bullets if METRIC_RE.search(text)]
    rate = len(with_metrics) / len(bullets)

    stats = {
        "total": len(bullets),
        "with_metrics": len(with_metrics),
        "rate": round(rate, 3),
    }

    if rate < 0.25:
        missing = [text for _owner, text in bullets if not METRIC_RE.search(text)][:2]
        suggestions.append(
            _suggestion(
                "quantification",
                "high",
                f"Only {len(with_metrics)} of {len(bullets)} bullets contain a number.",
                "Recruiters scan for impact. Rewrite achievements to include a "
                "metric: time saved, scale, revenue, percentage change or team size.",
                before=missing[0] if missing else "",
                after=(
                    "Improved checkout performance"
                    if not missing
                    else _quantified_example(missing[0])
                ),
            )
        )
    elif rate < 0.4:
        suggestions.append(
            _suggestion(
                "quantification",
                "medium",
                f"Only {len(with_metrics)} of {len(bullets)} bullets contain a number.",
                "You are closer than most, but roughly two thirds of your bullets "
                "have no measurable outcome.",
            )
        )

    return suggestions, stats


def _quantified_example(bullet: str) -> str:
    """Turn an unquantified bullet into a quantified template version."""
    cleaned = re.sub(r"^\s*[-*•]\s*", "", bullet).rstrip(".")
    # A generic but clearly-bracketed prompt the candidate fills in.
    return f"{cleaned}, reducing [metric] by [X]% across [scope]"


def _check_bullets(resume: ParsedResume) -> List[Dict[str, Any]]:
    suggestions: List[Dict[str, Any]] = []
    bullets = _bullets(resume)

    weak_found: Optional[str] = None
    for _owner, text in bullets:
        lowered = text.lower()
        for phrase, replacement in WEAK_PHRASES.items():
            if phrase in lowered:
                weak_found = text
                suggestions.append(
                    _suggestion(
                        "wording",
                        "medium",
                        f"The phrase '{phrase}' hides your contribution.",
                        f"Start with a strong verb such as '{replacement}' instead. "
                        f"Passive phrasing reads as support work.",
                        before=text,
                        after=re.sub(
                            re.escape(phrase), replacement, text, flags=re.IGNORECASE
                        ),
                    )
                )
                break
        if weak_found:
            break

    boilerplate = [
        text for _owner, text in bullets if BOILERPLATE_RE.search(text)
    ][:2]
    for text in boilerplate:
        suggestions.append(
            _suggestion(
                "wording",
                "medium",
                "This bullet is filler that any candidate could have written.",
                "Replace it with something specific to you, or delete it. "
                "'Team player' and 'hard-working' carry no information.",
                before=text,
            )
        )

    # Bullets that are too short rarely say anything.
    terse = [text for _owner, text in bullets if len(text.split()) < 6][:1]
    for text in terse:
        suggestions.append(
            _suggestion(
                "wording",
                "low",
                "This bullet is too short to convey an outcome.",
                "Expand it to say what you built and what changed as a result.",
                before=text,
            )
        )

    # Bullets that are too long become walls of text.
    wordy = [text for _owner, text in bullets if len(text.split()) > 45][:1]
    for text in wordy:
        suggestions.append(
            _suggestion(
                "structure",
                "low",
                f"This bullet is {len(text.split())} words long.",
                "Split it into two bullets, or cut it to one line. Long bullets get "
                "skipped.",
                before=text[:160],
            )
        )

    # Do the bullets actually start with action verbs?
    if bullets:
        verb_count = 0
        for _owner, text in bullets:
            first_word = re.sub(r"[^a-z]", "", text.split()[0].lower()) if text.split() else ""
            if first_word in STRONG_VERBS:
                verb_count += 1
        if verb_count / len(bullets) < 0.3:
            suggestions.append(
                _suggestion(
                    "wording",
                    "medium",
                    f"Only {verb_count} of {len(bullets)} bullets start with a strong action verb.",
                    "Open each bullet with a past-tense action verb such as Led, Built, "
                    "Reduced or Migrated.",
                    after="Reduced p99 latency by 38% by rewriting the hot query path.",
                )
            )

    return suggestions


def _check_dates(resume: ParsedResume) -> List[Dict[str, Any]]:
    suggestions: List[Dict[str, Any]] = []

    missing_dates = [
        entry for entry in resume.experience if not (entry.start and entry.end)
    ]
    if missing_dates and resume.experience:
        suggestions.append(
            _suggestion(
                "structure",
                "medium",
                f"{len(missing_dates)} role(s) have no start and end dates.",
                "Recruiters calculate your years of experience from these dates. "
                "Use 'Present' for your current role.",
                before=(missing_dates[0].title or "A role"),
            )
        )

    for entry in resume.experience:
        if entry.duration_years and entry.duration_years < 0.2 and entry.start:
            suggestions.append(
                _suggestion(
                    "structure",
                    "low",
                    f"'{entry.title or entry.company}' shows a duration of "
                    f"{entry.duration_years:g} months.",
                    "Very short roles often read as noise. Keep it only if it is "
                    "relevant, and bundle it under an earlier heading.",
                )
            )
            break

    return suggestions


def _check_keywords(
    resume: ParsedResume, job: Optional[ParsedJob]
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Keyword coverage against the target role."""
    coverage: Dict[str, Any] = {
        "job_analysed": bool(job),
        "covered": [],
        "missing_required": [],
        "missing_preferred": [],
        "rate": 0.0,
    }
    if not job:
        return [], coverage

    requirements = build_requirements(job)
    resume_skills: Set[str] = set(resume.skills)

    covered, missing_required, missing_preferred = [], [], []
    for requirement in requirements:
        label = requirement.display
        if requirement.skill in resume_skills:
            covered.append(label)
        elif requirement.requirement_type == "required":
            missing_required.append(label)
        else:
            missing_preferred.append(label)

    total = len(covered) + len(missing_required)
    rate = (len(covered) / total) if total else 0.0

    coverage.update(
        {
            "covered": covered,
            "missing_required": missing_required,
            "missing_preferred": missing_preferred,
            "rate": round(rate, 3),
        }
    )

    suggestions: List[Dict[str, Any]] = []
    if missing_required:
        # Only complain about keywords that are genuinely absent from the whole
        # document - otherwise the candidate has them and it is just parsing.
        truly_absent = [
            label
            for label in missing_required
            if taxonomy.normalize(label) not in (resume.raw_text or "").lower()
        ]
        if truly_absent:
            suggestions.append(
                _suggestion(
                    "keywords",
                    "high",
                    f"{len(truly_absent)} required keyword(s) for this role do not "
                    f"appear anywhere in your resume: {', '.join(truly_absent[:5])}.",
                    "If you genuinely have this experience, name it explicitly in "
                    "your skills and in the relevant role. Applicant tracking "
                    "systems search literal terms.",
                    after=", ".join(truly_absent[:4]),
                )
            )
        else:
            suggestions.append(
                _suggestion(
                    "keywords",
                    "low",
                    "Some required keywords were detected only in prose.",
                    "Surface them in the skills section too, so both humans and "
                    "keyword search find them.",
                    after=", ".join(missing_required[:4]),
                )
            )

    return suggestions, coverage


def _strengths(resume: ParsedResume, stats: Dict[str, Any]) -> List[str]:
    """What is already working, so the feedback is not only criticism."""
    strengths: List[str] = []

    if resume.name and resume.email:
        strengths.append("Contact details are complete and easy to find.")
    if set(resume.sections_found) >= {"experience", "education"}:
        strengths.append("Standard sections are present and clearly labelled.")
    if stats.get("rate", 0) >= 0.4:
        strengths.append(
            f"{stats['with_metrics']} of {stats['total']} bullets carry a metric - "
            f"that is well above average."
        )
    if len(resume.skills) >= 10:
        strengths.append(
            f"{len(resume.skills)} recognised skills extracted - good keyword coverage."
        )
    if resume.total_experience_years >= 1:
        strengths.append(
            f"Experience dates parse cleanly to roughly "
            f"{resume.total_experience_years:g} years."
        )
    if any(entry.duration_years for entry in resume.experience):
        strengths.append("Roles include dated ranges, so tenure is verifiable.")

    return strengths


def review_resume(
    resume: ParsedResume,
    job: Optional[ParsedJob] = None,
) -> Dict[str, Any]:
    """
    Review a resume and return prioritised, evidence-backed suggestions.

    Pass ``job`` to add keyword coverage against a specific role.
    """
    suggestions: List[Dict[str, Any]] = []
    suggestions.extend(_check_contact(resume))
    suggestions.extend(_check_sections(resume))
    suggestions.extend(_check_length(resume))
    suggestions.extend(_check_dates(resume))

    bullet_suggestions = _check_bullets(resume)
    suggestions.extend(bullet_suggestions)

    quant_suggestions, quant_stats = _check_quantification(resume)
    suggestions.extend(quant_suggestions)

    keyword_suggestions, coverage = _check_keywords(resume, job)
    suggestions.extend(keyword_suggestions)

    # Most severe first; stable within a severity so ordering never flickers.
    suggestions.sort(key=lambda item: _SEVERITY_RANK[item["severity"]])

    high = sum(1 for item in suggestions if item["severity"] == "high")
    medium = sum(1 for item in suggestions if item["severity"] == "medium")
    low = sum(1 for item in suggestions if item["severity"] == "low")

    # Resume quality: start at 100 and subtract per finding.
    penalty = high * 12 + medium * 6 + low * 2
    if not job:
        penalty = int(penalty * 0.8)  # fewer checks run without a target role
    quality = max(0, min(100, 100 - penalty))

    return {
        "quality_score": quality,
        "quality_label": _quality_label(quality),
        "summary": _summary(resume, job, quality, high, medium, low),
        "total_suggestions": len(suggestions),
        "high_priority": high,
        "medium_priority": medium,
        "low_priority": low,
        "suggestions": suggestions,
        "keyword_coverage": coverage,
        "quantification": quant_stats,
        "strengths": _strengths(resume, quant_stats),
        "sections_present": resume.sections_found,
        "job_analysed": job.title if job else None,
    }


def _quality_label(score: int) -> str:
    if score >= 85:
        return "Strong"
    if score >= 70:
        return "Good, with room to improve"
    if score >= 50:
        return "Needs work"
    return "Poor - significant rewriting needed"


def _summary(
    resume: ParsedResume,
    job: Optional[ParsedJob],
    quality: int,
    high: int,
    medium: int,
    low: int,
) -> str:
    target = f" for '{job.title}'" if job else ""
    parts = [
        f"This resume{target} scores {quality}/100 on presentation and evidence quality."
    ]
    if high:
        parts.append(
            f"{high} high-priority issue(s) will cost you interviews: start with those."
        )
    elif medium:
        parts.append("No critical issues. The remaining suggestions are refinements.")
    else:
        parts.append("Nothing significant to fix.")

    parts.append(
        f"{len(resume.experience)} role(s), {resume.total_experience_years:g} years of "
        f"experience, {len(resume.skills)} recognised skills."
    )
    return " ".join(parts)


def before_after_examples(suggestions: List[Dict[str, Any]], limit: int = 4) -> List[Dict[str, Any]]:
    """Pull out the concrete rewrites so the UI can show them prominently."""
    return [
        {
            "before": item["example_before"],
            "after": item["example_after"],
            "category": item["category"],
            "reason": item["issue"],
        }
        for item in suggestions
        if item["example_before"] and item["example_after"]
    ][:limit]