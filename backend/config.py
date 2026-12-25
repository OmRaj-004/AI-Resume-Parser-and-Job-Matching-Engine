"""
Central configuration for the AI Resume Parser & Job Matching Engine.

All tunable values live here so the matching engine stays independent of the
web interface and can be embedded in other contexts (CLI, workers, notebooks).
"""

from __future__ import annotations

import os
from pathlib import Path

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

try:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env", override=False)
except ImportError:
    pass

DATA_DIR = Path(os.getenv("ARM_DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DATABASE_URL = os.getenv("ARM_DATABASE_URL", f"sqlite:///{(DATA_DIR / 'resumes.db').as_posix()}")

for _directory in (DATA_DIR, UPLOAD_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------
# NLP models
# --------------------------------------------------------------------------

#: spaCy pipeline. ``en_core_web_sm`` is the smallest English model.
SPACY_MODEL = os.getenv("ARM_SPACY_MODEL", "en_core_web_sm")

#: Sentence Transformers model used for semantic similarity.
EMBEDDING_MODEL = os.getenv("ARM_EMBEDDING_MODEL", "all-MiniLM-L6-v2")

#: Similarity at or above this counts as a "strong semantic match".
#: Thresholds are backend-specific: embedding cosines for related professional
#: text sit higher than TF-IDF cosines for the same pair of documents, so a
#: single band would starve the TF-IDF fallback of any credit.
SEMANTIC_STRONG_THRESHOLD = 0.72
SEMANTIC_WEAK_THRESHOLD = 0.45

SEMANTIC_STRONG_THRESHOLD_TFIDF = 0.42
SEMANTIC_WEAK_THRESHOLD_TFIDF = 0.18

#: Bands per backend name, resolved by :func:`semantic.thresholds_for`.
SEMANTIC_BANDS = {
    "sentence-transformers": (SEMANTIC_WEAK_THRESHOLD, SEMANTIC_STRONG_THRESHOLD),
    "tf-idf": (SEMANTIC_WEAK_THRESHOLD_TFIDF, SEMANTIC_STRONG_THRESHOLD_TFIDF),
}

#: Models are loaded lazily so the API starts instantly even without them.
LAZY_MODEL_LOADING = os.getenv("ARM_LAZY_LOADING", "1") == "1"

# --------------------------------------------------------------------------
# Score weights
# --------------------------------------------------------------------------
# Weights must sum to 1.0. ``matching_engine`` validates this at import time.

WEIGHT_SKILLS = 0.40
WEIGHT_EXPERIENCE = 0.20
WEIGHT_SEMANTIC = 0.20
WEIGHT_EDUCATION = 0.10
WEIGHT_CERTIFICATIONS = 0.10

SCORE_WEIGHTS = {
    "skills": WEIGHT_SKILLS,
    "experience": WEIGHT_EXPERIENCE,
    "semantic": WEIGHT_SEMANTIC,
    "education": WEIGHT_EDUCATION,
    "certifications": WEIGHT_CERTIFICATIONS,
}

#: A required skill the candidate does not have costs at most this much.
SKILL_MISS_PENALTY_CAP = 1.0

#: Relative importance applied to "preferred" vs "required" skills.
REQUIRED_SKILL_MULTIPLIER = 1.0
PREFERRED_SKILL_MULTIPLIER = 0.5

#: Related-skill credit awarded when an exact skill is absent but a closely
#: related skill is present (e.g. "React" vs "Vue.js").
RELATED_SKILL_CREDIT = 0.5

# --------------------------------------------------------------------------
# Upload limits
# --------------------------------------------------------------------------

MAX_UPLOAD_BYTES = int(os.getenv("ARM_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))  # 10 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------

API_PREFIX = "/api"
APP_HOST = os.getenv("ARM_HOST", "127.0.0.1")
APP_PORT = int(os.getenv("ARM_PORT", "80"))
APP_PUBLIC_URL = os.getenv("ARM_PUBLIC_URL", "http://ai-resume-parser.jme")
CORS_ORIGINS = os.getenv(
    "ARM_CORS_ORIGINS",
    "http://ai-resume-parser.jme,http://localhost,http://127.0.0.1,http://localhost:8000,http://127.0.0.1:8000,http://localhost:5500,http://127.0.0.1:5500",
).split(",")

#: Bulk ranking limits.
MAX_BATCH_RESUMES = int(os.getenv("ARM_MAX_BATCH_RESUMES", "50"))

#: Minimum characters before semantic scoring is considered meaningful.
MIN_TEXT_FOR_SEMANTICS = 120

# --------------------------------------------------------------------------
# Admin authentication
# --------------------------------------------------------------------------
# The admin dashboard is always protected. The public matching API can also be
# locked down with ARM_REQUIRE_AUTH=1.

#: Administrator login name.
ADMIN_ID = os.getenv("ARM_ADMIN_ID", "admin")

#: Either set a PBKDF2 hash (preferred) or a plaintext password (dev only).
#: Generate a hash with:  python -m backend.auth
ADMIN_PASSWORD_HASH = os.getenv("ARM_ADMIN_PASSWORD_HASH", "")
ADMIN_PASSWORD = os.getenv("ARM_ADMIN_PASSWORD", "Admin@123")

#: PBKDF2 parameters.
PBKDF2_ITERATIONS = int(os.getenv("ARM_PBKDF2_ITERATIONS", "260000"))

#: Session lifetime and cookie name.
ADMIN_SESSION_TTL_MINUTES = int(os.getenv("ARM_ADMIN_SESSION_TTL", "480"))  # 8 hours
ADMIN_COOKIE_NAME = "arm_admin_session"
ADMIN_COOKIE_SECURE = os.getenv("ARM_ADMIN_COOKIE_SECURE", "0") == "1"

#: Brute-force protection: attempts allowed per client before a temporary lock.
LOGIN_MAX_ATTEMPTS = int(os.getenv("ARM_ADMIN_MAX_ATTEMPTS", "5"))
LOGIN_LOCKOUT_SECONDS = int(os.getenv("ARM_ADMIN_LOCKOUT_SECONDS", "300"))

#: Set to "1" to also require a session for the public /api endpoints.
REQUIRE_AUTH_FOR_API = os.getenv("ARM_REQUIRE_AUTH", "0") == "1"

#: Set to "1" only when running behind a trusted reverse proxy that sets X-Forwarded-For.
TRUST_PROXY_HEADERS = os.getenv("ARM_TRUST_PROXY", "0") == "1"

#: Uses the shipped default password, which is flagged as a warning at startup.
USING_DEFAULT_ADMIN_PASSWORD = (
    not ADMIN_PASSWORD_HASH and ADMIN_PASSWORD == "Admin@123"
)