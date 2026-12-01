"""
Skill taxonomy: canonicalisation, categorisation and related-skill graph.

This module is pure data + small helpers. It has no dependency on the web
layer or on any ML library, which keeps skill matching deterministic and
testable.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Dict, Iterable, List, Set

# --------------------------------------------------------------------------
# Canonical skills
# --------------------------------------------------------------------------
# Keys are the canonical (normalised) form. Values are the display form plus
# the category used for dashboard grouping.

Category = str

SKILL_DEFINITIONS: Dict[str, dict] = {
    # --- Programming languages ------------------------------------------------
    "python": {"display": "Python", "category": "Language"},
    "javascript": {"display": "JavaScript", "category": "Language"},
    "typescript": {"display": "TypeScript", "category": "Language"},
    "java": {"display": "Java", "category": "Language"},
    "c++": {"display": "C++", "category": "Language"},
    "c#": {"display": "C#", "category": "Language"},
    "go": {"display": "Go", "category": "Language"},
    "rust": {"display": "Rust", "category": "Language"},
    "ruby": {"display": "Ruby", "category": "Language"},
    "php": {"display": "PHP", "category": "Language"},
    "kotlin": {"display": "Kotlin", "category": "Language"},
    "swift": {"display": "Swift", "category": "Language"},
    "r": {"display": "R", "category": "Language"},
    "scala": {"display": "Scala", "category": "Language"},
    "sql": {"display": "SQL", "category": "Language"},
    "bash": {"display": "Bash / Shell", "category": "Language"},
    "matlab": {"display": "MATLAB", "category": "Language"},
    "perl": {"display": "Perl", "category": "Language"},

    # --- Frontend -------------------------------------------------------------
    "react": {"display": "React", "category": "Frontend"},
    "vue.js": {"display": "Vue.js", "category": "Frontend"},
    "angular": {"display": "Angular", "category": "Frontend"},
    "next.js": {"display": "Next.js", "category": "Frontend"},
    "svelte": {"display": "Svelte", "category": "Frontend"},
    "html": {"display": "HTML", "category": "Frontend"},
    "css": {"display": "CSS", "category": "Frontend"},
    "sass": {"display": "Sass / SCSS", "category": "Frontend"},
    "tailwind css": {"display": "Tailwind CSS", "category": "Frontend"},
    "redux": {"display": "Redux", "category": "Frontend"},
    "webpack": {"display": "Webpack", "category": "Frontend"},
    "vite": {"display": "Vite", "category": "Frontend"},

    # --- Backend --------------------------------------------------------------
    "node.js": {"display": "Node.js", "category": "Backend"},
    "express": {"display": "Express.js", "category": "Backend"},
    "nestjs": {"display": "NestJS", "category": "Backend"},
    "django": {"display": "Django", "category": "Backend"},
    "flask": {"display": "Flask", "category": "Backend"},
    "fastapi": {"display": "FastAPI", "category": "Backend"},
    "spring": {"display": "Spring Boot", "category": "Backend"},
    ".net": {"display": ".NET", "category": "Backend"},
    "rails": {"display": "Ruby on Rails", "category": "Backend"},
    "laravel": {"display": "Laravel", "category": "Backend"},
    "graphql": {"display": "GraphQL", "category": "Backend"},
    "rest api": {"display": "REST API", "category": "Backend"},
    "microservices": {"display": "Microservices", "category": "Backend"},

    # --- Databases ------------------------------------------------------------
    "postgresql": {"display": "PostgreSQL", "category": "Database"},
    "mysql": {"display": "MySQL", "category": "Database"},
    "mongodb": {"display": "MongoDB", "category": "Database"},
    "redis": {"display": "Redis", "category": "Database"},
    "sqlite": {"display": "SQLite", "category": "Database"},
    "elasticsearch": {"display": "Elasticsearch", "category": "Database"},
    "dynamodb": {"display": "DynamoDB", "category": "Database"},
    "oracle": {"display": "Oracle DB", "category": "Database"},
    "snowflake": {"display": "Snowflake", "category": "Database"},
    "bigquery": {"display": "BigQuery", "category": "Database"},

    # --- Cloud & DevOps -------------------------------------------------------
    "aws": {"display": "AWS", "category": "Cloud & DevOps"},
    "azure": {"display": "Azure", "category": "Cloud & DevOps"},
    "gcp": {"display": "Google Cloud", "category": "Cloud & DevOps"},
    "docker": {"display": "Docker", "category": "Cloud & DevOps"},
    "kubernetes": {"display": "Kubernetes", "category": "Cloud & DevOps"},
    "terraform": {"display": "Terraform", "category": "Cloud & DevOps"},
    "ansible": {"display": "Ansible", "category": "Cloud & DevOps"},
    "jenkins": {"display": "Jenkins", "category": "Cloud & DevOps"},
    "ci/cd": {"display": "CI/CD", "category": "Cloud & DevOps"},
    "github actions": {"display": "GitHub Actions", "category": "Cloud & DevOps"},
    "linux": {"display": "Linux", "category": "Cloud & DevOps"},
    "nginx": {"display": "Nginx", "category": "Cloud & DevOps"},
    "serverless": {"display": "Serverless", "category": "Cloud & DevOps"},
    "prometheus": {"display": "Prometheus", "category": "Cloud & DevOps"},
    "grafana": {"display": "Grafana", "category": "Cloud & DevOps"},

    # --- Data & ML ------------------------------------------------------------
    "machine learning": {"display": "Machine Learning", "category": "Data & ML"},
    "deep learning": {"display": "Deep Learning", "category": "Data & ML"},
    "nlp": {"display": "Natural Language Processing", "category": "Data & ML"},
    "computer vision": {"display": "Computer Vision", "category": "Data & ML"},
    "tensorflow": {"display": "TensorFlow", "category": "Data & ML"},
    "pytorch": {"display": "PyTorch", "category": "Data & ML"},
    "scikit-learn": {"display": "scikit-learn", "category": "Data & ML"},
    "pandas": {"display": "pandas", "category": "Data & ML"},
    "numpy": {"display": "NumPy", "category": "Data & ML"},
    "spacy": {"display": "spaCy", "category": "Data & ML"},
    "transformers": {"display": "Transformers", "category": "Data & ML"},
    "llm": {"display": "LLMs", "category": "Data & ML"},
    "rag": {"display": "RAG", "category": "Data & ML"},
    "vector search": {"display": "Vector Search", "category": "Data & ML"},
    "opencv": {"display": "OpenCV", "category": "Data & ML"},
    "data analysis": {"display": "Data Analysis", "category": "Data & ML"},
    "data engineering": {"display": "Data Engineering", "category": "Data & ML"},
    "spark": {"display": "Apache Spark", "category": "Data & ML"},
    "airflow": {"display": "Apache Airflow", "category": "Data & ML"},
    "kafka": {"display": "Kafka", "category": "Data & ML"},
    "prompt engineering": {"display": "Prompt Engineering", "category": "Data & ML"},
    "embeddings": {"display": "Embeddings", "category": "Data & ML"},
    "power bi": {"display": "Power BI", "category": "Data & ML"},
    "tableau": {"display": "Tableau", "category": "Data & ML"},
    "excel": {"display": "Excel", "category": "Data & ML"},

    # --- Mobile ---------------------------------------------------------------
    "android": {"display": "Android", "category": "Mobile"},
    "ios": {"display": "iOS", "category": "Mobile"},
    "react native": {"display": "React Native", "category": "Mobile"},
    "flutter": {"display": "Flutter", "category": "Mobile"},

    # --- Practices & soft skills ---------------------------------------------
    "agile": {"display": "Agile", "category": "Practice"},
    "scrum": {"display": "Scrum", "category": "Practice"},
    "kanban": {"display": "Kanban", "category": "Practice"},
    "tdd": {"display": "Test-Driven Development", "category": "Practice"},
    "git": {"display": "Git", "category": "Practice"},
    "code review": {"display": "Code Review", "category": "Practice"},
    "rest": {"display": "REST", "category": "Practice"},
    # GraphQL and microservices are defined once under Backend, above.
    "system design": {"display": "System Design", "category": "Practice"},
    "oop": {"display": "Object-Oriented Programming", "category": "Practice"},
    "debugging": {"display": "Debugging", "category": "Practice"},

    # --- Testing & tooling ----------------------------------------------------
    "jest": {"display": "Jest", "category": "Testing"},
    "pytest": {"display": "pytest", "category": "Testing"},
    "selenium": {"display": "Selenium", "category": "Testing"},
    "cypress": {"display": "Cypress", "category": "Testing"},
    "playwright": {"display": "Playwright", "category": "Testing"},
    "postman": {"display": "Postman", "category": "Testing"},
    "junit": {"display": "JUnit", "category": "Testing"},
}

# --------------------------------------------------------------------------
# Aliases
# --------------------------------------------------------------------------
# Common spellings / abbreviations mapped onto canonical keys.

SKILL_ALIASES: Dict[str, str] = {
    "py": "python",
    "python3": "python",
    "js": "javascript",
    "ecmascript": "javascript",
    "ts": "typescript",
    "node": "node.js",
    "nodejs": "node.js",
    "golang": "go",
    "c sharp": "c#",
    "csharp": "c#",
    "cplusplus": "c++",
    "cpp": "c++",
    "dotnet": ".net",
    "asp.net": ".net",
    "reactjs": "react",
    "react.js": "react",
    "vue": "vue.js",
    "vuejs": "vue.js",
    "nextjs": "next.js",
    "node js": "node.js",
    "expressjs": "express",
    "express.js": "express",
    "nest": "nestjs",
    "nest.js": "nestjs",
    "postgres": "postgresql",
    "psql": "postgresql",
    "mongo": "mongodb",
    "aws lambda": "serverless",
    "amazon web services": "aws",
    "google cloud platform": "gcp",
    "google cloud": "gcp",
    "microsoft azure": "azure",
    "k8s": "kubernetes",
    "github": "git",
    "github ci": "github actions",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "sk learn": "scikit-learn",
    "torch": "pytorch",
    "tf-idf": "nlp",
    "natural language processing": "nlp",
    "machine learning": "machine learning",
    "ml": "machine learning",
    "dl": "deep learning",
    "powerbi": "power bi",
    "plsql": "sql",
    "t-sql": "sql",
    "nosql": "mongodb",
    "css3": "css",
    "html5": "html",
    "sass/scss": "sass",
    "scss": "sass",
    "tailwindcss": "tailwind css",
    # Note: "tf" is intentionally not aliased - it is genuinely ambiguous
    # between TensorFlow and Terraform, so it is not auto-detected.
    "react-native": "react native",
    "rn": "react native",
    "junit5": "junit",
    "unit testing": "tdd",
    "test driven development": "tdd",
    "ci cd": "ci/cd",
    "continuous integration": "ci/cd",
    "continuous deployment": "ci/cd",
    "prompt engineering": "llm",
    "large language models": "llm",
    "embeddings": "vector search",
    "faiss": "vector search",
    "pinecone": "vector search",
    "langchain": "llm",
    "data analysis": "data analysis",
    "data analytics": "data analysis",
    "etl": "data engineering",
}

# --------------------------------------------------------------------------
# Related-skill graph
# --------------------------------------------------------------------------
# Transferable credit: having "postgres" partially covers "mysql" etc.

RELATED_SKILLS: Dict[str, Set[str]] = {
    "python": {"java", "scala", "go", "r", "matlab"},
    "javascript": {"typescript", "java", "php"},
    "typescript": {"javascript"},
    "java": {"kotlin", "scala", "c#", "python"},
    "c#": {"java", "c++"},
    "c++": {"c#", "rust", "go"},
    "go": {"rust", "python", "c++"},
    "rust": {"c++", "go"},
    "react": {"vue.js", "angular", "svelte", "next.js"},
    "vue.js": {"react", "angular", "svelte"},
    "angular": {"react", "vue.js"},
    "next.js": {"react", "node.js"},
    "node.js": {"express", "nestjs", "fastapi", "flask"},
    "express": {"node.js", "fastapi", "nestjs", "flask"},
    "nestjs": {"node.js", "express"},
    "fastapi": {"flask", "django", "express"},
    "flask": {"fastapi", "django"},
    "django": {"flask", "fastapi", "spring"},
    "spring": {"django", "node.js", ".net"},
    "postgresql": {"mysql", "oracle", "sqlite", "snowflake"},
    "mysql": {"postgresql", "oracle", "sqlite"},
    "mongodb": {"dynamodb"},
    "redis": {"elasticsearch"},
    "elasticsearch": {"redis", "vector search"},
    "aws": {"azure", "gcp", "terraform"},
    "azure": {"aws", "gcp"},
    "gcp": {"aws", "azure"},
    # Docker is a prerequisite for Kubernetes rather than a substitute, so the
    # two are deliberately not linked: knowing Docker does not evidence
    # Kubernetes orchestration ability.
    "docker": {"ci/cd"},
    "kubernetes": {"system design", "microservices"},
    "terraform": {"ansible", "aws"},
    "ci/cd": {"jenkins", "github actions", "docker"},
    "machine learning": {"deep learning", "data analysis", "scikit-learn", "pytorch", "tensorflow"},
    "deep learning": {"machine learning", "pytorch", "tensorflow", "computer vision"},
    "nlp": {"llm", "transformers", "rag", "vector search", "spacy"},
    "llm": {"nlp", "rag", "transformers", "prompt engineering"},
    "rag": {"llm", "vector search", "nlp", "embeddings"},
    "vector search": {"rag", "elasticsearch", "nlp"},
    "pytorch": {"tensorflow", "deep learning", "scikit-learn"},
    "tensorflow": {"pytorch", "deep learning", "scikit-learn"},
    "scikit-learn": {"pandas", "numpy", "machine learning", "data analysis"},
    "pandas": {"numpy", "scikit-learn", "data analysis", "data engineering"},
    "numpy": {"pandas", "scikit-learn"},
    "data analysis": {"data engineering", "tableau", "power bi", "excel", "machine learning"},
    "data engineering": {"data analysis", "spark", "sql", "airflow"},
    "power bi": {"tableau", "excel", "data analysis"},
    "tableau": {"power bi", "excel", "data analysis"},
    "excel": {"power bi", "tableau", "data analysis"},
    "android": {"kotlin", "java", "react native"},
    "ios": {"swift", "react native", "flutter"},
    "react native": {"android", "ios", "flutter", "react"},
    "flutter": {"react native", "android", "ios"},
    "agile": {"scrum", "kanban"},
    "scrum": {"agile", "kanban"},
    "kanban": {"agile", "scrum"},
    "tdd": {"pytest", "jest", "code review"},
    "git": {"ci/cd", "code review", "github actions"},
    "system design": {"microservices", "rest api"},
    "microservices": {"system design", "rest api"},
    "rest api": {"graphql", "microservices", "system design"},
    "graphql": {"rest api"},
    "jest": {"pytest", "tdd"},
    "pytest": {"jest", "tdd", "python"},
    "selenium": {"cypress", "playwright", "tdd"},
    "cypress": {"selenium", "playwright"},
    "playwright": {"selenium", "cypress"},
}

# NOTE ON SEMANTICS
# RELATED_SKILLS[target] lists the skills that may *substitute* for target.
# Pairs are written symmetrically (react <-> vue.js), so lookup is a plain
# direct read. There is deliberately no reverse index: inferring "X covers Y"
# from "Y lists X" would turn a mention like system design -> kubernetes into a
# claim that Kubernetes evidences system design (and vice versa), which is far
# too permissive.

# --------------------------------------------------------------------------
# Education levels
# --------------------------------------------------------------------------

EDUCATION_LEVELS: Dict[str, int] = {
    "high school": 1,
    "secondary": 1,
    "diploma": 1,
    "associate": 2,
    "bachelor": 3,
    "b.sc": 3,
    "b.s": 3,
    "bs": 3,
    "undergraduate": 3,
    "master": 4,
    "m.sc": 4,
    "m.s": 4,
    "ms": 4,
    "mba": 4,
    "postgraduate": 4,
    "phd": 5,
    "doctorate": 5,
}

DEGREE_DISPLAY = {
    1: "High School",
    2: "Associate",
    3: "Bachelor's",
    4: "Master's",
    5: "Doctorate",
}


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def normalize(text: str) -> str:
    """Lowercase, collapse whitespace and strip surrounding punctuation."""
    if not text:
        return ""
    text = text.lower().strip()
    text = re.sub(r"[\u2018\u2019]", "'", text)
    text = re.sub(r"[\u201c\u201d]", '"', text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" \t\r\n.,;:!?()[]{}\"'`")


@lru_cache(maxsize=1)
def _alias_lookup() -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    for canonical in SKILL_DEFINITIONS:
        lookup[canonical] = canonical
    for alias, canonical in SKILL_ALIASES.items():
        if canonical in SKILL_DEFINITIONS:
            lookup.setdefault(normalize(alias), canonical)
    return lookup


def canonicalize(raw: str) -> str | None:
    """Map a free-text skill mention to its canonical key, or ``None``."""
    candidate = normalize(raw)
    if not candidate:
        return None
    lookup = _alias_lookup()
    if candidate in lookup:
        return lookup[candidate]
    # Strip surrounding noise such as trailing punctuation or "experience in".
    cleaned = candidate.strip(" .+-/*")
    if cleaned in lookup:
        return lookup[cleaned]
    return None


def display_name(canonical: str) -> str:
    entry = SKILL_DEFINITIONS.get(canonical)
    return entry["display"] if entry else canonical.title()


def category_of(canonical: str) -> str:
    entry = SKILL_DEFINITIONS.get(canonical)
    return entry["category"] if entry else "Other"


def related_skills(canonical: str) -> Set[str]:
    """
    Canonical skills that partially satisfy ``canonical``.

    Direct lookup only: ``RELATED_SKILLS[target]`` is an explicit list of
    acceptable substitutes, so a missing entry means "no honest substitute".
    """
    return set(RELATED_SKILLS.get(canonical, set())) - {canonical}


def all_skills_by_category() -> Dict[str, List[str]]:
    grouped: Dict[str, List[str]] = {}
    for canonical in SKILL_DEFINITIONS:
        grouped.setdefault(category_of(canonical), []).append(display_name(canonical))
    for values in grouped.values():
        values.sort()
    return grouped


def extract_skills(text: str) -> List[str]:
    """
    Find every known skill mentioned in ``text``.

    Matching is done on word boundaries so ``"go"`` does not fire inside
    ``"google"`` and ``"r"`` does not fire inside ``"for"``.
    """
    if not text:
        return []

    normalized = normalize(text)
    found: Set[str] = set()

    for alias, canonical in _alias_lookup().items():
        if not alias or len(alias) < 1:
            continue
        # Build a boundary-tolerant pattern. Multi-word and symbol-bearing
        # aliases are escaped; simple words use \b.
        pattern = _alias_pattern(alias)
        if re.search(pattern, normalized):
            found.add(canonical)

    return sorted(found)


_ALIAS_PATTERN_CACHE: Dict[str, str] = {}


def _alias_pattern(alias: str) -> str:
    cached = _ALIAS_PATTERN_CACHE.get(alias)
    if cached is not None:
        return cached

    # Escape, then allow flexible whitespace between words.
    escaped = re.escape(alias).replace(r"\ ", r"\s+")
    # If the alias starts/ends with a word char, anchor with \b so short tokens
    # like "go", "r", "ml" do not match inside longer words.
    prefix = r"\b" if alias[:1].isalnum() else ""
    suffix = r"\b" if alias[-1:].isalnum() else ""
    pattern = f"{prefix}{escaped}{suffix}"

    _ALIAS_PATTERN_CACHE[alias] = pattern
    return pattern


def education_level(text: str) -> int:
    """Return a numeric degree level (0-5) mentioned in ``text``."""
    if not text:
        return 0
    normalized = normalize(text)
    best = 0
    for token, level in EDUCATION_LEVELS.items():
        if re.search(_alias_pattern(token), normalized):
            best = max(best, level)
    return best


def find_related(source: Iterable[str], target: str) -> Set[str]:
    """Which of ``source`` are related to ``target``."""
    return {skill for skill in source if target in related_skills(skill)}
