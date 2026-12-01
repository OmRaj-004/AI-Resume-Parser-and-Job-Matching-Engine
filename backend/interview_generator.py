"""
Interview question generator.

Generates role-specific technical and behavioural questions from the job
requirements plus the candidate's documented experience.

Three deliberate properties:

1. **Grounded.** Technical questions are generated from skills the role
   actually requires - not generic question banks.
2. **Personalised.** Questions about a skill the candidate has already
   demonstrated are framed to probe depth; questions about a *gap* are framed
   honestly as "how would you approach this", which is a fair and common
   interview format.
3. **Explained.** Every question carries a ``why`` field stating why it is being
   asked, consistent with the rest of the project's explainability principle.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from . import skill_taxonomy as taxonomy
from .job_parser import ParsedJob
from .resume_parser import ParsedResume

# --------------------------------------------------------------------------
# Question frames, keyed by skill category.
# Each entry is (difficulty, template, follow_up_templates)
# --------------------------------------------------------------------------

TECHNICAL_FRAMES: Dict[str, List[Dict[str, Any]]] = {
    "Language": [
        {
            "difficulty": "mid",
            "template": "Walk me through a piece of {skill} you are proud of. What was the hardest part?",
            "follow_ups": [
                "What alternatives did you consider?",
                "How did you test it?",
            ],
        },
        {
            "difficulty": "hard",
            "template": "Where does {skill} become a bottleneck in a system you have worked on, and how did you address it?",
            "follow_ups": ["What did you measure?", "What would you do differently now?"],
        },
    ],
    "Backend": [
        {
            "difficulty": "mid",
            "template": "Describe an API you designed with {skill}. How did you decide on its boundaries?",
            "follow_ups": ["How did you handle versioning?", "What broke first in production?"],
        },
        {
            "difficulty": "hard",
            "template": "Your {skill} service is slow under load. Walk me through how you would diagnose and fix it.",
            "follow_ups": ["What metrics would you look at first?", "How would you prevent regression?"],
        },
    ],
    "Frontend": [
        {
            "difficulty": "mid",
            "template": "Describe a feature you built with {skill}. How did you keep it maintainable as it grew?",
            "follow_ups": ["How did you handle state?", "What did you do about accessibility?"],
        },
        {
            "difficulty": "hard",
            "template": "A {skill} page you own feels slow to users. How do you find out why, and what do you change?",
            "follow_ups": ["Which metrics guide you?", "How do you stop the problem returning?"],
        },
    ],
    "Database": [
        {
            "difficulty": "mid",
            "template": "Tell me about a schema or query problem you solved in {skill}.",
            "follow_ups": ["How did you find it?", "What index or plan change did you make?"],
        },
        {
            "difficulty": "hard",
            "template": "A critical query against {skill} has degraded in production. What do you do?",
            "follow_ups": ["How do you stay safe while fixing it?", "How do you stop it happening again?"],
        },
    ],
    "Cloud & DevOps": [
        {
            "difficulty": "mid",
            "template": "Describe a production system you have run on {skill}. What were you responsible for?",
            "follow_ups": ["How did you handle a failure?", "What monitoring did you set up?"],
        },
        {
            "difficulty": "hard",
            "template": "Something important in your {skill} environment has broken outside working hours. Walk me through your response.",
            "follow_ups": ["How do you decide between rolling back and fixing forward?", "Who do you tell, and when?"],
        },
    ],
    "Data & ML": [
        {
            "difficulty": "mid",
            "template": "Describe a project where you used {skill}. How did you decide it was successful?",
            "follow_ups": ["What was your evaluation approach?", "What would you try next?"],
        },
        {
            "difficulty": "hard",
            "template": "A {skill} model works well offline but degrades in production. How do you investigate?",
            "follow_ups": ["How do you detect drift?", "Who owns the fix?"],
        },
    ],
    "Testing": [
        {
            "difficulty": "mid",
            "template": "How do you decide what to test in a codebase using {skill}?",
            "follow_ups": ["Where do you draw the line?", "What has testing caught for you?"],
        },
    ],
    "Mobile": [
        {
            "difficulty": "mid",
            "template": "Describe an app you shipped with {skill}. What platform-specific problem did you hit?",
            "follow_ups": ["How did you test across devices?", "What would you improve?"],
        },
    ],
    "Practice": [
        {
            "difficulty": "mid",
            "template": "Tell me about a time {skill} changed the outcome of a project.",
            "follow_ups": ["What was the alternative?", "How did you measure success?"],
        },
    ],
}

DEFAULT_FRAMES: List[Dict[str, Any]] = [
    {
        "difficulty": "mid",
        "template": "How much experience do you have with {skill}, and in what context?",
        "follow_ups": ["What was your specific contribution?", "What would you do differently now?"],
    },
    {
        "difficulty": "hard",
        "template": "Tell me about a difficult problem you solved involving {skill}.",
        "follow_ups": ["What constraints did you work under?", "Who else was involved?"],
    },
]

# --------------------------------------------------------------------------
# Behavioural themes, keyed by a trigger in the job description
# --------------------------------------------------------------------------

BEHAVIOURAL_THEMES: List[Dict[str, Any]] = [
    {
        "theme": "Ownership",
        "trigger": r"\bown|ownership|autonom|drive\b",
        "question": "Tell me about a piece of work you owned end to end. What was your call, and what happened?",
        "why": "Tests whether they act without supervision rather than waiting to be told.",
    },
    {
        "theme": "Mentoring",
        "trigger": r"\bmentor|coach|junior|lead a team|line manage\b",
        "question": "Describe someone you helped grow technically. How did you know your approach worked?",
        "why": "The role involves mentoring, so this probes whether they can develop others.",
    },
    {
        "theme": "Incident response",
        "trigger": r"\bincident|outage|on-?call|production issue|reliability\b",
        "question": "Recall a production incident you were involved in. What was your role in resolving it?",
        "why": "Probes calm, structured behaviour under pressure rather than blame avoidance.",
    },
    {
        "theme": "Collaboration",
        "trigger": r"\bcross[- ]functional|collaborat|partner|stakeholder|communicat\b",
        "question": "Describe a disagreement with a colleague on technical direction. How was it resolved?",
        "why": "Most senior roles involve disagreement; this shows how they handle it.",
    },
    {
        "theme": "Ambiguity",
        "trigger": r"\bambigu|novel|zero to one|0 to 1|unclear\b",
        "question": "Tell me about starting something with no existing plan. How did you decide what to build?",
        "why": "Tests whether they are comfortable without a specification.",
    },
    {
        "theme": "Learning speed",
        "trigger": r"\blearn|adap|new technolog|self[- ]taught\b",
        "question": "Tell me about a technology you had to learn quickly for a project. How did you approach it?",
        "why": "Probes learning approach rather than raw existing skill.",
    },
    {
        "theme": "Quality and testing",
        "trigger": r"\btest|qualit|reliab|review\b",
        "question": "Describe a bug that escaped to production despite testing. What did you change afterwards?",
        "why": "Shows whether they treat misses as process problems rather than blame.",
    },
    {
        "theme": "Communication",
        "trigger": r"\bdocument|write|present|explain\b",
        "question": "Describe a complex technical decision you had to explain to a non-technical audience.",
        "why": "Tests the ability to make technical work legible to others.",
    },
]

#: Asked when the candidate clearly lacks a required skill.
GAP_TEMPLATE = (
    "This role uses {skill}, which your resume does not cover. "
    "How would you get up to speed, and what would you want to understand first?"
)

#: Asked when the candidate has demonstrated a required skill.
STRENGTH_TEMPLATE = (
    "Your background shows hands-on {skill}. What is the most advanced thing "
    "you have done with it, and what are its limits?"
)


def _frames_for(category: str) -> List[Dict[str, Any]]:
    return TECHNICAL_FRAMES.get(category, DEFAULT_FRAMES)


def _question(
    kind: str,
    text: str,
    why: str,
    difficulty: str = "mid",
    skill: str = "",
    follow_ups: Optional[List[str]] = None,
    focus: str = "",
) -> Dict[str, Any]:
    return {
        "kind": kind,
        "question": text,
        "why": why,
        "difficulty": difficulty,
        "skill": skill,
        "follow_ups": follow_ups or [],
        "focus": focus,
    }


def _technical_questions(
    resume: ParsedResume,
    job: ParsedJob,
    per_skill: int = 1,
) -> List[Dict[str, Any]]:
    """One or more questions per required skill, framed by what the candidate has."""
    questions: List[Dict[str, Any]] = []
    resume_skills = set(resume.skills)

    # Required skills first: they carry the most weight in the role.
    targets: List[tuple] = [(skill, "required") for skill in job.required_skills]
    targets += [(skill, "preferred") for skill in job.preferred_skills]

    # Only the highest-priority required skills get a second depth question.
    deep_dive = set(job.required_skills[:3])

    for skill, requirement_type in targets:
        if requirement_type == "preferred":
            continue  # optional skills get at most a single strength question

        display = taxonomy.display_name(skill)
        category = taxonomy.category_of(skill)
        frames = _frames_for(category)
        has_skill = skill in resume_skills

        if has_skill:
            text = STRENGTH_TEMPLATE.format(skill=display)
            why = (
                f"The resume already evidences {display}, so this probes the depth "
                f"of that experience rather than whether it exists."
            )
            difficulty = "hard"
            focus = "strength"
        else:
            substitutes = taxonomy.related_skills(skill) & resume_skills
            if substitutes:
                adjacent = taxonomy.display_name(sorted(substitutes)[0])
                text = (
                    f"You have {adjacent} experience but not {display}. How do the two "
                    f"differ in practice?"
                )
                why = (
                    f"{display} is required and only {adjacent} was evidenced. This "
                    f"checks how transferable the existing experience really is."
                )
            else:
                text = GAP_TEMPLATE.format(skill=display)
                why = (
                    f"{display} is a required skill with no evidence in the resume. "
                    f"This is a fair way to assess learning approach."
                )
            difficulty = "mid"
            focus = "gap"

        questions.append(
            _question(
                kind="technical",
                text=text,
                why=why,
                difficulty=difficulty,
                skill=display,
                focus=focus,
            )
        )

        # Additional depth question for the most important skills.
        if per_skill > 1 and skill in deep_dive:
            frame = frames[0]
            questions.append(
                _question(
                    kind="technical",
                    text=frame["template"].format(skill=display),
                    why=f"Follows the depth question to explore {display} specifically.",
                    difficulty=frame["difficulty"],
                    skill=display,
                    follow_ups=frame.get("follow_ups", []),
                    focus="depth",
                )
            )

    return questions


def _behavioural_questions(job: ParsedJob, limit: int = 5) -> List[Dict[str, Any]]:
    """Themes triggered by the actual job description."""
    text = f"{job.description} {' '.join(job.responsibilities)}".lower()

    questions: List[Dict[str, Any]] = []
    for theme in BEHAVIOURAL_THEMES:
        if len(questions) >= limit:
            break
        if re.search(theme["trigger"], text):
            questions.append(
                _question(
                    kind="behavioural",
                    text=theme["question"],
                    why=f"{theme['why']} This theme was triggered by the job description.",
                    difficulty="mid",
                    focus=theme["theme"].lower(),
                )
            )

    if not questions:
        # No trigger matched: still ask the universal questions.
        for theme in BEHAVIOURAL_THEMES[:3]:
            questions.append(
                _question(
                    kind="behavioural",
                    text=theme["question"],
                    why=f"{theme['why']} Included as a baseline because the job "
                    f"description did not highlight this theme.",
                    difficulty="mid",
                    focus=theme["theme"].lower(),
                )
            )

    return questions


def _candidate_specific_questions(resume: ParsedResume, job: ParsedJob, limit: int = 3) -> List[Dict[str, Any]]:
    """Questions anchored in what this person has actually done."""
    questions: List[Dict[str, Any]] = []

    for entry in resume.experience[:limit]:
        if not entry.title:
            continue
        company = entry.company or "their company"
        questions.append(
            _question(
                kind="candidate-specific",
                text=(
                    f"You worked as {entry.title} at {company}. What was the most "
                    f"significant thing you delivered there?"
                ),
                why=(
                    f"{entry.title} at {company} is the most relevant role on this "
                    f"resume for a '{job.title}' posting."
                ),
                difficulty="mid",
                focus="most relevant role",
            )
        )

    return questions


def generate_questions(
    resume: ParsedResume,
    job: ParsedJob,
    per_skill: int = 1,
    behavioural_limit: int = 5,
    include_candidate_specific: bool = True,
) -> Dict[str, Any]:
    """
    Build a full interview guide for one candidate against one role.

    Returns a plain dictionary with the questions grouped by kind, plus a
    suggested order.
    """
    technical = _technical_questions(resume, job, per_skill=per_skill)
    behavioural = _behavioural_questions(job, limit=behavioural_limit)
    specific = (
        _candidate_specific_questions(resume, job) if include_candidate_specific else []
    )

    # Situational: questions grounded in this specific posting.
    situational = _situational_questions(resume, job)

    total = len(technical) + len(behavioural) + len(specific) + len(situational)

    return {
        "summary": _summary(job, resume, technical, behavioural, specific, situational),
        "total_questions": total,
        "estimated_minutes": total * 5,
        "groups": [
            {
                "kind": "technical",
                "title": "Technical and skills",
                "description": "Derived from the skills this role requires, framed by what the candidate has and has not demonstrated.",
                "questions": technical,
            },
            {
                "kind": "behavioural",
                "title": "Behavioural",
                "description": "Themes triggered by the job description.",
                "questions": behavioural,
            },
            {
                "kind": "situational",
                "title": "Situational",
                "description": "Questions tied to this specific posting.",
                "questions": situational,
            },
            {
                "kind": "candidate-specific",
                "title": "Based on their experience",
                "description": "Anchored in roles on this resume.",
                "questions": specific,
            },
        ],
        "coverage": _coverage(job, technical),
        "focus_areas": _focus_areas(resume, job),
        "role": {"title": job.title, "company": job.company, "seniority": job.seniority},
        "candidate": {"name": resume.name or "Candidate"},
    }


def _situational_questions(resume: ParsedResume, job: ParsedJob, limit: int = 3) -> List[Dict[str, Any]]:
    """Questions about this posting's real constraints."""
    questions: List[Dict[str, Any]] = []

    required_minutes = job.min_experience_years
    if required_minutes:
        candidate_years = resume.total_experience_years
        if candidate_years < required_minutes:
            shortfall = required_minutes - candidate_years
            questions.append(
                _question(
                    kind="situational",
                    text=(
                        f"This role asks for {required_minutes:g} years and your "
                        f"resume shows about {candidate_years:g}. How would you make "
                        f"up the {shortfall:g} year difference, and what have you "
                        f"done that is equivalent?"
                    ),
                    why=(
                        f"The posting requires {required_minutes:g} years; the "
                        f"resume evidences {candidate_years:g}. This is a fair way "
                        f"to open that conversation."
                    ),
                    difficulty="hard",
                    focus="experience gap",
                )
            )

    if job.seniority and job.seniority.lower() in ("senior", "lead", "staff", "principal"):
        questions.append(
            _question(
                kind="situational",
                text=(
                    f"This is a {job.seniority} role. Describe a time your technical "
                    f"judgement differed from a more senior colleague's, and how it "
                    f"was resolved."
                ),
                why=(
                    f"The role is levelled at {job.seniority}, where influencing "
                    f"without authority matters as much as technical skill."
                ),
                difficulty="hard",
                focus="seniority",
            )
        )

    missing = [
        taxonomy.display_name(skill)
        for skill in job.required_skills
        if skill not in set(resume.skills)
    ][:limit]
    if len(missing) >= 2:
        questions.append(
            _question(
                kind="situational",
                text=(
                    f"This role expects {', '.join(missing)}, which your resume does "
                    f"not cover. If we hired you, how would you close those gaps in "
                    f"your first month?"
                ),
                why=(
                    f"{len(missing)} required skills are unevidenced. Asking for a "
                    f"plan is fairer than rejecting on keywords alone."
                ),
                difficulty="mid",
                focus="skill gaps",
            )
        )

    return questions


def _coverage(job: ParsedJob, technical: List[Dict[str, Any]]) -> Dict[str, Any]:
    """How much of the requirement set the question set actually covers."""
    required_display = [taxonomy.display_name(skill) for skill in job.required_skills]
    # Questions carry display names, so compare in the same space.
    asked = {question["skill"] for question in technical if question["skill"]}

    covered = [name for name in required_display if name in asked]
    uncovered = [name for name in required_display if name not in asked]

    return {
        "required_skills": len(required_display),
        "skills_with_questions": len(covered),
        "coverage_rate": round(len(covered) / len(required_display), 3)
        if required_display
        else 1.0,
        "covered_skills": covered,
        "uncovered_skills": uncovered,
    }


def _focus_areas(resume: ParsedResume, job: ParsedJob) -> Dict[str, List[str]]:
    """Where the interviewer should spend time, and what to de-prioritise."""
    resume_skills = set(resume.skills)

    strong = [
        taxonomy.display_name(skill)
        for skill in job.required_skills
        if skill in resume_skills
    ]
    weak = [
        taxonomy.display_name(skill)
        for skill in job.required_skills
        if skill not in resume_skills
    ]

    focus: Dict[str, List[str]] = {
        "probe_deeply": strong,
        "verify_gaps": weak,
    }

    if job.min_experience_years and resume.total_experience_years < job.min_experience_years:
        focus["clarify_experience"] = [
            f"Resume shows ~{resume.total_experience_years:g} years against a "
            f"{job.min_experience_years:g}-year requirement."
        ]

    return focus


def _summary(
    job: ParsedJob,
    resume: ParsedResume,
    technical: List[Dict[str, Any]],
    behavioural: List[Dict[str, Any]],
    specific: List[Dict[str, Any]],
    situational: List[Dict[str, Any]],
) -> str:
    gap_count = sum(1 for question in technical if question["focus"] == "gap")
    strength_count = sum(1 for question in technical if question["focus"] == "strength")

    parts = [
        f"{len(technical) + len(behavioural) + len(situational) + len(specific)} "
        f"questions generated for '{job.title}'."
    ]
    if gap_count or strength_count:
        parts.append(
            f"{strength_count} question(s) probe existing {job.title.lower()} skills; "
            f"{gap_count} address unevidenced requirements."
        )
    return " ".join(parts)