# Graph Report - AI Resume Parser and Job Matching Engine  (2026-12-25)

## Corpus Check
- 41 files · ~296,427 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 3 file(s) not represented in the graph (top: (none) 2, .example 1)

## Summary
- 1052 nodes · 2302 edges · 65 communities (44 shown, 21 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 119 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `839b8ee5`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_enhancements_api.py
- review_resume
- generate_questions
- ParsedResume
- score_semantic
- schemas.py
- RateLimiter
- matching_engine.py
- recommend_jobs
- main.py
- parse_resume
- admin.js
- get
- insights.js
- Session
- analyse_gaps
- semantic.py
- auth.py
- TestTaxonomy
- search_candidates
- save_resume
- parse_job
- Any
- TestResumeParser
- gap_analysis.py
- TestSearchEndpoint
- ParsedJob
- database.py
- test_matching.py
- match_batch
- get_resume
- skill_taxonomy.py
- api
- TestGapAnalysisEndpoint
- test_admin.py
- test_enhancements.py
- get_job
- admin.py
- TestInterviewEndpoint
- TestRecommendationsEndpoint
- rank_candidates
- AI Resume Parser & Job Matching Engine
- API reference
- TestAuthAndProxyHardening
- health
- Features
- Admin dashboard
- search_candidates_endpoint
- Quick start
- How the score is calculated
- sys
- Configuration
- DocumentParseError
- classify
- StageUpdate
- Assets
- Roadmap
- AnalysisContext
- MatchResponse
- analytics.js
- api.js
- jobForm.js
- resumeUpload.js
- ui.js

## God Nodes (most connected - your core abstractions)
1. `ParsedResume` - 73 edges
2. `ParsedJob` - 60 edges
3. `parse_resume()` - 51 edges
4. `match()` - 43 edges
5. `parse_job()` - 41 edges
6. `analyse_gaps()` - 35 edges
7. `review_resume()` - 31 edges
8. `generate_questions()` - 28 edges
9. `search_candidates()` - 24 edges
10. `recommend_jobs()` - 23 edges

## Surprising Connections (you probably didn't know these)
- `TestResumeImprovement` --uses--> `ParsedResume`  [INFERRED]
  tests/test_enhancements.py → backend/resume_parser.py
- `TestResumeParser` --uses--> `DocumentParseError`  [INFERRED]
  tests/test_matching.py → backend/resume_parser.py
- `TestPersistence` --uses--> `ParsedJob`  [INFERRED]
  tests/test_matching.py → backend/job_parser.py
- `TestPersistence` --uses--> `ParsedResume`  [INFERRED]
  tests/test_matching.py → backend/resume_parser.py
- `job()` --uses--> `ParsedJob`  [INFERRED]
  tests/test_matching.py → backend/job_parser.py

## Import Cycles
- None detected.

## Communities (65 total, 21 thin omitted)

### Community 0 - "test_enhancements_api.py"
Cohesion: 0.12
Nodes (4): client(), seeded(), TestImprovementsEndpoint, TestStoredResumeRoundTrip

### Community 1 - "review_resume"
Cohesion: 0.10
Nodes (16): build_requirements(), before_after_examples(), _bullets(), _check_bullets(), _check_contact(), _check_dates(), _check_keywords(), _check_length() (+8 more)

### Community 2 - "generate_questions"
Cohesion: 0.12
Nodes (11): _behavioural_questions(), _candidate_specific_questions(), _coverage(), _frames_for(), generate_questions(), _question(), _situational_questions(), _summary() (+3 more)

### Community 3 - "ParsedResume"
Cohesion: 0.17
Nodes (8): _summary(), _focus_areas(), ParsedJob, _build_summary(), match(), _summary(), ParsedResume, TestMatchingEngine

### Community 4 - "score_semantic"
Cohesion: 0.18
Nodes (7): _role_affinity(), _resume_for_semantics(), score_semantic(), get_embedder(), sentence_overlap(), similarity_detail(), thresholds_for()

### Community 5 - "schemas.py"
Cohesion: 0.12
Nodes (26): AdminCandidate, AdminCandidateList, AdminIdentity, AdminOverview, AnalyticsResponse, BatchMatchResponse, CandidateSearchHit, CandidateSearchResponse (+18 more)

### Community 6 - "RateLimiter"
Cohesion: 0.11
Nodes (3): RateLimiter, TestAdminHTTP, TestRateLimiter

### Community 7 - "matching_engine.py"
Cohesion: 0.12
Nodes (11): Requirement, build_gaps(), build_recommendations(), build_strengths(), find_evidence(), MatchResult, score_certifications(), score_education() (+3 more)

### Community 8 - "recommend_jobs"
Cohesion: 0.14
Nodes (8): _blockers(), _job_from_record(), _reasons(), recommend_jobs(), recommended_skill_investments(), _summary(), _top_match_summary(), TestJobRecommendations

### Community 9 - "main.py"
Cohesion: 0.12
Nodes (12): analytics(), get_match(), get_skills(), list_jobs(), list_samples(), run(), _safe_static_file(), serve_admin() (+4 more)

### Community 10 - "parse_resume"
Cohesion: 0.12
Nodes (19): _clean_name_candidate(), EducationEntry, ExperienceEntry, extract_certifications(), extract_email(), extract_experience_years(), extract_links(), extract_location() (+11 more)

### Community 11 - "admin.js"
Cohesion: 0.16
Nodes (27): adminApi(), barList(), debounce(), filters(), init(), loadAll(), loadAudit(), loadCandidates() (+19 more)

### Community 12 - "get"
Cohesion: 0.15
Nodes (6): admin_candidates(), admin_jobs(), admin_match_detail(), admin_overview(), admin_resume_detail(), admin_session_info()

### Community 13 - "insights.js"
Cohesion: 0.23
Nodes (21): buildForm(), copyInterview(), hasJob(), hasResume(), init(), refreshSelectors(), renderGaps(), renderImprovements() (+13 more)

### Community 14 - "Session"
Cohesion: 0.05
Nodes (26): admin_audit(), admin_delete_job(), admin_delete_resume(), admin_revoke_session(), admin_update_stage(), admin_overview(), all_candidates(), analytics() (+18 more)

### Community 15 - "analyse_gaps"
Cohesion: 0.07
Nodes (11): _action_for(), analyse_gaps(), _done_when(), _effort_weeks(), _learning_plan(), _readiness(), _severity(), effort_for() (+3 more)

### Community 16 - "semantic.py"
Cohesion: 0.05
Nodes (19): _content_tokens(), cosine_against_query(), cosine_from_vectors(), embed_texts(), get_optional_embedder(), get_spacy(), keyword_density(), model_status() (+11 more)

### Community 17 - "auth.py"
Cohesion: 0.06
Nodes (18): authenticate(), constant_time_equals(), create_session(), describe_config(), get_stored_hash(), hash_password(), new_session_token(), purge_expired_sessions() (+10 more)

### Community 18 - "TestTaxonomy"
Cohesion: 0.12
Nodes (3): find_related(), related_skills(), TestTaxonomy

### Community 19 - "search_candidates"
Cohesion: 0.10
Nodes (8): _explain(), _highlight_terms(), _relevance_label(), search_candidates(), SearchCorpus, suggest_queries(), backend_name(), TestCandidateSearch

### Community 20 - "save_resume"
Cohesion: 0.22
Nodes (6): _dumps(), save_job(), save_match(), save_resume(), TestAdminQueries, TestPersistence

### Community 21 - "parse_job"
Cohesion: 0.17
Nodes (7): _dedupe(), detect_seniority(), extract_bullets(), extract_experience_requirements(), extract_preferred_skills(), parse_job(), _split_skill_input()

### Community 22 - "Any"
Cohesion: 0.18
Nodes (6): _candidate_payload(), create_job(), _job_payload(), match_single(), _resume_payload_fields(), update_stage()

### Community 27 - "database.py"
Cohesion: 0.12
Nodes (4): _utcnow(), TestDatabaseHardening, TestStaticPathTraversal, TestUploadHardening

### Community 28 - "test_matching.py"
Cohesion: 0.28
Nodes (4): db_session(), job(), sample_resume(), TestConfig

### Community 29 - "match_batch"
Cohesion: 0.14
Nodes (13): analyse_skill_gaps(), _candidate_summary(), improve_resume(), interview_questions(), _job_summary(), match_batch(), _read_upload(), recommend_jobs_endpoint() (+5 more)

### Community 30 - "get_resume"
Cohesion: 0.20
Nodes (5): get_resume(), delete_job(), delete_resume(), get_resume(), remove_upload_file()

### Community 31 - "skill_taxonomy.py"
Cohesion: 0.14
Nodes (11): _decorate(), _count_mentions(), extract_skills(), _alias_lookup(), _alias_pattern(), all_skills_by_category(), canonicalize(), category_of() (+3 more)

### Community 32 - "api"
Cohesion: 0.14
Nodes (13): build, container_name, environment, ports, restart, volumes, ARM_CORS_ORIGINS, ARM_DATA_DIR (+5 more)

### Community 35 - "test_enhancements.py"
Cohesion: 0.47
Nodes (3): backend_job(), frontend_resume(), ml_resume()

### Community 36 - "get_job"
Cohesion: 0.40
Nodes (3): get_job(), get_job(), ranked_candidates()

### Community 37 - "admin.py"
Cohesion: 0.18
Nodes (7): admin_login(), admin_logout(), _client_ip(), require_admin(), AdminLoginRequest, AdminLoginResponse, SessionInfo

### Community 40 - "rank_candidates"
Cohesion: 0.24
Nodes (3): rank_candidates(), validate_weights(), TestRanking

### Community 41 - "AI Resume Parser & Job Matching Engine"
Cohesion: 0.18
Nodes (10): AI Resume Parser & Job Matching Engine, Architecture, Architecture note, Design principles, Docker, Project structure, Table of contents, Tech stack (+2 more)

### Community 42 - "API reference"
Cohesion: 0.20
Nodes (10): AI Insights, API reference, Example — batch ranking, Example — single match, Jobs, Matching, Meta, Response shape (abridged) (+2 more)

### Community 46 - "health"
Cohesion: 0.17
Nodes (5): init_db(), session_scope(), _enforce_api_auth(), health(), _lifespan()

### Community 49 - "Features"
Cohesion: 0.25
Nodes (8): AI Insights, Analytics, Bulk screening, Candidate dashboard, Explainable matching, Features, Job description parsing, Resume parsing

### Community 50 - "Admin dashboard"
Cohesion: 0.29
Nodes (7): Admin API reference, Admin dashboard, Changing the credentials, Default credentials, Locking down the public API too, Security model, What it shows

### Community 51 - "search_candidates_endpoint"
Cohesion: 0.25
Nodes (4): list_resumes(), _build_search_corpus(), list_resumes(), search_candidates_endpoint()

### Community 52 - "Quick start"
Cohesion: 0.29
Nodes (7): 1. Install, 2. Local custom domain (`http://ai-resume-parser.jme`), 3. Run, 4. Open, 4. Try it, Prerequisites, Quick start

### Community 53 - "How the score is calculated"
Cohesion: 0.33
Nodes (6): Experience, Explainability guarantees, How the score is calculated, Semantic similarity, Skill match, Verdicts

### Community 56 - "Configuration"
Cohesion: 0.40
Nodes (5): Admin authentication, Changing the score weights, Configuration, Extending the skill taxonomy, Switching to PostgreSQL

### Community 59 - "DocumentParseError"
Cohesion: 0.17
Nodes (8): _handle_document_error(), _clean_text(), _decode_text(), DocumentParseError, _extension(), _extract_docx(), _extract_pdf(), extract_text()

### Community 63 - "Roadmap"
Cohesion: 0.67
Nodes (3): Deliberate design choices, Not yet implemented, Roadmap

## Knowledge Gaps
- **21 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `ParsedResume` connect `ParsedResume` to `review_resume`, `generate_questions`, `test_enhancements.py`, `score_semantic`, `matching_engine.py`, `recommend_jobs`, `main.py`, `parse_resume`, `analyse_gaps`, `save_resume`, `Any`, `TestResumeParser`, `gap_analysis.py`, `test_matching.py`, `match_batch`?**
  _High betweenness centrality (0.076) - this node is a cross-community bridge._
- **Are the 38 inferred relationships involving `ParsedResume` (e.g. with `analyse_gaps()` and `_is_weak_evidence()`) actually correct?**
  _`ParsedResume` has 38 INFERRED edges - model-reasoned connections that need verification._
- **Should `test_enhancements_api.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11764705882352941 - nodes in this community are weakly interconnected._
- **Why does `parse_resume()` connect `parse_resume` to `review_resume`, `generate_questions`, `ParsedResume`, `test_admin.py`, `test_enhancements.py`, `rank_candidates`, `main.py`, `analyse_gaps`, `save_resume`, `Any`, `TestResumeParser`, `DocumentParseError`, `test_matching.py`, `match_batch`, `skill_taxonomy.py`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._
- **Are the 27 inferred relationships involving `ParsedJob` (e.g. with `analyse_gaps()` and `_summary()`) actually correct?**
  _`ParsedJob` has 27 INFERRED edges - model-reasoned connections that need verification._
- **Should `review_resume` be split into smaller, more focused modules?**
  _Cohesion score 0.09988385598141696 - nodes in this community are weakly interconnected._
- **Why does `parse_job()` connect `parse_job` to `generate_questions`, `ParsedResume`, `test_admin.py`, `test_enhancements.py`, `recommend_jobs`, `main.py`, `parse_resume`, `analyse_gaps`, `save_resume`, `Any`, `ParsedJob`, `test_matching.py`, `match_batch`, `skill_taxonomy.py`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._