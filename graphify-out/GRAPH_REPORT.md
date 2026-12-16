# Graph Report - AI Resume Parser and Job Matching Engine  (2026-12-16)

## Corpus Check
- 40 files · ~294,408 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 2 file(s) not represented in the graph (top: (none) 2)

## Summary
- 1024 nodes · 2252 edges · 74 communities (51 shown, 23 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 129 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `21736429`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_enhancements_api.py
- review_resume
- generate_questions
- ParsedResume
- test_matching.py
- schemas.py
- RateLimiter
- matching_engine.py
- recommend_jobs
- main.py
- resume_parser.py
- admin.js
- admin.py
- insights.js
- _loads
- analyse_gaps
- semantic.py
- create_session
- TestTaxonomy
- candidate_search.py
- save_resume
- parse_job
- Any
- search_candidates
- gap_analysis.py
- re
- ParsedJob
- database.py
- TfidfIndex
- _resolve_resume
- Session
- skill_taxonomy.py
- api
- hash_password
- test_admin.py
- test_enhancements.py
- match_batch
- admin_login
- Match
- auth.py
- rank_candidates
- AI Resume Parser & Job Matching Engine
- API reference
- authenticate
- .score
- AuditLog
- _startup
- resources_for
- extract_name
- Features
- Admin dashboard
- _split_csv
- Quick start
- How the score is calculated
- sys
- new_session_token
- Configuration
- admin_overview
- app.js
- _handle_document_error
- classify
- StageUpdate
- Assets
- Roadmap
- run
- AnalysisContext
- MatchResponse
- analytics.js
- api.js
- jobForm.js
- matching.js
- resumeUpload.js
- ui.js

## God Nodes (most connected - your core abstractions)
1. `ParsedResume` - 74 edges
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
- `job()` --uses--> `ParsedJob`  [INFERRED]
  tests/test_matching.py → backend/job_parser.py
- `TestMatchingEngine` --uses--> `ParsedJob`  [INFERRED]
  tests/test_matching.py → backend/job_parser.py
- `TestPersistence` --uses--> `ParsedJob`  [INFERRED]
  tests/test_matching.py → backend/job_parser.py
- `TestRanking` --uses--> `ParsedJob`  [INFERRED]
  tests/test_matching.py → backend/job_parser.py
- `TestResumeParser` --uses--> `DocumentParseError`  [INFERRED]
  tests/test_matching.py → backend/resume_parser.py

## Import Cycles
- None detected.

## Communities (74 total, 23 thin omitted)

### Community 0 - "test_enhancements_api.py"
Cohesion: 0.04
Nodes (8): client(), seeded(), TestGapAnalysisEndpoint, TestImprovementsEndpoint, TestInterviewEndpoint, TestRecommendationsEndpoint, TestSearchEndpoint, TestStoredResumeRoundTrip

### Community 1 - "review_resume"
Cohesion: 0.10
Nodes (16): build_requirements(), before_after_examples(), _bullets(), _check_bullets(), _check_contact(), _check_dates(), _check_keywords(), _check_length() (+8 more)

### Community 2 - "generate_questions"
Cohesion: 0.11
Nodes (12): _behavioural_questions(), _candidate_specific_questions(), _coverage(), _focus_areas(), _frames_for(), generate_questions(), _question(), _situational_questions() (+4 more)

### Community 3 - "ParsedResume"
Cohesion: 0.12
Nodes (5): match(), parse_resume(), ParsedResume, TestMatchingEngine, TestResumeParser

### Community 4 - "test_matching.py"
Cohesion: 0.09
Nodes (13): _role_affinity(), get_embedder(), sentence_overlap(), similarity(), similarity_detail(), split_sentences(), tfidf_similarity(), thresholds_for() (+5 more)

### Community 5 - "schemas.py"
Cohesion: 0.12
Nodes (26): AdminCandidate, AdminCandidateList, AdminIdentity, AdminOverview, AnalyticsResponse, BatchMatchResponse, CandidateSearchHit, CandidateSearchResponse (+18 more)

### Community 6 - "RateLimiter"
Cohesion: 0.11
Nodes (3): RateLimiter, TestAdminHTTP, TestRateLimiter

### Community 7 - "matching_engine.py"
Cohesion: 0.10
Nodes (13): Requirement, build_gaps(), build_recommendations(), build_strengths(), find_evidence(), MatchResult, _resume_for_semantics(), score_certifications() (+5 more)

### Community 8 - "recommend_jobs"
Cohesion: 0.15
Nodes (7): _blockers(), _job_from_record(), recommend_jobs(), recommended_skill_investments(), _summary(), _top_match_summary(), TestJobRecommendations

### Community 9 - "main.py"
Cohesion: 0.11
Nodes (13): get_match(), get_resume(), get_skills(), health(), list_jobs(), list_resumes(), list_samples(), ranked_candidates() (+5 more)

### Community 10 - "resume_parser.py"
Cohesion: 0.14
Nodes (14): _clean_text(), _decode_text(), DocumentParseError, ExperienceEntry, _extension(), _extract_docx(), extract_email(), extract_experience_years() (+6 more)

### Community 11 - "admin.js"
Cohesion: 0.24
Nodes (22): adminApi(), barList(), debounce(), filters(), init(), loadAll(), loadAudit(), loadCandidates() (+14 more)

### Community 12 - "admin.py"
Cohesion: 0.11
Nodes (10): admin_audit(), admin_candidates(), admin_jobs(), admin_match_detail(), admin_overview(), admin_resume_detail(), admin_session_info(), AdminLoginRequest (+2 more)

### Community 13 - "insights.js"
Cohesion: 0.23
Nodes (21): buildForm(), copyInterview(), hasJob(), hasResume(), init(), refreshSelectors(), renderGaps(), renderImprovements() (+13 more)

### Community 14 - "_loads"
Cohesion: 0.20
Nodes (6): all_candidates(), analytics(), Job, _loads(), loads_json(), Resume

### Community 16 - "semantic.py"
Cohesion: 0.11
Nodes (8): backend_name(), cosine_from_vectors(), get_optional_embedder(), keyword_density(), model_status(), _module_installed(), preload_corpus_index(), _spacy_model_installed()

### Community 17 - "create_session"
Cohesion: 0.18
Nodes (7): create_session(), purge_expired_sessions(), resolve_session(), revoke_session(), token_digest(), AdminSession, TestSessions

### Community 18 - "TestTaxonomy"
Cohesion: 0.12
Nodes (3): find_related(), related_skills(), TestTaxonomy

### Community 19 - "candidate_search.py"
Cohesion: 0.12
Nodes (5): _explain(), _highlight_terms(), _relevance_label(), SearchCorpus, suggest_queries()

### Community 20 - "save_resume"
Cohesion: 0.22
Nodes (6): _dumps(), save_job(), save_match(), save_resume(), TestAdminQueries, TestPersistence

### Community 21 - "parse_job"
Cohesion: 0.15
Nodes (7): _dedupe(), detect_seniority(), extract_bullets(), extract_experience_requirements(), extract_preferred_skills(), parse_job(), _split_skill_input()

### Community 22 - "Any"
Cohesion: 0.11
Nodes (8): analytics(), _candidate_payload(), create_job(), delete_job(), delete_resume(), get_job(), _resume_payload_fields(), update_stage()

### Community 24 - "gap_analysis.py"
Cohesion: 0.14
Nodes (8): _action_for(), _done_when(), _effort_weeks(), _is_weak_evidence(), _learning_plan(), _readiness(), _severity(), _summary()

### Community 25 - "re"
Cohesion: 0.14
Nodes (10): _count_mentions(), EducationEntry, extract_certifications(), extract_location(), extract_phone(), _match_section_heading(), _parse_education_section(), split_sections() (+2 more)

### Community 26 - "ParsedJob"
Cohesion: 0.15
Nodes (5): ParsedJob, _reasons(), _build_summary(), _summary(), TestJobParser

### Community 27 - "database.py"
Cohesion: 0.12
Nodes (6): dumps_json(), find_identical_job(), get_session(), iter_all_resumes(), list_resumes(), _utcnow()

### Community 28 - "TfidfIndex"
Cohesion: 0.22
Nodes (4): _content_tokens(), TfidfIndex, _tokenize(), TestTfidfIndex

### Community 29 - "_resolve_resume"
Cohesion: 0.23
Nodes (8): analyse_skill_gaps(), _candidate_summary(), improve_resume(), interview_questions(), _job_summary(), recommend_jobs_endpoint(), _resolve_job(), _resolve_resume()

### Community 30 - "Session"
Cohesion: 0.19
Nodes (9): admin_delete_job(), admin_delete_resume(), admin_revoke_session(), delete_job(), delete_resume(), get_job(), get_resume(), list_jobs() (+1 more)

### Community 31 - "skill_taxonomy.py"
Cohesion: 0.20
Nodes (7): extract_skills(), _alias_lookup(), all_skills_by_category(), canonicalize(), category_of(), extract_skills(), normalize()

### Community 32 - "api"
Cohesion: 0.14
Nodes (13): build, container_name, environment, ports, restart, volumes, ARM_CORS_ORIGINS, ARM_DATA_DIR (+5 more)

### Community 33 - "hash_password"
Cohesion: 0.27
Nodes (3): hash_password(), verify_password(), TestPasswordHashing

### Community 35 - "test_enhancements.py"
Cohesion: 0.21
Nodes (4): effort_for(), backend_job(), frontend_resume(), ml_resume()

### Community 36 - "match_batch"
Cohesion: 0.24
Nodes (6): _job_payload(), match_batch(), match_single(), _read_upload(), _save_upload(), upload_resume()

### Community 37 - "admin_login"
Cohesion: 0.27
Nodes (4): admin_login(), admin_logout(), _client_ip(), require_admin()

### Community 38 - "Match"
Cohesion: 0.20
Nodes (4): admin_update_stage(), Match, matches_for_job(), update_stage()

### Community 40 - "rank_candidates"
Cohesion: 0.24
Nodes (3): rank_candidates(), validate_weights(), TestRanking

### Community 41 - "AI Resume Parser & Job Matching Engine"
Cohesion: 0.20
Nodes (9): AI Resume Parser & Job Matching Engine, Architecture note, Design principles, Docker, Project structure, Table of contents, Tech stack, Testing (+1 more)

### Community 42 - "API reference"
Cohesion: 0.20
Nodes (10): AI Insights, API reference, Example — batch ranking, Example — single match, Jobs, Matching, Meta, Response shape (abridged) (+2 more)

### Community 43 - "authenticate"
Cohesion: 0.25
Nodes (4): authenticate(), constant_time_equals(), get_stored_hash(), TestAuthenticate

### Community 45 - "AuditLog"
Cohesion: 0.29
Nodes (3): AuditLog, list_audit_log(), TestAuditLog

### Community 46 - "_startup"
Cohesion: 0.25
Nodes (4): init_db(), session_scope(), _startup(), warm_up()

### Community 48 - "extract_name"
Cohesion: 0.25
Nodes (5): _clean_name_candidate(), extract_name(), _looks_like_name(), _safe_spacy(), get_spacy()

### Community 49 - "Features"
Cohesion: 0.25
Nodes (8): AI Insights, Analytics, Bulk screening, Candidate dashboard, Explainable matching, Features, Job description parsing, Resume parsing

### Community 50 - "Admin dashboard"
Cohesion: 0.29
Nodes (7): Admin API reference, Admin dashboard, Changing the credentials, Default credentials, Locking down the public API too, Security model, What it shows

### Community 51 - "_split_csv"
Cohesion: 0.33
Nodes (3): _build_search_corpus(), search_candidates_endpoint(), _split_csv()

### Community 52 - "Quick start"
Cohesion: 0.33
Nodes (6): 1. Install, 2. Run, 3. Open, 4. Try it, Prerequisites, Quick start

### Community 53 - "How the score is calculated"
Cohesion: 0.33
Nodes (6): Experience, Explainability guarantees, How the score is calculated, Semantic similarity, Skill match, Verdicts

### Community 56 - "Configuration"
Cohesion: 0.40
Nodes (5): Admin authentication, Changing the score weights, Configuration, Extending the skill taxonomy, Switching to PostgreSQL

### Community 58 - "app.js"
Cohesion: 0.83
Nodes (3): checkHealth(), init(), initTabs()

### Community 63 - "Roadmap"
Cohesion: 0.67
Nodes (3): Deliberate design choices, Not yet implemented, Roadmap

## Knowledge Gaps
- **23 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `ParsedResume` connect `ParsedResume` to `review_resume`, `generate_questions`, `.to_dict`, `test_matching.py`, `test_enhancements.py`, `matching_engine.py`, `recommend_jobs`, `main.py`, `resume_parser.py`, `analyse_gaps`, `save_resume`, `Any`, `gap_analysis.py`, `ParsedJob`, `_resolve_resume`?**
  _High betweenness centrality (0.101) - this node is a cross-community bridge._
- **Are the 41 inferred relationships involving `ParsedResume` (e.g. with `analyse_gaps()` and `_is_weak_evidence()`) actually correct?**
  _`ParsedResume` has 41 INFERRED edges - model-reasoned connections that need verification._
- **Should `test_enhancements_api.py` be split into smaller, more focused modules?**
  _Cohesion score 0.043478260869565216 - nodes in this community are weakly interconnected._
- **Why does `parse_job()` connect `parse_job` to `generate_questions`, `test_admin.py`, `match_batch`, `test_enhancements.py`, `test_matching.py`, `ParsedResume`, `recommend_jobs`, `main.py`, `analyse_gaps`, `save_resume`, `Any`, `re`, `ParsedJob`, `_resolve_resume`, `skill_taxonomy.py`?**
  _High betweenness centrality (0.048) - this node is a cross-community bridge._
- **Are the 27 inferred relationships involving `ParsedJob` (e.g. with `analyse_gaps()` and `_summary()`) actually correct?**
  _`ParsedJob` has 27 INFERRED edges - model-reasoned connections that need verification._
- **Should `review_resume` be split into smaller, more focused modules?**
  _Cohesion score 0.09988385598141696 - nodes in this community are weakly interconnected._
- **Why does `parse_resume()` connect `ParsedResume` to `review_resume`, `generate_questions`, `test_admin.py`, `match_batch`, `test_enhancements.py`, `test_matching.py`, `rank_candidates`, `main.py`, `resume_parser.py`, `analyse_gaps`, `extract_name`, `save_resume`, `re`, `_resolve_resume`, `skill_taxonomy.py`?**
  _High betweenness centrality (0.046) - this node is a cross-community bridge._