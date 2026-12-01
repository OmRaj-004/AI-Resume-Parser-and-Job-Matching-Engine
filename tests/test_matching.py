"""
Test suite for the matching engine.

These tests exercise the pure-Python layers only - no models, no network, no
database - so they run fast and deterministically anywhere.

Run with:  pytest -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config, matching_engine, skill_taxonomy as taxonomy
from backend.job_parser import ParsedJob, parse_job
from backend.resume_parser import ParsedResume, parse_resume


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------

SAMPLE_RESUME = """Sarah Chen
sarah.chen@email.com | (415) 555-0132 | San Francisco, CA
https://github.com/sarahchen | https://linkedin.com/in/sarahchen

PROFESSIONAL SUMMARY
Backend engineer with 6 years of experience building distributed systems and
data pipelines for high-traffic consumer products.

TECHNICAL SKILLS
Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS, Terraform, Redis, Git

WORK EXPERIENCE

Senior Backend Engineer, Stripe | Mar 2021 - Present
- Designed Python microservices handling 40k requests per second on AWS.
- Migrated a PostgreSQL primary to read replicas, cutting p99 latency 38%.
- Built CI/CD pipelines with Docker, Terraform and GitHub Actions.

Backend Engineer, Airbnb | Jun 2019 - Feb 2021
- Built Flask services and REST APIs used by 200 internal teams.
- Introduced Kubernetes for service orchestration and reduced deploy time 60%.

EDUCATION
Bachelor of Science in Computer Science
University of California, Berkeley, 2019

CERTIFICATIONS
AWS Certified Solutions Architect Associate
Certified Kubernetes Administrator
"""

SAMPLE_JOB = """Job Title: Senior Backend Engineer
Company: Nova Systems

About the role
We are looking for a Senior Backend Engineer to build scalable services.

Responsibilities
- Design and ship backend services in Python and FastAPI
- Operate containerized workloads on Kubernetes and AWS
- Own PostgreSQL schemas and query performance

Requirements
- 5+ years of professional experience
- Strong Python, FastAPI, PostgreSQL and Docker skills
- Experience with AWS and Terraform
- Bachelor's degree in Computer Science or equivalent

Preferred
- Kafka, GraphQL
"""


@pytest.fixture
def sample_resume() -> ParsedResume:
    return parse_resume(SAMPLE_RESUME.encode("utf-8"), "sarah_chen.txt")


@pytest.fixture
def job() -> ParsedJob:
    return parse_job(description=SAMPLE_JOB)


# --------------------------------------------------------------------------
# Skill taxonomy
# --------------------------------------------------------------------------


class TestTaxonomy:
    def test_extracts_known_skills(self):
        found = taxonomy.extract_skills("Experience with Python, Docker and AWS")
        assert "python" in found
        assert "docker" in found
        assert "aws" in found

    def test_ignores_substring_false_positives(self):
        """Short aliases must not match inside longer words."""
        # "go" must not match inside "google"; "r" not inside "for".
        found = taxonomy.extract_skills("Worked at Google Research for many years")
        assert "go" not in found
        assert "r" not in found

    def test_canonicalizes_aliases(self):
        assert taxonomy.canonicalize("ReactJS") == "react"
        assert taxonomy.canonicalize("postgres") == "postgresql"
        assert taxonomy.canonicalize("k8s") == "kubernetes"
        assert taxonomy.canonicalize("Node") == "node.js"

    def test_related_skills_are_symmetric_ish(self):
        # Postgres relates to MySQL in both directions.
        assert "mysql" in taxonomy.related_skills("postgresql")
        assert "postgresql" in taxonomy.related_skills("mysql")

    def test_education_levels(self):
        assert taxonomy.education_level("Bachelor of Science") == 3
        assert taxonomy.education_level("Master's degree") == 4
        assert taxonomy.education_level("PhD in Physics") == 5
        assert taxonomy.education_level("No degree mentioned") == 0

    def test_no_duplicate_keys_in_taxonomy_dicts(self):
        """
        A repeated dict key silently overrides the earlier entry.

        pyflakes flags these, but they are invisible at runtime: "graphql"
        defined under both Backend and Practice would just quietly keep the
        last one. Parse the source so the mistake cannot ship unnoticed.
        """
        import ast
        from pathlib import Path as _Path

        source = (_Path(taxonomy.__file__)).read_text(encoding="utf-8")
        tree = ast.parse(source)

        wanted = {"SKILL_DEFINITIONS", "SKILL_ALIASES", "RELATED_SKILLS"}
        checked = set()

        for node in ast.walk(tree):
            # Named assignments: NAME = {...} and NAME: T = {...}
            if isinstance(node, ast.Assign):
                value = node.value
                names = [t.id for t in node.targets if isinstance(t, ast.Name)]
                name = names[0] if names else None
            elif isinstance(node, ast.AnnAssign):
                value = node.value
                name = node.target.id if isinstance(node.target, ast.Name) else None
            else:
                continue

            if name not in wanted or not isinstance(value, ast.Dict):
                continue

            keys = [
                k.value
                for k in value.keys
                if isinstance(k, ast.Constant) and isinstance(k.value, str)
            ]
            duplicates = {k for k in keys if keys.count(k) > 1}
            assert not duplicates, f"Duplicate keys in {name}: {sorted(duplicates)}"
            checked.add(name)

        assert checked == wanted, f"did not inspect {wanted - checked}"

    def test_skills_have_a_single_stable_category(self):
        assert taxonomy.category_of("graphql") == "Backend"
        assert taxonomy.category_of("microservices") == "Backend"
        assert taxonomy.category_of("python") == "Language"

    def test_every_alias_points_at_a_real_skill(self):
        for alias, canonical in taxonomy.SKILL_ALIASES.items():
            assert canonical in taxonomy.SKILL_DEFINITIONS, (
                f"Alias '{alias}' points at unknown skill '{canonical}'"
            )

    def test_related_graph_has_no_dangling_entries(self):
        for skill, related in taxonomy.RELATED_SKILLS.items():
            assert skill in taxonomy.SKILL_DEFINITIONS, f"{skill} is not a known skill"
            for other in related:
                assert other in taxonomy.SKILL_DEFINITIONS, f"{other} is not a known skill"

    def test_prerequisites_are_not_treated_as_substitutes(self):
        """
        Docker is how you deploy, Kubernetes is how you orchestrate.

        Linking them would let a candidate with Docker-only experience partially
        satisfy a Kubernetes requirement, which overstates their ability.
        """
        not_substitutes = [
            ("docker", "kubernetes"),
            ("terraform", "kubernetes"),
            ("node.js", "graphql"),
            ("redis", "mongodb"),
            # Cloud hosting is not orchestration.
            ("aws", "kubernetes"),
        ]
        for tool, requirement in not_substitutes:
            assert requirement not in taxonomy.related_skills(tool), (
                f"{requirement} must not count as covered by {tool}"
            )

    def test_related_lookup_is_direct_only(self):
        """
        A one-way mention must not become a substitution claim.

        ``system design`` lists ``kubernetes``; that must not mean Kubernetes
        covers system design, nor that system design covers Kubernetes.
        """
        assert "kubernetes" not in taxonomy.related_skills("system design")
        assert "system design" in taxonomy.related_skills("kubernetes")

    def test_symmetric_pairs_still_work(self):
        """Genuine two-way transfers must survive the direct-only lookup."""
        assert "vue.js" in taxonomy.related_skills("react")
        assert "react" in taxonomy.related_skills("vue.js")
        assert "mysql" in taxonomy.related_skills("postgresql")
        assert "postgresql" in taxonomy.related_skills("mysql")


# --------------------------------------------------------------------------
# Resume parsing
# --------------------------------------------------------------------------


class TestResumeParser:
    def test_extracts_contact_details(self, sample_resume: ParsedResume):
        assert sample_resume.name == "Sarah Chen"
        assert sample_resume.email == "sarah.chen@email.com"
        assert sample_resume.phone is not None
        assert "linkedin.com/in/sarahchen" in " ".join(sample_resume.links)

    def test_extracts_skills(self, sample_resume: ParsedResume):
        for expected in ("python", "fastapi", "postgresql", "docker", "kubernetes", "aws", "terraform"):
            assert expected in sample_resume.skills, f"missing {expected}"

    def test_finds_sections(self, sample_resume: ParsedResume):
        for section in ("summary", "skills", "experience", "education", "certifications"):
            assert section in sample_resume.sections_found, f"section {section} not found"

    def test_computes_experience_years(self, sample_resume: ParsedResume):
        # 2019-06 -> present is roughly 6-7 years, and the summary states 6.
        assert sample_resume.total_experience_years >= 6.0
        assert sample_resume.total_experience_years <= 8.0

    def test_extracts_education(self, sample_resume: ParsedResume):
        assert sample_resume.highest_education_level == 3
        assert sample_resume.education_label == "Bachelor's"

    def test_extracts_experience_entries(self, sample_resume: ParsedResume):
        assert len(sample_resume.experience) >= 2
        titles = " ".join(entry.title for entry in sample_resume.experience).lower()
        assert "engineer" in titles

    def test_rejects_empty_document(self):
        from backend.resume_parser import DocumentParseError

        with pytest.raises(DocumentParseError):
            parse_resume(b"", "empty.txt")

    def test_name_prefers_first_line_over_ner(self):
        """
        NER can label a skill phrase as a person ("Machine Learning").

        The first line is a far stronger signal, so it must win.
        """
        parsed = parse_resume(
            b"""PRIYA SHAH
priya.shah@email.com

PROFESSIONAL SUMMARY
Machine learning engineer with 5 years of experience in deep learning and NLP.

TECHNICAL SKILLS
Python, PyTorch, TensorFlow, Machine Learning
""",
            "priya.txt",
        )
        assert parsed.name == "PRIYA SHAH"

    def test_name_rejects_section_heading(self):
        parsed = parse_resume(
            b"""PROFESSIONAL SUMMARY
Engineer with backend experience.

TECHNICAL SKILLS
Python, Docker
""",
            "anon.txt",
        )
        assert parsed.name != "PROFESSIONAL SUMMARY"
        assert parsed.name != "Technical Skills"

    def test_name_strips_merged_contact_line(self):
        parsed = parse_resume(
            b"""Jordan Patel
jordan@patel.dev | (415) 555-0100 | Austin, TX

SKILLS
React, TypeScript
""",
            "jordan.txt",
        )
        assert parsed.name == "Jordan Patel"

    def test_rejects_unsupported_extension(self):
        from backend.resume_parser import DocumentParseError

        with pytest.raises(DocumentParseError):
            parse_resume(b"data", "resume.exe")


# --------------------------------------------------------------------------
# Job parsing
# --------------------------------------------------------------------------


class TestJobParser:
    def test_extracts_title(self, job: ParsedJob):
        assert job.title == "Senior Backend Engineer"

    def test_detects_seniority(self, job: ParsedJob):
        assert job.seniority == "Senior"

    def test_extracts_required_skills(self, job: ParsedJob):
        for expected in ("python", "fastapi", "postgresql", "docker", "kubernetes", "aws", "terraform"):
            assert expected in job.required_skills, f"missing {expected}"

    def test_extracts_min_experience(self, job: ParsedJob):
        assert job.min_experience_years == 5.0

    def test_extracts_education(self, job: ParsedJob):
        assert job.required_education_level == 3

    def test_preferred_skills_are_separate(self, job: ParsedJob):
        assert "kafka" in job.preferred_skills
        assert "kafka" not in job.required_skills

    def test_explicit_fields_override_text(self):
        parsed = parse_job(
            description=SAMPLE_JOB,
            required_skills=["Rust"],
            min_experience_years=2,
        )
        assert parsed.min_experience_years == 2.0
        assert "rust" in parsed.required_skills

    def test_handles_empty_input(self):
        parsed = parse_job()
        assert parsed.title == "Untitled role"
        assert parsed.required_skills == []

    def test_mentoring_others_does_not_lower_seniority(self):
        """"Mentor junior engineers" must not make the role a Junior one."""
        parsed = parse_job(
            title="Backend Engineer",
            description=(
                "About the role\n"
                "- Mentor junior engineers and participate in code review\n"
                "- 5+ years of professional engineering experience\n"
            ),
        )
        assert parsed.seniority != "Junior"

    def test_title_seniority_wins(self):
        assert parse_job(title="Senior Data Engineer").seniority == "Senior"
        assert parse_job(title="Junior Developer").seniority == "Junior"
        assert parse_job(title="Principal Architect").seniority == "Principal"


# --------------------------------------------------------------------------
# Matching engine
# --------------------------------------------------------------------------


class TestMatchingEngine:
    def test_weights_sum_to_one(self):
        weights = matching_engine.validate_weights()
        assert abs(sum(weights.values()) - 1.0) < 1e-9

    def test_rejects_weights_that_do_not_sum_to_one(self):
        with pytest.raises(ValueError):
            matching_engine.validate_weights({"skills": 0.5, "experience": 0.9})

    def test_strong_candidate_scores_high(self, sample_resume: ParsedResume, job: ParsedJob):
        result = matching_engine.match(sample_resume, job)
        assert result.score >= 75, f"expected a strong match, got {result.score}"
        assert result.verdict in ("Excellent match", "Strong match")

    def test_poor_candidate_scores_low(self, job: ParsedJob):
        weak = parse_resume(
            b"""John Roe
john@example.com

SUMMARY
Marketing coordinator focused on print advertising and event planning.

SKILLS
Microsoft Excel, PowerPoint, Canva, Copywriting

EXPERIENCE
Marketing Coordinator, Local Agency | Jan 2018 - Present
- Ran print campaigns and managed social media scheduling.

EDUCATION
Bachelor of Arts in Marketing, 2018
""",
            "john_roe.txt",
        )
        result = matching_engine.match(weak, job)
        assert result.score < 55, f"expected a weak match, got {result.score}"
        assert result.verdict in ("Partial match", "Weak match")

    def test_experience_increases_score(self, job: ParsedJob):
        junior = parse_resume(SAMPLE_RESUME.encode(), "j.txt")
        junior.total_experience_years = 1.0

        senior = parse_resume(SAMPLE_RESUME.encode(), "s.txt")
        senior.total_experience_years = 12.0

        assert (
            matching_engine.match(senior, job).score
            > matching_engine.match(junior, job).score
        )

    def test_more_skills_increases_score(self, sample_resume: ParsedResume, job: ParsedJob):
        partial = parse_resume(
            b"""Alex Doe
alex@example.com
SUMMARY
Software developer.
SKILLS
Python, HTML, CSS
EXPERIENCE
Developer, Startup | Jan 2020 - Present
EDUCATION
Bachelor of Science, 2019
""",
            "alex.txt",
        )
        assert (
            matching_engine.match(sample_resume, job).score
            > matching_engine.match(partial, job).score
        )

    def test_related_skill_earns_partial_credit(self, job: ParsedJob):
        """A candidate with MySQL only should partially satisfy a PostgreSQL need."""
        candidate = parse_resume(SAMPLE_RESUME.encode(), "r.txt")

        # Remove the exact PostgreSQL match so the related-skill path is the
        # only way this requirement can be satisfied. Mutating raw_text does not
        # re-run skill extraction, so MySQL is added explicitly.
        candidate.skills = [s for s in candidate.skills if s != "postgresql"]
        candidate.skills.append("mysql")
        candidate.raw_text = candidate.raw_text.replace("PostgreSQL", "MySQL")
        assert "mysql" in candidate.skills
        assert "postgresql" not in candidate.skills

        result = matching_engine.match(candidate, job)
        related = [item for item in result.related_skills if "MySQL" in item]
        assert related, "MySQL should be reported as covering PostgreSQL"

        requirement = next(r for r in result.requirements if r.skill == "postgresql")
        assert requirement.matched_via == "related"
        assert requirement.matched is True
        assert requirement.related_skill == "MySQL"

    def test_related_skill_scores_below_exact_match(self, sample_resume: ParsedResume, job: ParsedJob):
        """Partial credit must score lower than an exact match."""
        partial = parse_resume(SAMPLE_RESUME.encode(), "r.txt")
        partial.skills = [s for s in partial.skills if s != "postgresql"]
        partial.skills.append("mysql")
        partial.raw_text = partial.raw_text.replace("PostgreSQL", "MySQL")

        assert (
            matching_engine.match(sample_resume, job).score
            > matching_engine.match(partial, job).score
        )

    def test_missing_skill_is_reported(self, job: ParsedJob):
        blank = parse_resume(SAMPLE_RESUME.encode(), "r.txt")
        blank.skills = ["python"]
        blank.raw_text = "Python only."

        result = matching_engine.match(blank, job)
        missing = result.missing_skills
        assert "PostgreSQL" in missing
        assert "Kubernetes" in missing
        assert all(r.matched_via == "missing"
                   for r in result.requirements if r.display in missing)

    def test_every_component_is_explainable(self, sample_resume: ParsedResume, job: ParsedJob):
        result = matching_engine.match(sample_resume, job)
        assert len(result.components) == 5
        for component in result.components:
            assert component.explanation, f"{component.name} has no explanation"
            assert 0.0 <= component.score <= 1.0
            assert component.weight > 0

    def test_component_contributions_sum_to_score(self, sample_resume: ParsedResume, job: ParsedJob):
        result = matching_engine.match(sample_resume, job)
        total = sum(c.contribution for c in result.components) * 100
        assert abs(total - result.score) < 0.15, f"{total} != {result.score}"

    def test_evidence_is_evidence(self, sample_resume: ParsedResume, job: ParsedJob):
        """Every matched requirement should quote a real resume line."""
        result = matching_engine.match(sample_resume, job)
        matched = [r for r in result.requirements if r.matched_via == "exact"]
        assert matched
        for requirement in matched:
            assert requirement.evidence, f"no evidence for {requirement.skill}"
            # The quoted line must genuinely come from the resume.
            fragment = requirement.evidence.split("...")[0][:40].lower()
            assert fragment in sample_resume.raw_text.lower()

    def test_verdict_thresholds(self):
        assert matching_engine.classify(90) == "Excellent match"
        assert matching_engine.classify(75) == "Strong match"
        assert matching_engine.classify(60) == "Good match"
        assert matching_engine.classify(45) == "Partial match"
        assert matching_engine.classify(20) == "Weak match"

    def test_recommendations_are_actionable(self, sample_resume: ParsedResume, job: ParsedJob):
        result = matching_engine.match(sample_resume, job)
        assert result.recommendations
        assert all(len(text) > 15 for text in result.recommendations)

    def test_handles_job_with_no_requirements(self, sample_resume: ParsedResume):
        bare = parse_job(title="Intern")
        result = matching_engine.match(sample_resume, bare)
        # Must not divide by zero.
        assert 0.0 <= result.score <= 100.0

    def test_handles_empty_resume(self, job: ParsedJob):
        empty = ParsedResume(filename="empty.txt", raw_text="")
        result = matching_engine.match(empty, job)
        assert result.score < 50


# --------------------------------------------------------------------------
# Ranking
# --------------------------------------------------------------------------


class TestRanking:
    def test_orders_by_score_descending(self, job: ParsedJob):
        strong = parse_resume(SAMPLE_RESUME.encode(), "strong.txt")
        weak = parse_resume(
            b"""Sam Doe
sam@example.com
SUMMARY
Accountant.
SKILLS
Excel, QuickBooks
EXPERIENCE
Accountant, Firm | Jan 2019 - Present
EDUCATION
Bachelor of Accounting, 2019
""",
            "weak.txt",
        )

        ranked = matching_engine.rank_candidates([
            (weak, matching_engine.match(weak, job)),
            (strong, matching_engine.match(strong, job)),
        ])

        assert ranked[0]["rank"] == 1
        assert ranked[0]["candidate"]["name"] == "Sarah Chen"
        assert ranked[0]["score"] >= ranked[1]["score"]

    def test_handles_empty_input(self):
        assert matching_engine.rank_candidates([]) == []

    def test_includes_candidate_metadata(self, job: ParsedJob):
        candidate_resume = parse_resume(SAMPLE_RESUME.encode(), "r.txt")
        ranked = matching_engine.rank_candidates([
            (candidate_resume, matching_engine.match(candidate_resume, job))
        ])
        candidate = ranked[0]["candidate"]
        assert candidate["name"] == "Sarah Chen"
        assert "python" in [s.lower() for s in candidate["skills"]]


# --------------------------------------------------------------------------
# Semantic fallback
# --------------------------------------------------------------------------


class TestSemantic:
    def test_tfidf_finds_shared_topics(self):
        from backend.semantic import tfidf_similarity

        similar = tfidf_similarity(
            "Senior Python backend engineer with Docker and Kubernetes experience",
            "We need a backend engineer skilled in Python, Docker and Kubernetes",
        )
        unrelated = tfidf_similarity(
            "Senior Python backend engineer with Docker and Kubernetes experience",
            "Marketing coordinator managing print advertising campaigns",
        )
        assert similar > unrelated
        assert 0.0 <= similar <= 1.0

    def test_handles_empty_input(self):
        from backend.semantic import similarity, tfidf_similarity

        assert tfidf_similarity("", "") == 0.0
        assert similarity("", "text") == 0.0

    def test_splits_sentences(self):
        from backend.semantic import split_sentences

        text = "This is a sufficiently long sentence for testing. " \
               "Here is another reasonably long sentence to be split correctly."
        fragments = split_sentences(text)
        assert len(fragments) >= 2


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------


class TestConfig:
    def test_weights_match_config_module(self):
        assert config.WEIGHT_SKILLS == config.SCORE_WEIGHTS["skills"]
        assert config.WEIGHT_SEMANTIC == config.SCORE_WEIGHTS["semantic"]


# --------------------------------------------------------------------------
# Database persistence
# --------------------------------------------------------------------------


@pytest.fixture
def db_session(tmp_path, monkeypatch):
    """An isolated SQLite session per test."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend import database as db

    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    db.Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


class TestPersistence:
    def test_round_trip_resume(self, db_session, sample_resume: ParsedResume):
        from backend import database as db

        record = db.save_resume(db_session, sample_resume)
        db_session.commit()

        loaded = db.get_resume(db_session, record.id)
        assert loaded is not None
        assert loaded.name == "Sarah Chen"
        assert "python" in loaded.skill_list
        assert loaded.experience_years == sample_resume.total_experience_years
        assert loaded.to_dict()["education_label"] == "Bachelor's"

    def test_identical_jobs_are_reused(self, db_session):
        """Analysing the same posting twice must not create a duplicate job."""
        from backend import database as db

        first = db.save_job(db_session, parse_job(title="Backend Engineer", description="Python and Docker."))
        db_session.commit()
        assert first.id is not None

        found = db.find_identical_job(db_session, "Backend Engineer", "Python and Docker.")
        assert found is not None and found.id == first.id

        different = db.find_identical_job(db_session, "Frontend Engineer", "React.")
        assert different is None

    def test_cascade_delete_removes_matches(self, db_session, sample_resume: ParsedResume, job: ParsedJob):
        from backend import database as db

        resume_record = db.save_resume(db_session, sample_resume)
        job_record = db.save_job(db_session, job)
        result = matching_engine.match(sample_resume, job)
        db.save_match(db_session, result, resume_record.id, job_record.id, rank=1)
        db_session.commit()

        assert db.delete_resume(db_session, resume_record.id) is True
        db_session.commit()
        assert db.get_resume(db_session, resume_record.id) is None
        assert db.matches_for_job(db_session, job_record.id) == []

    def test_resume_filters(self, db_session, sample_resume: ParsedResume):
        from backend import database as db

        db.save_resume(db_session, sample_resume)
        db_session.commit()

        assert len(db.list_resumes(db_session, skill="python")) == 1
        assert len(db.list_resumes(db_session, skill="cobol")) == 0
        assert len(db.list_resumes(db_session, search="sarah")) == 1
        assert len(db.list_resumes(db_session, min_experience=99)) == 0
        assert len(db.list_resumes(db_session, min_education_level=4)) == 0
        assert len(db.list_resumes(db_session, min_education_level=3)) == 1

    def test_stage_validation(self, db_session, sample_resume: ParsedResume, job: ParsedJob):
        from backend import database as db

        resume_record = db.save_resume(db_session, sample_resume)
        job_record = db.save_job(db_session, job)
        match_record = db.save_match(
            db_session, matching_engine.match(sample_resume, job), resume_record.id, job_record.id
        )
        db_session.commit()

        updated = db.update_stage(db_session, match_record.id, "interview", notes="probe skills")
        db_session.commit()
        assert updated.stage == "interview"
        assert updated.notes == "probe skills"

        with pytest.raises(ValueError):
            db.update_stage(db_session, match_record.id, "hired")

    def test_analytics_counts(self, db_session, sample_resume: ParsedResume, job: ParsedJob):
        from backend import database as db

        resume_record = db.save_resume(db_session, sample_resume)
        job_record = db.save_job(db_session, job)
        db.save_match(db_session, matching_engine.match(sample_resume, job), resume_record.id, job_record.id)
        db_session.commit()

        stats = db.analytics(db_session)
        assert stats["total_resumes"] == 1
        assert stats["total_jobs"] == 1
        assert stats["total_matches"] == 1
        assert stats["average_score"] > 0
        assert any(row["skill"] == "python" for row in stats["top_skills"])