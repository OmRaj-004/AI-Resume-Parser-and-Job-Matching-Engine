"""
Job description parsing.

Accepts a free-text job description and/or explicit structured fields supplied
by the frontend form. Explicit fields always win; the free text is used to fill
gaps. Skills found in both places are merged and de-duplicated.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from . import skill_taxonomy as taxonomy


@dataclass
class Requirement:
    """A single skill requirement with its importance and match state."""

    skill: str
    display: str
    category: str
    requirement_type: str = "required"  # "required" | "preferred"
    weight: float = 1.0
    matched: bool = False
    matched_via: str = ""       # "exact" | "related" | "missing"
    related_skill: str = ""
    evidence: str = ""


@dataclass
class ParsedJob:
    title: str = ""
    company: str = ""
    description: str = ""
    required_skills: List[str] = field(default_factory=list)
    preferred_skills: List[str] = field(default_factory=list)
    min_experience_years: float = 0.0
    max_experience_years: float = 0.0
    required_education_level: int = 0
    education_label: str = "Not specified"
    certifications: List[str] = field(default_factory=list)
    responsibilities: List[str] = field(default_factory=list)
    benefits: List[str] = field(default_factory=list)
    detected_skills: List[str] = field(default_factory=list)
    skills_by_category: Dict[str, List[str]] = field(default_factory=dict)
    is_remote: bool = False
    seniority: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------
# Extraction helpers
# --------------------------------------------------------------------------

_SENIORITY_KEYWORDS = {
    "intern": "Intern",
    "internship": "Intern",
    "trainee": "Trainee",
    "junior": "Junior",
    "entry level": "Junior",
    "entry-level": "Junior",
    "associate": "Mid-level",
    "mid level": "Mid-level",
    "mid-level": "Mid-level",
    "intermediate": "Mid-level",
    "senior": "Senior",
    "sr.": "Senior",
    "lead": "Lead",
    "principal": "Principal",
    "staff": "Staff",
    "head of": "Lead",
    "director": "Director",
    "manager": "Manager",
    "chief": "Executive",
    "cto": "Executive",
    "vp": "Executive",
}

_EXPERIENCE_RANGE_RE = re.compile(
    r"(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.IGNORECASE
)

# "5+ years of experience", "at least 3 years", "minimum 5 years experience".
_YEARS_MIN_MARKER = r"(?:minimum|at least|min\.?|min|no less than|over|more than)"
_YEARS_TOKEN = r"(\d{1,2})\s*\+?\s*(?:years?|yrs?)"

_MIN_EXPERIENCE_RE = re.compile(
    # Number first, then "years", then filler, then the word "experience".
    rf"{_YEARS_TOKEN}\s*(?:of\s+)?(?:[a-z]{{2,14}}\s+){{0,4}}?(?:professional\s+|industry\s+|"
    rf"relevant\s+|hands[- ]on\s+|software\s+|work\s+|industry\s+)*experience"
    # ...or an explicit minimum marker.
    rf"|{_YEARS_MIN_MARKER}\s*(?:of\s*)?{_YEARS_TOKEN}",
    re.IGNORECASE,
)

_MAX_EXPERIENCE_RE = re.compile(
    r"(?:up to|max(?:imum)?\.?)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.IGNORECASE
)

_PREFERRED_MARKERS = re.compile(
    r"\b(preferred|ideally|ideals|nice[- ]to[- ]have|bonus|desirable|optional|"
    r"plus|advantageous|a plus)\b",
    re.IGNORECASE,
)

_TITLE_LINE_RE = re.compile(r"^\s*(?:job\s*title|position|role|title)\s*[:\-]\s*(.+)$", re.IGNORECASE)
_COMPANY_LINE_RE = re.compile(r"^\s*(?:company|employer|organisation|organization)\s*[:\-]\s*(.+)$", re.IGNORECASE)

_BULLET_RE = re.compile(r"^\s*(?:[-*•▪●·‣⁃]|\d+[.)])\s+")


#: Verbs that mean a seniority word describes *other people*, not this role.
#: "Mentor junior engineers" must not make the role a Junior one.
_OTHER_PEOPLE_CONTEXT = re.compile(
    r"\b(mentor|mentoring|coach|coaching|manage|managing|lead|leading|supervise|"
    r"supervising|train|training|guide|guiding|support|supporting|help|helping|"
    r"work with|working with|alongside|hiring|onboard)\w*\s+(?:\w+\s+){0,2}$",
    re.IGNORECASE,
)


def detect_seniority(text: str, title: str = "") -> str:
    """
    Infer the role's seniority level.

    The title is authoritative. The description is only consulted when the
    title gives nothing, and even then a seniority word describing someone else
    ("mentor junior engineers") is ignored.
    """
    def _scan(haystack: str, respect_context: bool) -> str:
        for keyword in sorted(_SENIORITY_KEYWORDS, key=len, reverse=True):
            for match in re.finditer(
                rf"(?<!\w){re.escape(keyword)}(?!\w)", haystack, re.IGNORECASE
            ):
                if respect_context:
                    prefix = haystack[max(0, match.start() - 40): match.start()]
                    if _OTHER_PEOPLE_CONTEXT.search(prefix):
                        continue
                return _SENIORITY_KEYWORDS[keyword]
        return ""

    if title:
        found = _scan(title.lower(), respect_context=False)
        if found:
            return found

    return _scan(text.lower(), respect_context=True)


def extract_experience_requirements(text: str) -> Tuple[float, float]:
    """Return ``(min_years, max_years)``."""
    minimum = 0.0
    maximum = 0.0

    range_match = _EXPERIENCE_RANGE_RE.search(text)
    if range_match:
        low, high = int(range_match.group(1)), int(range_match.group(2))
        if 0 <= low <= high <= 50:
            minimum, maximum = float(low), float(high)
            return minimum, maximum

    min_match = _MIN_EXPERIENCE_RE.search(text)
    if min_match:
        value = min_match.group(1) or min_match.group(2)
        if value:
            minimum = float(value)

    max_match = _MAX_EXPERIENCE_RE.search(text)
    if max_match:
        maximum = float(max_match.group(1))

    return minimum, maximum


def extract_bullets(text: str, heading_keywords: Tuple[str, ...], limit: int = 12) -> List[str]:
    """Return bullet lines that appear after a matching section heading."""
    results: List[str] = []
    capturing = False

    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        cleaned_heading = re.sub(r"[^a-z ]", "", stripped.lower()).strip()
        if any(cleaned_heading.startswith(keyword) for keyword in heading_keywords):
            capturing = True
            continue

        if capturing and _BULLET_RE.match(line):
            bullet = _BULLET_RE.sub("", stripped).strip()
            if 6 < len(bullet) < 300:
                results.append(bullet)
                if len(results) >= limit:
                    break

    return results


#: Section headings after which everything is treated as "preferred".
_PREFERRED_SECTION_RE = re.compile(
    r"^\s*(?:preferred|nice[- ]to[- ]have|bonus|desirable|desired|optional|"
    r"a plus|plus|extra credit|good to have|advantages?)\b",
    re.IGNORECASE,
)

#: Section headings after which everything is treated as "required".
_REQUIRED_SECTION_RE = re.compile(
    r"^\s*(?:requirements?|required|must have|must have|essential|qualifications|"
    r"minimum qualifications|basic qualifications|what you need|skills)\b",
    re.IGNORECASE,
)

_BULLET_ONLY_RE = re.compile(r"^\s*(?:[-*•▪●·‣⁃]|\d+[.)])\s+")


def extract_preferred_skills(description: str) -> List[str]:
    """
    Find skills that a job description frames as optional rather than required.

    Handles both inline phrasing ("Kafka experience is a plus") and the common
    "PREFERRED" heading followed by a bulleted list, where the marker sits on
    the heading line and the skills on the following lines.
    """
    if not description:
        return []

    found: List[str] = []
    in_preferred_section = False

    for line in description.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        # A heading toggles the mode for the bullets that follow it.
        if _PREFERRED_SECTION_RE.match(stripped) and not _BULLET_ONLY_RE.match(line):
            in_preferred_section = True
            continue
        if _REQUIRED_SECTION_RE.match(stripped) and not _BULLET_ONLY_RE.match(line):
            in_preferred_section = False
            continue

        if in_preferred_section or _PREFERRED_MARKERS.search(line):
            for skill in taxonomy.extract_skills(line):
                if skill not in found:
                    found.append(skill)

    return found


def _split_skill_input(values: Optional[List[str]]) -> Tuple[List[str], List[str]]:
    """
    Split a list of raw skill strings into ``(required, preferred)``.

    A string is treated as "preferred" when it carries a preferred marker.
    """
    required: List[str] = []
    preferred: List[str] = []

    for value in values or []:
        if not value:
            continue
        cleaned = value.strip().lstrip("*-• ")
        canonical = taxonomy.canonicalize(cleaned)
        if not canonical:
            # Keep unrecognised skills so the user still sees them.
            canonical = cleaned.lower()
        if _PREFERRED_MARKERS.search(value):
            preferred.append(canonical)
        else:
            required.append(canonical)

    return _dedupe(required), _dedupe(preferred)


def _dedupe(items: List[str]) -> List[str]:
    seen: List[str] = []
    for item in items:
        if item and item not in seen:
            seen.append(item)
    return seen


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------


def parse_job(
    description: str = "",
    title: str = "",
    company: str = "",
    required_skills: Optional[List[str]] = None,
    preferred_skills: Optional[List[str]] = None,
    min_experience_years: Optional[float] = None,
    required_education: Optional[str] = None,
) -> ParsedJob:
    """
    Build a :class:`ParsedJob` from free text and/or explicit form fields.

    Explicit inputs override anything inferred from the description text.
    """
    description = description or ""
    lines = description.split("\n")

    # --- Title / company -----------------------------------------------------
    if not title:
        for line in lines[:8]:
            match = _TITLE_LINE_RE.match(line)
            if match:
                title = match.group(1).strip()
                break
    if not title:
        # First non-empty line that is not a label and not too long.
        for line in lines[:6]:
            candidate = line.strip()
            if candidate and len(candidate) < 90 and not _BULLET_RE.match(candidate):
                if not re.match(r"^(?:job|position|role|title|company)\b", candidate, re.IGNORECASE):
                    title = candidate
                    break
    if not company:
        for line in lines[:10]:
            match = _COMPANY_LINE_RE.match(line)
            if match:
                company = match.group(1).strip()
                break

    # --- Skills --------------------------------------------------------------
    detected = taxonomy.extract_skills(description)
    grouped: Dict[str, List[str]] = {}
    for skill in detected:
        grouped.setdefault(taxonomy.category_of(skill), []).append(
            taxonomy.display_name(skill)
        )

    explicit_required, _ = _split_skill_input(required_skills)
    explicit_preferred, _ = _split_skill_input(preferred_skills)

    # A skill typed into the required box stays required even if the text
    # mentions it under a "preferred" marker.
    preferred_detected = extract_preferred_skills(description)

    final_required = _dedupe(list(explicit_required) + [
        skill for skill in detected
        if skill not in explicit_required and skill not in preferred_detected
    ])
    final_preferred = _dedupe([
        skill for skill in explicit_preferred
        if skill not in final_required
    ])
    if not explicit_preferred:
        final_preferred = _dedupe([
            skill for skill in preferred_detected if skill not in final_required
        ])

    # --- Experience ----------------------------------------------------------
    detected_min, detected_max = extract_experience_requirements(description)
    if min_experience_years is not None and min_experience_years > 0:
        final_min = float(min_experience_years)
    else:
        final_min = detected_min
    final_max = detected_max

    # --- Education -----------------------------------------------------------
    if required_education:
        level = taxonomy.education_level(required_education)
    else:
        level = taxonomy.education_level(description)

    # --- Certifications ------------------------------------------------------
    certifications: List[str] = []
    for line in lines:
        if re.search(r"\b(certified|certification|certificate|licensed|accredit)\w*\b", line, re.IGNORECASE):
            cleaned = re.sub(r"^\s*(?:[-*•▪●·])\s*", "", line).strip(" .,-")
            if 4 < len(cleaned) < 160:
                certifications.append(cleaned)
    certifications = _dedupe(certifications)[:10]

    return ParsedJob(
        title=title.strip()[:160] or "Untitled role",
        company=company.strip()[:120],
        description=description.strip(),
        required_skills=final_required,
        preferred_skills=final_preferred,
        min_experience_years=final_min,
        max_experience_years=final_max,
        required_education_level=level,
        education_label=taxonomy.DEGREE_DISPLAY.get(level, "Not specified"),
        certifications=certifications,
        responsibilities=extract_bullets(description, ("responsibilities", "what you will do", "the role", "duties", "your mission")),
        benefits=extract_bullets(description, ("benefits", "what we offer", "perks", "why join", "we offer")),
        detected_skills=detected,
        skills_by_category=grouped,
        is_remote=bool(re.search(r"\bremote\b|\bwork from home\b|\bwfh\b|\bdistributed\b", description, re.IGNORECASE)),
        seniority=detect_seniority(description, title),
    )


def build_requirements(job: ParsedJob, from_config: Optional[dict] = None) -> List[Requirement]:
    """
    Flatten a :class:`ParsedJob` into a weighted requirement list.

    ``from_config`` maps weight multipliers from the matching configuration.
    """
    from . import config

    requirements: List[Requirement] = []

    for skill in job.required_skills:
        requirements.append(
            Requirement(
                skill=skill,
                display=taxonomy.display_name(skill),
                category=taxonomy.category_of(skill),
                requirement_type="required",
                weight=config.REQUIRED_SKILL_MULTIPLIER,
            )
        )

    for skill in job.preferred_skills:
        requirements.append(
            Requirement(
                skill=skill,
                display=taxonomy.display_name(skill),
                category=taxonomy.category_of(skill),
                requirement_type="preferred",
                weight=config.PREFERRED_SKILL_MULTIPLIER,
            )
        )

    return requirements