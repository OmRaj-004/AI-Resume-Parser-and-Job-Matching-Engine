# AI Resume Parser & Job Matching Engine

Upload a resume and a job description. Get an **explainable** compatibility score:
what matched, what is missing, what evidence supports each judgement, and where the
candidate falls in a ranked shortlist.

Built with a **Vanilla JavaScript frontend** (no React, no framework, no build step)
and a **Python + FastAPI backend** using spaCy and Sentence Transformers. Everything
runs locally without external API keys or cloud services.

---

## Table of contents

- [Features](#features)
- [Tech stack](#tech-stack)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [How the score is calculated](#how-the-score-is-calculated)
- [Project structure](#project-structure)
- [API reference](#api-reference)
- [Configuration](#configuration)
- [Testing](#testing)
- [Docker](#docker)
- [Troubleshooting](#troubleshooting)
- [Future enhancements](#future-enhancements)

---

## Features

### Resume parsing
- PDF, DOCX and TXT ingestion (pypdf → pdfminer fallback; python-docx)
- Contact extraction: name, email, phone, location, LinkedIn/GitHub links
- Section detection: summary, skills, experience, education, certifications, projects
- Canonical skill extraction from a **130+ skill taxonomy** with alias handling
  (`k8s` → Kubernetes, `reactjs` → React, `postgres` → PostgreSQL)
- Employment history with date-range parsing and non-overlapping year calculation
- Education level detection (High School → Doctorate)
- Certification recognition
- spaCy NER for name detection, with a regex fallback

### Job description parsing
- Automatic detection of required skills, minimum experience, degree requirement
- Section-aware **required vs preferred** skill classification
  ("PREFERRED" heading + bullets, or inline "a plus" phrasing)
- Seniority detection (Intern → Executive), remote flag, company/title parsing
- Explicit form fields always override what is inferred from the text

### AI Insights

All five run locally. Free-form text comes from **templates and NLP rules**, so
every suggestion stays traceable to the candidate's own resume text and nothing
requires an API key.

**Skill gap analysis** — what is missing for a role, how much each gap costs, and
what to do next
- Gaps classified `critical` / `important` / `nice_to_have` by category and requirement type
- True score impact per gap, reconciling against the 40-point skills component
- Closest adjacent skill when one exists ("you have MySQL, they want PostgreSQL")
- **Weak evidence detection** — a skill listed but never demonstrated
- Concrete learning plan with a "done when" criterion per step
- Real learning resources (official docs, free courses) per skill

**Job recommendation engine** — every stored job ranked for one candidate
- Reuses the same scorer, so the number matches the per-job analysis exactly
- Plain-English "why" per recommendation, plus explicit blockers for poor fits
- **Highest-return investments**: which single skill unlocks the most roles

**AI resume improvement assistant** — prioritised, evidence-backed suggestions
- Contact completeness, section structure, length, date consistency
- **Quantification analysis** — the share of bullets carrying a metric
- Passive-language detection with before/after rewrites from the candidate's own text
- Boilerplate flagging ("hard-working team player")
- Keyword coverage against a target role

**AI interview question generator** — role-specific and personalised
- Technical questions derived from the role's actual requirements
- Framed by evidence: a depth question for skills the candidate has, a fair
  "how would you get up to speed" question for gaps
- Behavioural themes triggered by the job description
- Situational questions about *this* posting's real constraints
- Every question carries a `why`

**Semantic candidate search** — describe the person, not the keywords
- Ranks the stored pool by meaning, with a TF-IDF fallback when no model is installed
- Optional filters for required skills, experience and education
- Highlights which query terms matched as recognised skills

### Explainable matching
- Weighted five-component score
- **Per-requirement evidence**: every matched skill quotes the actual resume line
- **Transferable skill credit**: MySQL partially satisfies a PostgreSQL requirement
- Semantic similarity between the two full documents (embeddings, TF-IDF fallback)
- Plain-English strengths, gaps and recommended next steps
- Semantic sentence-pair evidence for the strongest alignments

### Candidate dashboard
- Ranked leaderboard with score bars and verdict badges
- Filter by skill, minimum experience, minimum score and pipeline stage
- Table **and** card views
- Score distribution histogram
- Pipeline stage tracking: Applied → Under Review → Interview → Offer / Rejected
- Click-through to the full explainable result for any candidate

### Bulk screening
- Score up to 50 resumes against one job in a single request
- Automatic ranking with deterministic tie-breaking

### Analytics
- Platform volumes, average score, top skills in the talent pool
- Pipeline funnel breakdown
- Live engine configuration showing which NLP backends actually loaded

---

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, Vanilla JavaScript (ES2020, no framework, no bundler) |
| Backend | Python 3.10+ (verified on 3.14), FastAPI, Uvicorn |
| NLP | spaCy (`en_core_web_sm`), Sentence Transformers (`all-MiniLM-L6-v2`) |
| Documents | pypdf, pdfminer.six, python-docx |
| Database | SQLAlchemy 2.x + PostgreSQL / SQLite (WAL mode) |
| Tests | pytest (223 tests) |
| Container | Docker, Docker Compose |

---

## Architecture

```mermaid
flowchart LR
    UI["Vanilla JS Frontend (/ and /admin)"] --> API["FastAPI App (backend/main.py)"]
    API --> Auth["Admin Session & Auth Middleware"]
    API --> Parsers["Resume & Job Parsers (pypdf, pdfminer, docx, spaCy)"]
    Parsers --> Engine["Matching & Insights Engines (Taxonomy + Embeddings / TF-IDF)"]
    Engine --> DB["SQLAlchemy ORM (SQLite WAL / PostgreSQL)"]
    API --> Uploads["Local Upload Store (UPLOAD_DIR)"]
```

---

## Quick start

### Prerequisites
- Python 3.10+ (3.12 recommended)

### 1. Install

```bash
# Create and activate a virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Download the spaCy English model
python -m spacy download en_core_web_sm
```

> **Optional — true semantic similarity.** Sentence Transformers adds ~2 GB
> (PyTorch). Without it the engine falls back to a built-in TF-IDF similarity
> and remains fully functional.
>
> ```bash
> pip install sentence-transformers
> ```
> Check which backend is active at `GET /api/health`.

### 2. Local custom domain (`http://ai-resume-parser.jme`)

Add this line to `C:\Windows\System32\drivers\etc\hosts` (as Administrator) or `/etc/hosts` (macOS/Linux):

```text
127.0.0.1 ai-resume-parser.jme
```

### 3. Run

```bash
python run.py
```

Or directly with Uvicorn:

```bash
python -m uvicorn backend.main:app --reload --port 80
```

### 4. Open

| | |
|---|---|
| **Application UI** | http://ai-resume-parser.jme |
| **Admin dashboard** | http://ai-resume-parser.jme/admin |
| **Interactive API docs** | http://ai-resume-parser.jme/api/docs |
| **Health check** | http://ai-resume-parser.jme/api/health |

### 4. Try it

Fastest path — click **"Load a demo resume & job description"** on the Analyze tab.
It pulls the bundled sample files, fills the form and enables the button.

Or manually:

1. Open the **Analyze Resume** tab
2. Upload `samples/sample_resume_fullstack.txt`
3. Paste `samples/sample_job_backend.txt` into the job description box
4. Click **Analyze Resume**

The full-stack candidate scores around **52/100** (Partial match): AWS, Docker,
FastAPI and PostgreSQL match exactly; FastAPI is credited via Express.js;
Kubernetes and Python are genuinely missing. That gap list is the explainability
feature working as intended.

To see a strong match, upload a resume with real backend depth — an ML or
platform-engineering CV typically scores 80–90.

---

## Admin dashboard

A password-protected dashboard at **http://ai-resume-parser.jme/admin** that shows
**every candidate across every job in a single list** — the one view the
per-job recruiter dashboard cannot give you.

### Default credentials

| | |
|---|---|
| Admin ID | `admin` |
| Password | `Admin@123` |

A warning is printed at startup whenever the shipped defaults are in use.
**Change them before exposing this beyond localhost.**

### Changing the credentials

Set a hashed password (preferred):

```bash
# Interactive prompt that prints a hash
python -m backend.auth --generate

# Then set it (PowerShell)
$env:ARM_ADMIN_PASSWORD_HASH = "pbkdf2_sha256$260000$<salt>$<hash>"
```

Or use a plaintext password for quick local work:

```bash
ARM_ADMIN_ID=recruiter
ARM_ADMIN_PASSWORD='a-strong-password'
```

Inspect the current setup at any time:

```bash
python -m backend.auth
```

### What it shows

- **Metrics** — candidates screened, resumes stored, jobs, average score
- **Score distribution** — histogram across the whole pool
- **Pipeline** — Applied / Under Review / Interview / Offer / Rejected
- **Top skills in the pool** — what the talent pool actually has
- **Most frequently missing skills** — the biggest screening gaps across all jobs
- **Per-job summary** — candidate counts and average score per role
- **All candidates** — one row per candidate/job pair, with:
  - search by name, email, filename or job title
  - filters for job, pipeline stage, required skill and minimum score
  - sorting by score, recency, name, experience or stage
  - table and card views, with paging
  - inline pipeline stage changes
  - a detail modal with the full score breakdown, per-requirement evidence and
    the **complete original resume text** for verification
- **Administrative audit log** — every sign-in, stage change and deletion

### Security model

| Concern | How it is handled |
|---|---|
| Password storage | PBKDF2-HMAC-SHA256, 260k iterations, per-password salt |
| Plaintext in config | Supported for dev only; a startup warning flags the defaults |
| Session tokens | `secrets.token_urlsafe(32)`; only the SHA-256 digest is stored, so a database leak cannot be replayed as a cookie |
| Cookie flags | `HttpOnly`, `SameSite=Lax`, `Secure` (opt-in), 8-hour expiry |
| Timing attacks | `hmac.compare_digest` for both id and password comparison |
| Account enumeration | Unknown id and wrong password return the same message |
| Brute force | 5 failed attempts per client IP, then a 5-minute lockout |
| Session expiry | Enforced server-side; expired and revoked sessions are purged at startup |
| Auditability | Logins, failed logins, stage changes and deletions are all recorded |
| API auth | `HttpOnly` cookie, or `Authorization: Bearer <token>` for scripts |

The dashboard **page shell** is public (it must be, to show the login form) —
all candidate data is protected at the API layer. Every admin endpoint returns
`401` without a valid session.

### Locking down the public API too

The matching API is open by default so the demo works out of the box. To require
authentication everywhere:

```bash
ARM_REQUIRE_AUTH=1
```

### Admin API reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/admin/login` | Exchange credentials for a session cookie |
| `POST` | `/api/admin/logout` | Revoke the current session |
| `GET` | `/api/admin/me` | Current session details |
| `GET` | `/api/admin/overview` | Aggregate metrics, gaps, pipeline |
| `GET` | `/api/admin/candidates` | All candidates across all jobs (filter/sort/page) |
| `GET` | `/api/admin/candidates/{match_id}` | Full explainable result for one pair |
| `GET` | `/api/admin/jobs` | Jobs with counts and average scores |
| `GET` | `/api/admin/audit` | Recent administrative actions |
| `GET` | `/api/admin/resumes/{id}` | Full resume including raw text |
| `PATCH` | `/api/admin/matches/{id}/stage` | Update pipeline stage |
| `DELETE` | `/api/admin/resumes/{id}` | Delete a resume and its matches |
| `DELETE` | `/api/admin/jobs/{id}` | Delete a job and its matches |
| `DELETE` | `/api/admin/sessions/{id}` | Revoke another session |

All except `/login` require a valid session.

---

## How the score is calculated

The final score is a weighted sum of five independent components. Weights live in
`backend/config.py` and are validated at import time to sum to exactly `1.0`.

| Component | Weight | What it measures |
|---|---|---|
| Skill match | 40% | Weighted coverage of required and preferred requirements |
| Experience | 20% | Years vs. requirement, using a saturating curve |
| Semantic similarity | 20% | Whole-document similarity beyond keyword overlap |
| Education | 10% | Degree level vs. requirement |
| Certifications | 10% | Overlap with requested certifications |

### Skill match

Each requirement carries a weight (`required` = 1.0, `preferred` = 0.5) and is
resolved in one of three ways:

| Outcome | Credit | Meaning |
|---|---|---|
| `exact` | 100% of weight | Skill present in the resume |
| `related` | 50% of weight | Only a related skill present (e.g. MySQL for PostgreSQL) |
| `missing` | 0% | Neither present |

Exact skill matches also produce **evidence**: the first resume line that mentions
the skill, quoted verbatim in the UI so a recruiter can verify the claim.

### Experience

- Requirement met → `0.85 + 0.15 × min(1, (ratio − 1) / 2)` (diminishing returns)
- Requirement missed → `(years / required) ** 1.5` (partial credit, no cliff)
- No requirement stated → neutral score, clearly labelled as such

Years come from an explicit "X years of experience" statement when present,
otherwise from the union of all employment date ranges (overlaps are merged so
concurrent roles are not double-counted).

### Semantic similarity

Raw cosine similarity is rescaled from a backend-specific band onto `0–1`, so the
score spreads across the usable range instead of bunching in the middle:

| Backend | Weak | Strong |
|---|---|---|
| `sentence-transformers` | 0.45 | 0.72 |
| `tf-idf` (fallback) | 0.18 | 0.42 |

The bands differ because the two backends produce different distributions for the
same document pair.

### Explainability guarantees

- Every component returns a human-readable explanation of its own score
- Every matched requirement quotes real resume text
- Component contributions sum to the final score
- Uncertain inputs are labelled "not specified" rather than silently scored

### Verdicts

| Score | Verdict |
|---|---|
| 85–100 | Excellent match |
| 70–84 | Strong match |
| 55–69 | Good match |
| 40–54 | Partial match |
| 0–39 | Weak match |

---

## Project structure

```
.
├── backend/
│   ├── main.py                 # FastAPI app and public routes
│   ├── admin.py                # Admin API: auth gate + monitoring routes
│   ├── auth.py                 # Password hashing, sessions, rate limiting
│   ├── config.py               # Tunables, score weights, auth settings
│   ├── schemas.py              # Pydantic HTTP contract
│   ├── database.py             # SQLAlchemy models and queries
│   ├── resume_parser.py        # Document extraction + field parsing
│   ├── job_parser.py           # Job description parsing
│   ├── matching_engine.py      # Weighted explainable scoring (no I/O)
│   ├── skill_taxonomy.py       # Canonical skills, aliases, related-skill graph
│   ├── semantic.py             # Embeddings, batch search, TF-IDF index
│   ├── gap_analysis.py         # Skill gaps, readiness, learning plan
│   ├── learning_resources.py   # Curated resource catalogue per skill
│   ├── job_recommendations.py  # Candidate -> job ranking, investments
│   ├── resume_improvement.py   # Evidence-backed resume review
│   ├── interview_generator.py  # Role-specific interview guides
│   └── candidate_search.py     # Semantic search over stored resumes
│
├── frontend/
│   ├── index.html          # Recruiter-facing application
│   ├── admin.html          # Admin dashboard (login gate + monitoring)
│   ├── css/
│   │   ├── style.css
│   │   ├── insights.css
│   │   └── admin.css
│   └── js/
│       ├── ui.js           # Shared escaping, score tiering, modal & confirm dialog
│       ├── api.js          # fetch wrapper, error handling, toasts
│       ├── resumeUpload.js # Drag & drop, validation
│       ├── jobForm.js      # Form state and payload building
│       ├── matching.js     # Analyze flow and result rendering
│       ├── dashboard.js    # Leaderboard, filters, pipeline
│       ├── analytics.js    # Metrics and engine status
│       ├── insights.js     # AI Insights tab + semantic search
│       ├── admin.js        # Admin auth + cross-job monitoring
│       └── app.js          # Bootstrap and tab routing
│
├── tests/
│   ├── test_matching.py         # Engine, parsers, persistence (62)
│   ├── test_admin.py            # Auth and admin API (37)
│   ├── test_enhancements.py     # Enhancement engines (86)
│   └── test_enhancements_api.py # Enhancement endpoints (32)
│
├── samples/
│   ├── sample_resume_fullstack.txt
│   └── sample_job_backend.txt
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── run.py
```

### Architecture note

`matching_engine.py` depends only on the parsers and `semantic.py` — **not** on the
database or the web layer. It takes two in-memory objects and returns a plain dict.
New scoring strategies or AI models can therefore be introduced without touching
the frontend or the API routes.

---

## API reference

Base URL: `/api`

### Meta

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service status and which NLP backends loaded |
| `GET` | `/skills` | Full skill taxonomy grouped by category |
| `GET` | `/analytics` | Volumes, average score, skill demand, pipeline |

### Resumes

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/resumes` | Parse and store a resume (multipart `resume`) |
| `GET` | `/resumes` | List with `search`, `skill`, `min_experience`, `min_education` filters |
| `GET` | `/resumes/{id}` | Full resume including raw text |
| `DELETE` | `/resumes/{id}` | Delete a resume and its matches |

### Jobs

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/jobs` | Create from free text and/or structured fields |
| `GET` | `/jobs` | List jobs, newest first |
| `GET` | `/jobs/{id}` | Full job description |
| `DELETE` | `/jobs/{id}` | Delete a job and its matches |

### Matching

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/match` | Analyse one resume against one job |
| `POST` | `/match/batch` | Score up to 50 resumes, return a ranked leaderboard |
| `GET` | `/jobs/{id}/candidates` | Stored leaderboard with filters |
| `GET` | `/matches/{id}` | Full stored explainable result |
| `PATCH` | `/matches/{id}/stage` | Update pipeline stage and reviewer notes |

Analysing the same job description twice reuses the existing job row rather than
creating a duplicate.

### AI Insights

All accept a resume and a job, each supplied either as a **file upload** or as a
stored `resume_id` / `job_id`. Job fields may also be passed inline as form data.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/gaps` | Skill gap analysis with readiness, plan and resources |
| `POST` | `/api/recommendations/jobs` | Rank all stored jobs for one candidate |
| `POST` | `/api/improvements` | Resume review with before/after rewrites |
| `POST` | `/api/interview-questions` | Role-specific interview guide |
| `POST` | `/api/search/candidates` | Semantic search across the candidate pool |

```bash
# Gap analysis for a stored resume against a stored job
curl -X POST http://localhost:8000/api/gaps \
  -F "resume_id=1" -F "job_id=1"

# Resume review against an inline job description
curl -X POST http://localhost:8000/api/improvements \
  -F "resume=@samples/sample_resume_fullstack.txt" \
  -F "job_description=Senior Backend Engineer. Python, FastAPI, Kubernetes, AWS."

# Which jobs suit this candidate?
curl -X POST http://localhost:8000/api/recommendations/jobs \
  -F "resume_id=1"

# Find people by describing them
curl -X POST http://localhost:8000/api/search/candidates \
  -F "query=senior engineer who has run Kubernetes in production" \
  -F "limit=10" -F "skills=python" -F "min_experience=4"
```

### Static routes

| Path | Description |
|---|---|
| `/` | The application UI |
| `/samples` | Bundled sample file names |
| `/api/docs` | OpenAPI documentation |

### Example — single match

```bash
curl -X POST http://localhost:8000/api/match \
  -F "resume=@samples/sample_resume_fullstack.txt" \
  -F "job_description=Senior Backend Engineer. 5+ years experience with Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS." \
  -F "job_title=Senior Backend Engineer" \
  -F "required_skills=Python, FastAPI, PostgreSQL, Docker" \
  -F "persist=true"
```

### Example — batch ranking

```bash
curl -X POST http://localhost:8000/api/match/batch \
  -F "resumes=@samples/sample_resume_fullstack.txt" \
  -F "job_id=1" \
  -F "persist=true"
```

### Response shape (abridged)

```json
{
  "score": 69.3,
  "verdict": "Good match",
  "candidate": { "name": "Sarah Chen", "experience_years": 6.0, "skills": ["Python", "React"] },
  "matched_skills": ["Python", "FastAPI", "Docker", "AWS"],
  "related_skills": ["PostgreSQL (via MySQL)"],
  "missing_skills": ["Kubernetes"],
  "components": [
    {
      "name": "skills",
      "label": "Skill match",
      "weight": 0.4,
      "score": 0.875,
      "percentage": 35.0,
      "explanation": "7 of 9 requirements matched exactly...",
      "details": { "matched": 7, "missing": 2 }
    }
  ],
  "requirements": [
    {
      "skill": "kubernetes",
      "display": "Kubernetes",
      "matched": false,
      "matched_via": "missing",
      "evidence": ""
    }
  ],
  "strengths": ["Experience: 6 years of experience detected against a 5-year requirement."],
  "gaps": ["Missing required skills: Kubernetes"],
  "recommendations": ["Verify the candidate's hands-on depth in: Kubernetes..."],
  "semantic_matches": [{ "resume_sentence": "...", "job_sentence": "...", "score": 0.61 }]
}
```

---

## Configuration

All settings are environment variables with sensible defaults. Copy `.env.example` to `.env` in the project root to customize them locally (loaded automatically with `override=False`).

| Variable | Default | Description |
|---|---|---|
| `ARM_DATABASE_URL` | `sqlite:///backend/data/resumes.db` | SQLAlchemy URL |
| `ARM_DATA_DIR` | `backend/data` | Storage directory |
| `ARM_SPACY_MODEL` | `en_core_web_sm` | spaCy pipeline |
| `ARM_EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Sentence Transformers model |
| `ARM_LAZY_LOADING` | `1` | Set `0` to preload models at startup |
| `ARM_MAX_UPLOAD_BYTES` | `10485760` | Upload size limit |
| `ARM_MAX_BATCH_RESUMES` | `50` | Batch size limit |
| `ARM_CORS_ORIGINS` | localhost defaults | Comma-separated allowed origins |

### Admin authentication

| Variable | Default | Description |
|---|---|---|
| `ARM_ADMIN_ID` | `admin` | Administrator login name |
| `ARM_ADMIN_PASSWORD_HASH` | *(unset)* | PBKDF2 hash; preferred over plaintext |
| `ARM_ADMIN_PASSWORD` | `Admin@123` | Plaintext password (dev only) |
| `ARM_ADMIN_SESSION_TTL` | `480` | Session lifetime in minutes |
| `ARM_ADMIN_COOKIE_SECURE` | `0` | Set `1` behind HTTPS |
| `ARM_ADMIN_MAX_ATTEMPTS` | `5` | Failed logins before lockout |
| `ARM_ADMIN_LOCKOUT_SECONDS` | `300` | Lockout duration |
| `ARM_REQUIRE_AUTH` | `0` | Set `1` to also protect the public API |
| `ARM_TRUST_PROXY` | `0` | Set `1` only behind a trusted reverse proxy setting `X-Forwarded-For` |

### Changing the score weights

Edit `backend/config.py`. Weights are validated to sum to `1.0` at import time:

```python
WEIGHT_SKILLS = 0.45
WEIGHT_EXPERIENCE = 0.20
WEIGHT_SEMANTIC = 0.15
WEIGHT_EDUCATION = 0.10
WEIGHT_CERTIFICATIONS = 0.10
```

### Switching to PostgreSQL

```bash
pip install psycopg2-binary
```

Create a `.env` file in the project root (or export the variable):

```env
ARM_DATABASE_URL=postgresql+psycopg2://user:pass@localhost:5432/resume_matcher
```

Tables are created automatically on first run.

### Extending the skill taxonomy

Add entries to `SKILL_DEFINITIONS`, `SKILL_ALIASES` and `RELATED_SKILLS` in
`backend/skill_taxonomy.py`. Two tests validate that every alias and every
related-skill entry points at a skill that actually exists, so a typo fails
the suite rather than silently producing wrong matches.

---

## Testing

```bash
pytest -q
```

223 tests covering:

- Skill extraction, including substring false-positive guards (`go` must not match inside `google`)
- Alias canonicalisation and taxonomy integrity (dangling references, duplicate dict keys)
- Resume field extraction, section detection, experience year calculation, name extraction
- Job parsing: skills, required/preferred split, experience, education, seniority
- Score weighting, monotonicity (more skills / more experience → higher score)
- Related-skill partial credit scoring below exact matches
- Prerequisites never counting as substitutes (Docker ≠ Kubernetes)
- Component contributions summing to the final score
- Evidence strings genuinely appearing in the source resume
- Verdict thresholds, ranking order, empty and malformed inputs
- Persistence: round-trips, cascade deletes, filters, pipeline stages, job deduplication
- Admin: password hashing and salts, token digests, session lifecycle and expiry,
  revocation, login rate limiting and lockout
- Admin HTTP: `401` without a session, `HttpOnly` cookie, bearer-token auth,
  logout revoking access, generic credential errors, failed-login auditing
- Enhancements: gap severity classification, readiness label agreeing with its
  score, score impact never exceeding the available points, blocked jobs ranked
  last, resource integrity, interview question grounding, semantic ranking
- Enhancement HTTP: stored-resume round-trip (nested dataclasses), missing
  inputs, empty pools, search corpus refresh after upload

The suite runs without spaCy, without Sentence Transformers and against a
throwaway SQLite file, so it is fast and deterministic everywhere.

---

## Docker

```bash
# Build and run
docker compose up --build

# Or plain Docker
docker build -t resume-matcher .
docker run -p 8000:8000 -v resume-data:/app/backend/data resume-matcher
```

Then open http://localhost:8000. SQLite is stored on a named volume.

> The bundled Dockerfile omits `sentence-transformers` to keep the image small;
> it runs with the TF-IDF fallback. Install it inside the container if you want
> embedding-based similarity.

---

## Troubleshooting

**Backend shows "offline"**
The API is not running. Start it with `python -m uvicorn backend.main:app --port 8000`.
Check http://localhost:8000/api/health.

**`422 Unprocessable Entity` on upload**
The file is empty, corrupt, or a scanned image PDF with no selectable text.
Scanned documents need OCR — convert to a text-based PDF, DOCX or TXT first.

**`415 Unsupported Media Type`**
Only `.pdf`, `.docx` and `.txt` are accepted.

**"Sentence-transformers unavailable"**
Install it with `pip install sentence-transformers`, or accept the TF-IDF
fallback. Check `GET /api/health` to confirm which backend is active.

**"spaCy unavailable"**
Run `python -m spacy download en_core_web_sm`.

**Scores seem low across the board**
Verify with `GET /api/health` which semantic backend is active — TF-IDF produces
lower similarity values than embeddings. Also check that required skills are
actually being detected; `/api/skills` lists everything the parser recognises.

**Wrong name extracted**
Name detection uses spaCy NER plus a heuristic. Pass an explicit name through the
API form field to override it.

**Port 8000 already in use**
`python -m uvicorn backend.main:app --port 8001` and update `API.BASE` in
`frontend/js/api.js`.

---

## Roadmap

The following remain from `Future_Enhancements.txt`. Each is additive: a new
endpoint plus engine capability, with no change to the matching core or frontend.

### Not yet implemented
- **Recruitment chatbot** — answers candidate questions about eligibility and
  application status. Would need a retrieval layer over job requirements.
- **Vector index at scale** — `candidate_search` embeds the corpus per request.
  Fine for hundreds of resumes; thousands would want a persisted FAISS/Milvus index.
- **Bulk processing at scale** — the batch endpoint is synchronous and capped at
  50 resumes; larger jobs want a queue.
- **Recruitment analytics dashboard** — the admin overview covers volumes and
  pipeline; time-in-stage and funnel-drop metrics are not implemented.
- **Duplicate resume detection** — straightforward content hashing on upload.
- **Experience timeline analysis** — flagging overlapping or implausible date ranges.
- **Multilingual resume parsing** — the taxonomy is English-only.
- **Fairness and bias auditing** — testing whether ranking produces unjustified
  disparities by protected attribute.
- **Credential verification integrations**.
- **Automated scheduling and email notifications**.

### Deliberate design choices
- **Text generation is template-based, not LLM-based.** Suggestions stay
  traceable to the candidate's own words and require no model download. An
  optional local LLM could be added behind the same engine interfaces, which
  return plain dictionaries with no coupling to how the text was produced.
- **Gaps are advisory, not disqualifying.** The gap analysis reports what is
  missing and why it matters; it never rejects a candidate. Flagging a
  "verifiable" skill as missing is a signal to review, not a verdict — a resume
  may evidence a skill without naming it.

---

## Design principles

1. **The matching engine never touches the UI.** It takes in-memory objects and
   returns plain data, so models and scoring strategies are independently
   replaceable.
2. **Every score is explainable.** No number appears without a reason and,
   where possible, quoted evidence.
3. **Degrade, never crash.** Missing spaCy or Sentence Transformers reduces
   accuracy and is reported through `/api/health` — it never breaks the app.
4. **Uncertainty is labelled.** "Not specified" is shown rather than a misleading
   neutral score.
5. **Deterministic.** Set iteration is always sorted, so repeated runs produce
   identical rankings.