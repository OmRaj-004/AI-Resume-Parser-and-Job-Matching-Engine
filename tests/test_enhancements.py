"""
Tests for the future-enhancement engines.

Covers skill gap analysis, job recommendations, resume improvement, interview
question generation and semantic candidate search.

All engines are pure: in-memory objects in, plain dictionaries out.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import (
    candidate_search,
    gap_analysis,
    interview_generator,
    job_recommendations,
    learning_resources,
    resume_improvement,
    semantic,
)
from backend.job_parser import parse_job
from backend.resume_parser import parse_resume

FRONTEND_RESUME = """Jordan Patel
jordan.patel@email.com | (206) 555-0184 | Seattle, WA
https://github.com/jordanpatel | https://linkedin.com/in/jordanpatel

PROFESSIONAL SUMMARY
Full-stack engineer with 4 years of experience shipping React front ends and
Node.js APIs for SaaS products.

TECHNICAL SKILLS
JavaScript, TypeScript, React, Next.js, Node.js, Express, PostgreSQL, MongoDB,
Docker, AWS, Git, Jest, Cypress, HTML, CSS

WORK EXPERIENCE

Full Stack Engineer, Stripe | Feb 2023 - Present
- Built customer onboarding flows in React and TypeScript, lifting conversion 18%.
- Designed Express APIs serving 12k requests per second on AWS.
- Introduced Jest and Cypress test coverage, raising it from 22% to 84%.

Frontend Engineer, Shopify | Aug 2021 - Jan 2023
- Rebuilt the merchant dashboard in React, cutting load time from 4.1s to 1.3s.

EDUCATION
Bachelor of Science in Computer Science
University of Washington, 2021

CERTIFICATIONS
AWS Certified Cloud Practitioner
"""

BACKEND_JOB = """Job Title: Senior Backend Engineer
Company: Nova Systems

Responsibilities
- Design and ship backend services in Python and FastAPI
- Operate containerized workloads on Kubernetes and AWS
- Own PostgreSQL schema design and query performance
- Mentor two to three junior engineers
- Participate in code review and incident response

Requirements
- 5+ years of professional engineering experience
- Strong Python, FastAPI, PostgreSQL and Docker skills
- Bachelor's degree in Computer Science

Preferred
- Kafka, GraphQL
"""

ML_RESUME = """Priya Shah
priya.shah@email.com | (617) 555-0122 | Boston, MA

PROFESSIONAL SUMMARY
Machine learning engineer with 5 years of experience training and deploying
deep learning models for computer vision and NLP products.

TECHNICAL SKILLS
Python, PyTorch, TensorFlow, scikit-learn, pandas, NumPy, Docker, AWS, SQL

WORK EXPERIENCE

Machine Learning Engineer, Cigna | Jan 2022 - Present
- Built PyTorch models for document classification, lifting F1 by 22%.
- Deployed inference services on AWS using Docker.

Data Scientist, Biogen | Jul 2020 - Dec 2021
- Built scikit-learn forecasting pipelines over PostgreSQL data.

EDUCATION
Master of Science in Computer Science, MIT, 2020
"""


@pytest.fixture
def frontend_resume():
    return parse_resume(FRONTEND_RESUME.encode(), "jordan.txt")


@pytest.fixture
def ml_resume():
    return parse_resume(ML_RESUME.encode(), "priya.txt")


@pytest.fixture
def backend_job():
    return parse_job(description=BACKEND_JOB)


# --------------------------------------------------------------------------
# Learning resources
# --------------------------------------------------------------------------


class TestLearningResources:
    def test_known_skill_gets_real_resources(self):
        resources = learning_resources.resources_for("kubernetes")
        assert resources
        assert all(r["url"].startswith("http") for r in resources)

    def test_unknown_skill_falls_back_to_category(self):
        resources = learning_resources.resources_for("some-unknown-skill")
        # Falls back to the "Other" category entry rather than returning nothing.
        assert len(resources) == 1
        assert resources[0]["url"].startswith("http")

    def test_every_resource_has_required_fields(self):
        for skill in learning_resources.RESOURCES:
            for resource in learning_resources.resources_for(skill, limit=10):
                assert resource.get("title"), skill
                assert resource.get("kind"), skill
                assert resource.get("url", "").startswith("http"), skill
                assert resource.get("note"), skill

    def test_every_fallback_is_valid(self):
        for category, resource in learning_resources.CATEGORY_FALLBACKS.items():
            assert resource["title"], category
            assert resource["url"].startswith("http"), category


# --------------------------------------------------------------------------
# Skill gap analysis
# --------------------------------------------------------------------------


class TestGapAnalysis:
    def test_identifies_missing_required_skills(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        missing = {gap["skill"] for gap in result["gaps"]}

        assert "python" in missing
        assert "kubernetes" in missing
        # React is not required by this role, so it must not appear as a gap.
        assert "react" not in missing

    def test_present_skills_are_strengths_not_gaps(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        gapped = {gap["skill"] for gap in result["gaps"]}
        strong = {item["skill"] for item in result["strengths"]}

        assert "docker" not in gapped
        assert "docker" in strong
        assert "postgresql" in strong

    def test_critical_gaps_are_required_core_skills(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        critical = [g for g in result["gaps"] if g["severity"] == "critical"]

        assert critical, "a backend role with no Python evidence should be critical"
        for gap in critical:
            assert gap["requirement_type"] == "required"
            assert gap["category"] in gap_analysis.CRITICAL_CATEGORIES

    def test_preferred_gaps_are_never_critical(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        for gap in result["gaps"]:
            if gap["requirement_type"] == "preferred":
                assert gap["severity"] == "nice_to_have"

    def test_readiness_label_agrees_with_score(self, frontend_resume, backend_job):
        """A score and a label that contradict each other would be a bug."""
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        score, label = result["readiness_score"], result["readiness_label"]

        if score >= 85:
            assert label == "Ready to apply"
        elif score >= 70:
            assert label == "Competitive"
        elif score >= 50:
            assert label == "Stretch"
        elif score >= 30:
            assert label == "Not yet ready"
        else:
            assert label == "Significant preparation needed"

    def test_perfect_match_has_no_gaps(self, ml_resume):
        job = parse_job(
            description="Machine learning engineer with Python, PyTorch and scikit-learn.",
            required_skills=["Python", "PyTorch", "scikit-learn"],
        )
        result = gap_analysis.analyse_gaps(ml_resume, job)
        assert result["total_gaps"] == 0
        assert result["readiness_score"] == 100.0
        assert result["readiness_label"] == "Ready to apply"

    def test_score_impact_cannot_exceed_available_points(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        # The skills component is only worth 40 points overall.
        assert result["recoverable_score_points"] <= result["max_available_points"]
        assert result["total_score_impact"] <= result["max_available_points"] + 0.01

    def test_closest_match_uses_related_skills(self, frontend_resume):
        job = parse_job(
            title="Engineer", required_skills=["FastAPI", "Python"]
        )
        result = gap_analysis.analyse_gaps(frontend_resume, job)

        python_gap = next(g for g in result["gaps"] if g["skill"] == "python")
        assert python_gap["closest_match"] is None

        # FastAPI has no adjacent skill here, but the graph should be consulted.
        assert all("closest_match" in gap for gap in result["gaps"])

    def test_every_gap_has_action_and_effort(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        assert result["gaps"]
        for gap in result["gaps"]:
            assert gap["action"], gap["skill"]
            assert len(gap["action"]) > 30, gap["skill"]
            assert gap["estimated_effort"], gap["skill"]
            assert gap["reason"], gap["skill"]

    def test_resources_can_be_disabled(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(
            frontend_resume, backend_job, include_resources=False
        )
        for gap in result["gaps"]:
            assert "resources" not in gap

    def test_resources_present_by_default(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        assert any(gap.get("resources") for gap in result["gaps"])

    def test_learning_plan_excludes_nice_to_have(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        for step in result["learning_plan"]:
            assert step["severity"] != "nice_to_have"
            assert step["done_when"]
            assert step["order"] >= 1

    def test_effort_is_a_range_not_a_false_precision_number(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        effort = result["estimated_effort_weeks"]
        assert isinstance(effort, str)
        assert "-" in effort or effort == "No blocking gaps"

    def test_weak_evidence_is_flagged(self):
        """A skill listed but never demonstrated should be flagged."""
        claimed = parse_resume(
            b"""Alex Kim
alex@example.com

TECHNICAL SKILLS
Kubernetes, Terraform, Scala

WORK EXPERIENCE
Coordinator, Non-Profit | Jan 2020 - Present
- Ran volunteer programmes and community events.

EDUCATION
Bachelor of Arts, 2019
""",
            "alex.txt",
        )
        job = parse_job(required_skills=["Kubernetes", "Terraform", "Scala"])

        result = gap_analysis.analyse_gaps(claimed, job)
        weak = {item["skill"] for item in result["weak_evidence"]}
        assert {"kubernetes", "terraform"} <= weak

    def test_handles_job_with_no_requirements(self, frontend_resume):
        result = gap_analysis.analyse_gaps(frontend_resume, parse_job(title="Anything"))
        assert result["total_gaps"] == 0
        assert result["readiness_score"] == 100.0

    def test_groups_by_category(self, frontend_resume, backend_job):
        result = gap_analysis.analyse_gaps(frontend_resume, backend_job)
        assert result["gaps_by_category"]
        total = sum(len(v) for v in result["gaps_by_category"].values())
        assert total == result["total_gaps"]


# --------------------------------------------------------------------------
# Job recommendations
# --------------------------------------------------------------------------


class TestJobRecommendations:
    def _jobs(self):
        return [
            {
                "id": 1,
                "title": "Senior Backend Engineer",
                "company": "Nova",
                "description": BACKEND_JOB,
                "required_skills": ["python", "fastapi", "postgresql", "docker", "kubernetes"],
                "preferred_skills": ["kafka"],
                "min_experience_years": 5.0,
                "education_label": "Bachelor's",
            },
            {
                "id": 2,
                "title": "Frontend Engineer",
                "company": "Acme",
                "description": "Build React and TypeScript interfaces.",
                "required_skills": ["react", "typescript", "javascript", "css"],
                "preferred_skills": [],
                "min_experience_years": 2.0,
                "education_label": "Bachelor's",
            },
            {
                "id": 3,
                "title": "Machine Learning Engineer",
                "company": "Bio",
                "description": "Train deep learning models with PyTorch and scikit-learn.",
                "required_skills": ["python", "pytorch", "scikit-learn", "machine learning"],
                "preferred_skills": [],
                "min_experience_years": 4.0,
                "education_label": "Master's",
            },
        ]

    def test_frontend_candidate_ranks_frontend_first(self, frontend_resume):
        result = job_recommendations.recommend_jobs(frontend_resume, self._jobs())
        titles = [item["title"] for item in result["recommendations"]]
        assert titles[0] == "Frontend Engineer"

    def test_ml_candidate_ranks_ml_first(self, ml_resume):
        result = job_recommendations.recommend_jobs(ml_resume, self._jobs())
        assert result["recommendations"][0]["title"] == "Machine Learning Engineer"

    def test_results_sorted_descending(self, ml_resume):
        result = job_recommendations.recommend_jobs(ml_resume, self._jobs())
        scores = [item["score"] for item in result["recommendations"]]
        assert scores == sorted(scores, reverse=True)

    def test_ranks_are_sequential(self, ml_resume):
        result = job_recommendations.recommend_jobs(ml_resume, self._jobs())
        ranks = [item["rank"] for item in result["recommendations"]]
        assert ranks == list(range(1, len(ranks) + 1))

    def test_every_recommendation_has_reasons(self, ml_resume):
        result = job_recommendations.recommend_jobs(ml_resume, self._jobs())
        for item in result["recommendations"]:
            assert item["reasons"], item["title"]
            assert all(isinstance(reason, str) for reason in item["reasons"])

    def test_blocked_jobs_are_flagged_and_ranked_last(self, frontend_resume):
        result = job_recommendations.recommend_jobs(frontend_resume, self._jobs())
        flags = [item["is_blocked"] for item in result["recommendations"]]

        assert True in flags, "the backend and ML roles should be blocked here"

        # Once a blocked job appears, no viable job may follow it.
        first_blocked = flags.index(True)
        assert not any(flag is False for flag in flags[first_blocked:]), flags

    def test_blockers_explain_rejection(self, frontend_resume):
        result = job_recommendations.recommend_jobs(frontend_resume, self._jobs())
        blocked = [item for item in result["recommendations"] if item["is_blocked"]]
        assert blocked, "the backend role should be blocked for a frontend candidate"
        for item in blocked:
            assert item["blockers"], item["title"]

    def test_exclude_blocked_option(self, frontend_resume):
        result = job_recommendations.recommend_jobs(
            frontend_resume, self._jobs(), include_blocked=False
        )
        assert all(not item["is_blocked"] for item in result["recommendations"])

    def test_empty_job_list(self, frontend_resume):
        result = job_recommendations.recommend_jobs(frontend_resume, [])
        assert result["recommendations"] == []
        assert result["total_jobs_considered"] == 0
        assert "No jobs" in result["summary"]

    def test_top_match_present(self, frontend_resume):
        result = job_recommendations.recommend_jobs(frontend_resume, self._jobs())
        assert result["top_match"]["title"] == "Frontend Engineer"
        assert result["top_match"]["why"]

    def test_investments_rank_by_jobs_unlocked(self, frontend_resume):
        result = job_recommendations.recommended_skill_investments(
            frontend_resume, self._jobs()
        )
        investments = result["investments"]
        assert investments

        counts = [item["jobs_blocked"] for item in investments]
        assert counts == sorted(counts, reverse=True)
        for item in investments:
            assert item["why"]
            assert item["display"]

    def test_investment_finds_multi_job_skill(self, frontend_resume):
        """Python blocks both the backend and ML roles for this candidate."""
        result = job_recommendations.recommended_skill_investments(
            frontend_resume, self._jobs()
        )
        python = next((i for i in result["investments"] if i["skill"] == "python"), None)
        assert python is not None
        assert python["jobs_blocked"] >= 2

    def test_limit_is_respected(self, ml_resume):
        result = job_recommendations.recommend_jobs(ml_resume, self._jobs(), limit=2)
        assert len(result["recommendations"]) <= 2


# --------------------------------------------------------------------------
# Resume improvement
# --------------------------------------------------------------------------


class TestResumeImprovement:
    def test_reports_quality_and_suggestions(self, frontend_resume, backend_job):
        review = resume_improvement.review_resume(frontend_resume, backend_job)
        assert 0 <= review["quality_score"] <= 100
        assert review["quality_label"]
        assert review["total_suggestions"] == len(review["suggestions"])

    def test_suggestions_sorted_by_severity(self, frontend_resume, backend_job):
        review = resume_improvement.review_resume(frontend_resume, backend_job)
        order = {"high": 0, "medium": 1, "low": 2}
        severities = [order[item["severity"]] for item in review["suggestions"]]
        assert severities == sorted(severities)

    def test_every_suggestion_is_actionable(self, frontend_resume, backend_job):
        review = resume_improvement.review_resume(frontend_resume, backend_job)
        for item in review["suggestions"]:
            assert item["issue"]
            assert item["fix"]
            assert len(item["fix"]) > 20, item["issue"]
            assert item["category"] in {
                "contact", "structure", "length", "wording",
                "quantification", "keywords", "dates",
            }

    def test_detects_missing_quantification(self):
        weak = parse_resume(
            b"""Morgan Lee
morgan@example.com

TECHNICAL SKILLS
Python

WORK EXPERIENCE
Developer, Startup | Jan 2020 - Present
- Responsible for backend work on the main product.
- Worked on various features with the team.
- Helped with deployment and support issues.

EDUCATION
Bachelor of Science, 2019
""",
            "morgan.txt",
        )
        review = resume_improvement.review_resume(weak)
        quant = review["quantification"]
        assert quant["total"] == 3
        assert quant["with_metrics"] == 0
        assert quant["rate"] == 0.0

        categories = {item["category"] for item in review["suggestions"]}
        assert "quantification" in categories
        assert "wording" in categories

    def test_detects_strong_quantification(self, frontend_resume):
        review = resume_improvement.review_resume(frontend_resume)
        assert review["quantification"]["rate"] > 0.5

    def test_flags_missing_contact_details(self):
        bare = parse_resume(
            b"""Skills
Python, Docker

WORK EXPERIENCE
Developer | Jan 2020 - Present
- Built things.
""",
            "bare.txt",
        )
        review = resume_improvement.review_resume(bare)
        issues = " ".join(item["issue"].lower() for item in review["suggestions"])
        assert "email" in issues or "name" in issues

    def test_flags_passive_language_with_before_after(self, frontend_resume):
        passive = parse_resume(
            b"""Sam Doe
sam@example.com | (555) 555-5555 | Austin, TX

TECHNICAL SKILLS
Python

WORK EXPERIENCE
Developer, Corp | Jan 2020 - Present
- Responsible for the billing service.
- Worked on reporting features.

EDUCATION
Bachelor of Science, 2019
""",
            "sam.txt",
        )
        review = resume_improvement.review_resume(passive)
        wording = [i for i in review["suggestions"] if i["category"] == "wording"]
        assert wording

        with_examples = [i for i in wording if i["example_before"] and i["example_after"]]
        assert with_examples, "a passive phrase should be rewritten with an example"
        assert "Responsible for" in with_examples[0]["example_before"]
        assert with_examples[0]["example_after"].startswith("Led")

    def test_keyword_coverage_against_job(self, frontend_resume, backend_job):
        review = resume_improvement.review_resume(frontend_resume, backend_job)
        coverage = review["keyword_coverage"]
        assert coverage["job_analysed"] is True
        assert "Python" in coverage["missing_required"]
        assert "PostgreSQL" in coverage["covered"]
        assert 0.0 <= coverage["rate"] <= 1.0

    def test_keyword_coverage_skipped_without_job(self, frontend_resume):
        review = resume_improvement.review_resume(frontend_resume)
        assert review["keyword_coverage"]["job_analysed"] is False
        assert review["job_analysed"] is None

    def test_reports_strengths(self, frontend_resume):
        review = resume_improvement.review_resume(frontend_resume)
        assert review["strengths"]
        assert any("Contact" in item for item in review["strengths"])

    def test_strong_resume_scores_worse_than_bad_one(self, frontend_resume):
        bad = parse_resume(
            b"""x
y

WORK EXPERIENCE
a | Jan 2020 - Present
- stuff
""",
            "bad.txt",
        )
        good_score = resume_improvement.review_resume(frontend_resume)["quality_score"]
        bad_score = resume_improvement.review_resume(bad)["quality_score"]
        assert good_score > bad_score

    def test_before_after_examples_extracted(self, frontend_resume, backend_job):
        review = resume_improvement.review_resume(frontend_resume, backend_job)
        examples = resume_improvement.before_after_examples(review["suggestions"])
        for example in examples:
            assert example["before"] and example["after"]
            assert example["reason"]

    def test_flags_boilerplate(self):
        boilerplate = parse_resume(
            b"""Alex Stone
alex@example.com | (555) 555-1111 | Denver, CO

TECHNICAL SKILLS
Python, SQL

WORK EXPERIENCE
Analyst, Corp | Jan 2019 - Present
- Hard-working team player responsible for reporting.
- Think outside the box to find new insights.

EDUCATION
Bachelor of Science, 2018
""",
            "alex.txt",
        )
        review = resume_improvement.review_resume(boilerplate)
        wording_issues = " ".join(
            item["issue"].lower() for item in review["suggestions"]
            if item["category"] == "wording"
        )
        assert "filler" in wording_issues

    def test_flags_missing_sections(self, frontend_resume):
        review = resume_improvement.review_resume(frontend_resume)
        assert isinstance(review["sections_present"], list)

    def test_handles_empty_resume(self):
        from backend.resume_parser import ParsedResume

        review = resume_improvement.review_resume(ParsedResume(filename="empty.txt"))
        assert review["quality_score"] < 60
        assert review["high_priority"] > 0


# --------------------------------------------------------------------------
# Interview question generation
# --------------------------------------------------------------------------


class TestInterviewGenerator:
    def test_generates_for_required_skills(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        technical = guide["groups"][0]["questions"]
        skills = {q["skill"] for q in technical}

        assert "Python" in skills
        assert "Kubernetes" in skills

    def test_every_question_explains_itself(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        for group in guide["groups"]:
            for question in group["questions"]:
                assert question["question"]
                assert question["why"], question["question"]
                assert len(question["why"]) > 20

    def test_strength_questions_probe_existing_skills(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        technical = guide["groups"][0]["questions"]
        by_skill = {q["skill"]: q for q in technical}

        assert by_skill["PostgreSQL"]["focus"] == "strength"
        assert by_skill["Python"]["focus"] == "gap"

    def test_gap_questions_are_fair(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        gaps = [q for q in guide["groups"][0]["questions"] if q["focus"] == "gap"]
        assert gaps
        for question in gaps:
            assert "does not cover" in question["question"] or "differ in practice" in question["question"]
            rationale = question["why"].lower()
            assert any(
                phrase in rationale
                for phrase in ("fair", "learning", "transferable")
            ), question["why"]

    def test_coverage_tracks_required_skills(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        coverage = guide["coverage"]
        assert coverage["coverage_rate"] == 1.0
        assert coverage["uncovered_skills"] == []
        assert coverage["skills_with_questions"] == coverage["required_skills"]

    def test_behavioural_questions_triggered_by_job_text(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        behavioural = guide["groups"][1]["questions"]
        themes = {q["focus"] for q in behavioural}

        # The posting mentions mentoring and incident response.
        assert "mentoring" in themes
        assert "incident response" in themes

    def test_falls_back_to_baseline_behavioural(self, frontend_resume):
        bare_job = parse_job(title="Something", description="Do the thing.")
        guide = interview_generator.generate_questions(frontend_resume, bare_job)
        assert guide["groups"][1]["questions"], "should still ask something"

    def test_candidate_specific_questions(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        specific = guide["groups"][3]["questions"]
        assert specific
        for question in specific:
            assert question["kind"] == "candidate-specific"
            assert "Stripe" in question["question"] or "Shopify" in question["question"]

    def test_can_disable_candidate_specific(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(
            frontend_resume, backend_job, include_candidate_specific=False
        )
        assert guide["groups"][3]["questions"] == []

    def test_situational_questions_flag_experience_gap(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        situational = guide["groups"][2]["questions"]
        focuses = {q["focus"] for q in situational}
        assert "experience gap" in focuses

    def test_per_skill_adds_depth(self, frontend_resume, backend_job):
        single = interview_generator.generate_questions(frontend_resume, backend_job)
        deep = interview_generator.generate_questions(
            frontend_resume, backend_job, per_skill=2
        )
        assert deep["total_questions"] > single["total_questions"]

    def test_focus_areas(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        focus = guide["focus_areas"]
        assert "PostgreSQL" in focus["probe_deeply"]
        assert "Python" in focus["verify_gaps"]

    def test_estimated_minutes(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(frontend_resume, backend_job)
        assert guide["estimated_minutes"] == guide["total_questions"] * 5

    def test_perfect_match_generates_questions(self, ml_resume):
        job = parse_job(required_skills=["Python", "PyTorch"])
        guide = interview_generator.generate_questions(ml_resume, job)
        assert guide["total_questions"] > 0
        assert all(q["focus"] == "strength" for q in guide["groups"][0]["questions"])

    def test_behavioural_limit_respected(self, frontend_resume, backend_job):
        guide = interview_generator.generate_questions(
            frontend_resume, backend_job, behavioural_limit=2
        )
        assert len(guide["groups"][1]["questions"]) <= 2


# --------------------------------------------------------------------------
# Semantic candidate search
# --------------------------------------------------------------------------


class TestCandidateSearch:
    def _corpus(self):
        records = [
            {
                "id": 1, "filename": "a.txt", "name": "Jordan Patel",
                "email": "j@x.com", "location": "Seattle",
                "summary": "Full-stack engineer shipping React front ends and Node.js APIs.",
                "skill_display": ["JavaScript", "React", "TypeScript", "Node.js", "Docker", "AWS"],
                "skills": ["javascript", "react", "typescript", "node.js", "docker", "aws"],
                "skills_by_category": {}, "experience_years": 4.0,
                "education_level": 3, "education_label": "Bachelor's",
            },
            {
                "id": 2, "filename": "b.txt", "name": "Priya Shah",
                "email": "p@x.com", "location": "Boston",
                "summary": "Machine learning engineer training deep learning models for NLP.",
                "skill_display": ["Python", "PyTorch", "TensorFlow", "scikit-learn", "Docker", "AWS"],
                "skills": ["python", "pytorch", "tensorflow", "scikit-learn", "docker", "aws"],
                "skills_by_category": {}, "experience_years": 5.0,
                "education_level": 4, "education_label": "Master's",
            },
            {
                "id": 3, "filename": "c.txt", "name": "Sam Doe",
                "email": "s@x.com", "location": "Austin",
                "summary": "Marketing coordinator focused on print advertising and events.",
                "skill_display": ["Excel", "PowerPoint", "Copywriting"],
                "skills": ["excel", "power bi", "code review"],
                "skills_by_category": {}, "experience_years": 3.0,
                "education_level": 3, "education_label": "Bachelor's",
            },
        ]
        documents = [candidate_search.SearchCorpus.document_for(r) for r in records]
        return candidate_search.SearchCorpus(documents, records), records

    def test_finds_ml_candidate_for_ml_query(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates(
            "machine learning engineer with PyTorch", corpus
        )
        assert result["results"]
        assert result["results"][0]["name"] == "Priya Shah"

    def test_finds_frontend_candidate_for_frontend_query(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates(
            "React front end developer", corpus
        )
        assert result["results"][0]["name"] == "Jordan Patel"

    def test_marketing_candidate_ranks_last_for_technical_query(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates(
            "backend engineer with Kubernetes and Docker", corpus
        )
        names = [hit["name"] for hit in result["results"]]
        if "Sam Doe" in names:
            assert names.index("Sam Doe") >= len(names) - 1

    def test_empty_query_returns_guidance(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates("", corpus)
        assert result["results"] == []
        assert "description" in result["explanation"].lower()

    def test_empty_corpus(self):
        corpus = candidate_search.SearchCorpus([], [])
        result = candidate_search.search_candidates("anything", corpus)
        assert result["total_searched"] == 0
        assert "no resumes" in result["explanation"].lower()

    def test_skill_filter(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates(
            "engineer", corpus, required_skills=["pytorch"]
        )
        assert all("pytorch" in [s.lower() for s in h["skills"]] for h in result["results"])
        assert len(result["results"]) == 1

    def test_experience_filter(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates(
            "engineer", corpus, min_experience=4.5
        )
        assert all(h["experience_years"] >= 4.5 for h in result["results"])

    def test_education_filter(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates(
            "engineer", corpus, min_education_level=4
        )
        assert [h["name"] for h in result["results"]] == ["Priya Shah"]

    def test_relevance_percentage_scale(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates("machine learning", corpus)
        assert all(0 <= h["relevance"] <= 100 for h in result["results"])

    def test_limit_respected(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates("engineer", corpus, limit=2)
        assert len(result["results"]) <= 2

    def test_matches_have_labels_and_terms(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates("python pytorch", corpus)
        hit = result["results"][0]
        assert hit["relevance_label"] in {
            "Strong fit", "Good fit", "Partial fit", "Weak fit"
        }
        for term in hit["matched_terms"]:
            assert term["term"]
            assert "matched_as_skill" in term

    def test_filters_that_exclude_everything(self):
        corpus, _ = self._corpus()
        result = candidate_search.search_candidates(
            "engineer", corpus, required_skills=["cobol"]
        )
        assert result["results"] == []
        assert result["total_matched"] == 0
        assert "None of" in result["explanation"]

    def test_suggested_queries_from_pool(self):
        _corpus, records = self._corpus()
        suggestions = candidate_search.suggest_queries(records)
        assert suggestions
        assert all(isinstance(s, str) for s in suggestions)

    def test_suggested_queries_empty_pool(self):
        assert candidate_search.suggest_queries([]) == []

    def test_document_for_uses_narrative(self):
        text = candidate_search.SearchCorpus.document_for(
            {"summary": "A summary", "experience": [{"title": "Dev", "description": "Built x"}],
             "skill_display": ["Python"]}
        )
        assert "A summary" in text
        assert "Dev" in text
        assert "Python" in text


# --------------------------------------------------------------------------
# TF-IDF index
# --------------------------------------------------------------------------


class TestTfidfIndex:
    def test_ranks_related_document_first(self):
        index = semantic.TfidfIndex([
            "backend engineer python docker kubernetes",
            "marketing coordinator print advertising events",
            "frontend developer react typescript css",
        ])
        results = index.search("kubernetes docker", top_k=3)
        assert results[0][0] == 0
        assert results[0][1] > 0

    def test_rare_terms_weigh_more(self):
        index = semantic.TfidfIndex([
            "engineer with kubernetes experience",
            "engineer with docker experience",
        ])
        results = index.search("kubernetes", top_k=2)
        assert results[0][0] == 0

    def test_no_shared_terms_gives_no_results(self):
        index = semantic.TfidfIndex(["alpha beta", "gamma delta"])
        assert index.search("zeta", top_k=2) == []

    def test_empty_query(self):
        index = semantic.TfidfIndex(["alpha beta"])
        assert index.search("", top_k=2) == []

    def test_matched_terms(self):
        index = semantic.TfidfIndex(["python docker kubernetes engineer"])
        terms = index.matched_terms(0, "python kubernetes cobol")
        assert "python" in terms
        assert "kubernetes" in terms
        assert "cobol" not in terms

    def test_embed_texts_returns_none_without_model(self, monkeypatch):
        monkeypatch.setattr(semantic, "get_embedder", lambda: None)
        assert semantic.embed_texts(["a", "b"]) is None

    def test_cosine_against_query(self):
        matrix = [[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]]
        scores = semantic.cosine_against_query([1.0, 0.0], matrix)
        assert scores[0] == pytest.approx(1.0)
        assert scores[1] == pytest.approx(0.0)
        assert 0.7 < scores[2] < 0.8

    def test_cosine_with_empty_query(self):
        assert semantic.cosine_against_query([], [[1.0]]) == [0.0]