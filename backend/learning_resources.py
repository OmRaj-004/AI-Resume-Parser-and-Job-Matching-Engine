"""
Curated learning resources for the skill gap analysis.

Maps a canonical skill (see :mod:`backend.skill_taxonomy`) to a short list of
genuine, freely accessible learning materials, plus per-category fallbacks for
skills with no specific entry.

Only stable, well-known documentation and course URLs are listed - no invented
links, no paywalled-only material.
"""

from __future__ import annotations

from typing import Dict, List

from . import skill_taxonomy as taxonomy

# Each resource is (title, kind, url, note).
Resource = Dict[str, str]

RESOURCES: Dict[str, List[Resource]] = {
    # --- Languages ---------------------------------------------------------
    "python": [
        {"title": "The Official Python Tutorial", "kind": "Documentation", "url": "https://docs.python.org/3/tutorial/", "note": "Start here; covers the language end to end."},
        {"title": "Real Python", "kind": "Article", "url": "https://realpython.com/", "note": "Practical, in-depth Python guides."},
    ],
    "javascript": [
        {"title": "MDN JavaScript Guide", "kind": "Documentation", "url": "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide", "note": "The reference for language behaviour."},
        {"title": "javascript.info", "kind": "Course", "url": "https://javascript.info/", "note": "Best free structured JS course."},
    ],
    "typescript": [
        {"title": "TypeScript Handbook", "kind": "Documentation", "url": "https://www.typescriptlang.org/docs/handbook/intro.html", "note": "The official language guide."},
    ],
    "java": [
        {"title": "Java Tutorials (Oracle)", "kind": "Documentation", "url": "https://docs.oracle.com/en/java/javase/tutorial/", "note": "The canonical Java tutorial."},
    ],
    "c++": [
        {"title": "learncpp.com", "kind": "Course", "url": "https://www.learncpp.com/", "note": "Comprehensive, browser-based, free."},
    ],
    "c#": [
        {"title": ".NET C# Guide", "kind": "Documentation", "url": "https://learn.microsoft.com/en-us/dotnet/csharp/", "note": "Official language guide."},
    ],
    "go": [
        {"title": "A Tour of Go", "kind": "Documentation", "url": "https://go.dev/tour/", "note": "Interactive introduction."},
        {"title": "Effective Go", "kind": "Documentation", "url": "https://go.dev/doc/effective_go", "note": "Idiomatic patterns to read once you know the syntax."},
    ],
    "rust": [
        {"title": "The Rust Programming Language", "kind": "Book", "url": "https://doc.rust-lang.org/book/", "note": "The official book, free online."},
    ],
    "sql": [
        {"title": "SQLBolt", "kind": "Course", "url": "https://sqlbolt.com/", "note": "Interactive SQL in 30 minutes."},
    ],
    "bash": [
        {"title": "Bash Guide", "kind": "Documentation", "url": "https://mywiki.wooledge.org/BashGuide", "note": "Practical shell scripting reference."},
    ],
    "r": [
        {"title": "R for Data Science (2e)", "kind": "Book", "url": "https://r4ds.hadley.nz/", "note": "Free online edition."},
    ],

    # --- Frontend ----------------------------------------------------------
    "react": [
        {"title": "React Learn", "kind": "Documentation", "url": "https://react.dev/learn", "note": "Interactive tutorial straight from the React team."},
        {"title": "React Docs (legacy guide)", "kind": "Documentation", "url": "https://reactjs.org/docs/getting-started.html", "note": "Detailed conceptual reference."},
    ],
    "vue.js": [
        {"title": "Vue Introduction Guide", "kind": "Documentation", "url": "https://vuejs.org/guide/introduction.html", "note": "Official step-by-step guide."},
    ],
    "angular": [
        {"title": "Angular Tutorial", "kind": "Documentation", "url": "https://angular.dev/tutorial", "note": "Builds a real application."},
    ],
    "next.js": [
        {"title": "Next.js Documentation", "kind": "Documentation", "url": "https://nextjs.org/docs", "note": "App Router, data fetching, deployment."},
    ],
    "html": [
        {"title": "MDN HTML Guide", "kind": "Documentation", "url": "https://developer.mozilla.org/en-US/docs/Web/HTML", "note": "The HTML reference."},
    ],
    "css": [
        {"title": "MDN CSS Guide", "kind": "Documentation", "url": "https://developer.mozilla.org/en-US/docs/Web/CSS", "note": "Including layout and flexbox/grid."},
    ],
    "sass": [
        {"title": "Sass Documentation", "kind": "Documentation", "url": "https://sass-lang.com/documentation/", "note": "Official usage guide."},
    ],
    "tailwind css": [
        {"title": "Tailwind CSS Docs", "kind": "Documentation", "url": "https://tailwindcss.com/docs", "note": "Utility-first framework reference."},
    ],

    # --- Backend -----------------------------------------------------------
    "node.js": [
        {"title": "Node.js Learn", "kind": "Documentation", "url": "https://nodejs.org/en/learn", "note": "Official guides for the runtime."},
    ],
    "express": [
        {"title": "Express Routing Guide", "kind": "Documentation", "url": "https://expressjs.com/en/guide/routing.html", "note": "Start with routing, then middleware."},
    ],
    "nestjs": [
        {"title": "NestJS Documentation", "kind": "Documentation", "url": "https://docs.nestjs.com/", "note": "Progressive Node.js framework."},
    ],
    "django": [
        {"title": "Django Tutorial", "kind": "Documentation", "url": "https://docs.djangoproject.com/en/stable/intro/tutorial01/", "note": "Builds a working application."},
    ],
    "flask": [
        {"title": "Flask Quickstart", "kind": "Documentation", "url": "https://flask.palletsprojects.com/en/stable/quickstart/", "note": "Shortest path to a running app."},
    ],
    "fastapi": [
        {"title": "FastAPI Tutorial", "kind": "Documentation", "url": "https://fastapi.tiangolo.com/tutorial/", "note": "Includes type hints, auth and deployment."},
    ],
    "spring": [
        {"title": "Spring Boot Guides", "kind": "Documentation", "url": "https://spring.io/guides", "note": "Official getting-started guides."},
    ],
    ".net": [
        {"title": "Microsoft Learn for .NET", "kind": "Course", "url": "https://learn.microsoft.com/en-us/dotnet/", "note": "Free guided learning paths."},
    ],
    "rest api": [
        {"title": "REST API Tutorial", "kind": "Course", "url": "https://restfulapi.net/", "note": "Resource-oriented design fundamentals."},
    ],
    "graphql": [
        {"title": "GraphQL Learn", "kind": "Documentation", "url": "https://graphql.org/learn/", "note": "Official introduction and schema design."},
    ],
    "microservices": [
        {"title": "Microservices.io", "kind": "Article", "url": "https://microservices.io/", "note": "Patterns, trade-offs and failure modes."},
    ],
    "system design": [
        {"title": "System Design Primer", "kind": "Article", "url": "https://github.com/donnemartin/system-design-primer", "note": "Covers scaling, caching, databases and queues."},
    ],

    # --- Databases ---------------------------------------------------------
    "postgresql": [
        {"title": "PostgreSQL Tutorial", "kind": "Documentation", "url": "https://www.postgresql.org/docs/current/tutorial.html", "note": "Official, SQL-first."},
    ],
    "mysql": [
        {"title": "MySQL Reference Manual", "kind": "Documentation", "url": "https://dev.mysql.com/doc/", "note": "Official reference."},
    ],
    "mongodb": [
        {"title": "MongoDB Manual", "kind": "Documentation", "url": "https://www.mongodb.com/docs/manual/", "note": "Query language and aggregation framework."},
    ],
    "redis": [
        {"title": "Redis Docs", "kind": "Documentation", "url": "https://redis.io/docs/latest/", "note": "Data structures and caching patterns."},
    ],
    "sqlite": [
        {"title": "SQLite Tutorial", "kind": "Course", "url": "https://www.sqlitetutorial.com/", "note": "Simple, browser-friendly SQL."},
    ],
    "elasticsearch": [
        {"title": "Elasticsearch Guide", "kind": "Documentation", "url": "https://www.elastic.co/guide/en/elasticsearch/reference/current/index.html", "note": "Mappings, queries and relevance."},
    ],
    "snowflake": [
        {"title": "Snowflake Documentation", "kind": "Documentation", "url": "https://docs.snowflake.com/en/user-guide", "note": "Warehouses, roles and query tuning."},
    ],
    "bigquery": [
        {"title": "BigQuery Documentation", "kind": "Documentation", "url": "https://cloud.google.com/bigquery/docs/introduction", "note": "Warehouse SQL and cost control."},
    ],

    # --- Cloud & DevOps ----------------------------------------------------
    "aws": [
        {"title": "AWS Documentation", "kind": "Documentation", "url": "https://docs.aws.amazon.com/", "note": "Service-by-service reference."},
        {"title": "AWS Skill Builder", "kind": "Course", "url": "https://skillbuilder.aws/", "note": "Free guided courses and labs."},
    ],
    "azure": [
        {"title": "Microsoft Learn for Azure", "kind": "Course", "url": "https://learn.microsoft.com/en-us/azure/", "note": "Free learning paths with labs."},
    ],
    "gcp": [
        {"title": "Google Cloud Documentation", "kind": "Documentation", "url": "https://cloud.google.com/docs", "note": "Product docs and architecture guides."},
        {"title": "Google Cloud Skills Boost", "kind": "Course", "url": "https://www.cloudskillsboost.google/", "note": "Free labs in a real console."},
    ],
    "docker": [
        {"title": "Docker Get Started", "kind": "Documentation", "url": "https://docs.docker.com/get-started/", "note": "Includes the guided workshop."},
    ],
    "kubernetes": [
        {"title": "Kubernetes Basics", "kind": "Documentation", "url": "https://kubernetes.io/docs/tutorials/kubernetes-basics/", "note": "The official 90-minute tutorial."},
    ],
    "terraform": [
        {"title": "Terraform Tutorials", "kind": "Documentation", "url": "https://developer.hashicorp.com/terraform/tutorials", "note": "Provider workflow and state management."},
    ],
    "ansible": [
        {"title": "Ansible Documentation", "kind": "Documentation", "url": "https://docs.ansible.com/ansible/latest/", "note": "Playbooks, roles and inventories."},
    ],
    "jenkins": [
        {"title": "Jenkins Handbook", "kind": "Documentation", "url": "https://www.jenkins.io/doc/book/", "note": "Pipelines as code."},
    ],
    "github actions": [
        {"title": "GitHub Actions Documentation", "kind": "Documentation", "url": "https://docs.github.com/en/actions", "note": "Workflow syntax and runners."},
    ],
    "ci/cd": [
        {"title": "GitHub Actions Documentation", "kind": "Documentation", "url": "https://docs.github.com/en/actions", "note": "A practical way to learn the pipeline model."},
    ],
    "linux": [
        {"title": "Missing Semester (MIT)", "kind": "Course", "url": "https://missing.csail.mit.edu/", "note": "Shell, tooling, debugging, security."},
    ],
    "nginx": [
        {"title": "NGINX Documentation", "kind": "Documentation", "url": "https://nginx.org/en/docs/", "note": "Configuration and reverse proxying."},
    ],
    "prometheus": [
        {"title": "Prometheus Getting Started", "kind": "Documentation", "url": "https://prometheus.io/docs/getting_started/", "note": "Scrape, query, alert."},
    ],

    # --- Data & ML ---------------------------------------------------------
    "machine learning": [
        {"title": "Kaggle Learn: Machine Learning", "kind": "Course", "url": "https://www.kaggle.com/learn/machine-learning", "note": "Short, practical, with notebooks."},
        {"title": "scikit-learn Tutorials", "kind": "Documentation", "url": "https://scikit-learn.org/stable/tutorials/index.html", "note": "Classical ML with worked examples."},
    ],
    "deep learning": [
        {"title": "PyTorch Tutorials", "kind": "Documentation", "url": "https://pytorch.org/tutorials/", "note": "Hands-on neural network building."},
        {"title": "DeepLearning.AI Short Courses", "kind": "Course", "url": "https://www.deeplearning.ai/short-courses/", "note": "One-hour practical courses."},
    ],
    "pytorch": [
        {"title": "PyTorch Tutorials", "kind": "Documentation", "url": "https://pytorch.org/tutorials/", "note": "The official beginner path."},
    ],
    "tensorflow": [
        {"title": "TensorFlow Tutorials", "kind": "Documentation", "url": "https://www.tensorflow.org/tutorials", "note": "Official guides."},
    ],
    "scikit-learn": [
        {"title": "scikit-learn User Guide", "kind": "Documentation", "url": "https://scikit-learn.org/stable/user_guide.html", "note": "Model selection and evaluation."},
    ],
    "pandas": [
        {"title": "pandas Getting Started", "kind": "Documentation", "url": "https://pandas.pydata.org/docs/getting_started/index.html", "note": "Indexing, grouping and reshaping."},
    ],
    "numpy": [
        {"title": "NumPy User Guide", "kind": "Documentation", "url": "https://numpy.org/doc/stable/user/", "note": "Arrays, broadcasting, linear algebra."},
    ],
    "nlp": [
        {"title": "NLTK Book", "kind": "Book", "url": "https://www.nltk.org/book/", "note": "Classic introductory NLP text."},
        {"title": "spaCy Usage Guide", "kind": "Documentation", "url": "https://spacy.io/usage", "note": "Production-grade NLP pipelines."},
    ],
    "llm": [
        {"title": "HuggingFace Learn", "kind": "Course", "url": "https://huggingface.co/learn", "note": "Free NLP and LLM courses."},
    ],
    "transformers": [
        {"title": "HuggingFace Transformers Docs", "kind": "Documentation", "url": "https://huggingface.co/docs/transformers/index", "note": "Model loading and fine-tuning."},
    ],
    "rag": [
        {"title": "HuggingFace LLM Course", "kind": "Course", "url": "https://huggingface.co/learn/llm-course", "note": "Includes retrieval-augmented generation."},
    ],
    "vector search": [
        {"title": "Pinecone Learn", "kind": "Course", "url": "https://www.pinecone.io/learn/", "note": "Embeddings and vector index concepts."},
    ],
    "data analysis": [
        {"title": "Kaggle Learn: Data Analysis", "kind": "Course", "url": "https://www.kaggle.com/learn/data-analysis", "note": "Pandas-based notebook walkthrough."},
    ],
    "data engineering": [
        {"title": "Apache Spark Docs", "kind": "Documentation", "url": "https://spark.apache.org/docs/latest/", "note": "Distributed processing fundamentals."},
    ],
    "spark": [
        {"title": "Apache Spark Documentation", "kind": "Documentation", "url": "https://spark.apache.org/docs/latest/", "note": "RDDs, DataFrames, SQL."},
    ],
    "airflow": [
        {"title": "Airflow Documentation", "kind": "Documentation", "url": "https://airflow.apache.org/docs/apache-airflow/stable/index.html", "note": "Orchestration and DAG authoring."},
    ],
    "kafka": [
        {"title": "Kafka Documentation", "kind": "Documentation", "url": "https://kafka.apache.org/documentation/", "note": "Topics, partitions and consumer groups."},
    ],
    "tableau": [
        {"title": "Tableau Public", "kind": "Tool", "url": "https://public.tableau.com/", "note": "Free desktop trial and public gallery."},
    ],
    "power bi": [
        {"title": "Power BI Learning Path", "kind": "Course", "url": "https://learn.microsoft.com/en-us/training/powerplatform/power-bi/", "note": "Microsoft Learn modules."},
    ],
    "excel": [
        {"title": "Microsoft Excel Training", "kind": "Course", "url": "https://support.microsoft.com/en-us/excel", "note": "Official guides and templates."},
    ],

    # --- Testing -----------------------------------------------------------
    "pytest": [
        {"title": "pytest Documentation", "kind": "Documentation", "url": "https://docs.pytest.org/en/stable/", "note": "Fixtures, parametrisation, plugins."},
    ],
    "jest": [
        {"title": "Jest Documentation", "kind": "Documentation", "url": "https://jestjs.io/docs/getting-started", "note": "Matchers, mocks, async testing."},
    ],
    "cypress": [
        {"title": "Cypress Docs", "kind": "Documentation", "url": "https://docs.cypress.io/", "note": "End-to-end testing fundamentals."},
    ],
    "playwright": [
        {"title": "Playwright Docs", "kind": "Documentation", "url": "https://playwright.dev/docs/intro", "note": "Cross-browser automation."},
    ],
    "selenium": [
        {"title": "Selenium Documentation", "kind": "Documentation", "url": "https://www.selenium.dev/documentation/", "note": "WebDriver basics."},
    ],

    # --- Practices ---------------------------------------------------------
    "git": [
        {"title": "Pro Git", "kind": "Book", "url": "https://git-scm.com/book/en/v2", "note": "Free, authoritative, complete."},
    ],
    "agile": [
        {"title": "Scrum Guide", "kind": "Documentation", "url": "https://scrumguides.org/scrum-guide.html", "note": "The definitive short reference."},
    ],
    "scrum": [
        {"title": "Scrum Guide", "kind": "Documentation", "url": "https://scrumguides.org/scrum-guide.html", "note": "Roles, events and artefacts."},
    ],
    "tdd": [
        {"title": "Martin Fowler: Test-Driven Development", "kind": "Article", "url": "https://martinfowler.com/bliki/TestDrivenDevelopment.html", "note": "The technique explained."},
    ],
    "code review": [
        {"title": "Google Engineering Practices: Code Review", "kind": "Article", "url": "https://google.github.io/eng-practices/review/", "note": "What good review looks like."},
    ],
    "oop": [
        {"title": "Refactoring Guru: Design Patterns", "kind": "Article", "url": "https://refactoring.guru/design-patterns", "note": "Patterns with worked examples."},
    ],
}


# Per-category fallbacks for skills with no dedicated entry.
CATEGORY_FALLBACKS: Dict[str, Resource] = {
    "Language": {"title": "MDN Web Docs", "kind": "Documentation", "url": "https://developer.mozilla.org/en-US/", "note": "Language and web platform reference."},
    "Frontend": {"title": "MDN Web Docs: CSS & HTML", "kind": "Documentation", "url": "https://developer.mozilla.org/en-US/docs/Web", "note": "Standards-based web reference."},
    "Backend": {"title": "roadmap.sh Backend", "kind": "Article", "url": "https://roadmap.sh/backend", "note": "A structured backend learning path."},
    "Database": {"title": "Use The Index, Luke", "kind": "Article", "url": "https://use-the-index-luke.com/", "note": "SQL indexing and query performance."},
    "Cloud & DevOps": {"title": "roadmap.sh DevOps", "kind": "Article", "url": "https://roadmap.sh/devops", "note": "A structured DevOps learning path."},
    "Data & ML": {"title": "Kaggle Learn", "kind": "Course", "url": "https://www.kaggle.com/learn", "note": "Short practical data and ML courses."},
    "Mobile": {"title": "roadmap.sh Mobile", "kind": "Article", "url": "https://roadmap.sh", "note": "Structured mobile learning paths."},
    "Practice": {"title": "roadmap.sh", "kind": "Article", "url": "https://roadmap.sh", "note": "Structured engineering practice paths."},
    "Testing": {"title": "Martin Fowler: Testing", "kind": "Article", "url": "https://martinfowler.com/testing/", "note": "A catalogue of testing articles."},
    "Other": {"title": "roadmap.sh", "kind": "Article", "url": "https://roadmap.sh", "note": "Find a structured path for this skill."},
}


def resources_for(canonical_skill: str, limit: int = 3) -> List[Resource]:
    """
    Return learning resources for a canonical skill.

    Falls back to the skill's category when the skill has no dedicated entry,
    so a gap always comes with somewhere to go.
    """
    canonical = canonical_skill or ""

    specific = RESOURCES.get(canonical)
    if specific:
        return specific[:limit]

    alias_target = taxonomy.SKILL_ALIASES.get(canonical)
    if alias_target and alias_target in RESOURCES:
        return RESOURCES[alias_target][:limit]

    fallback = CATEGORY_FALLBACKS.get(taxonomy.category_of(canonical))
    return [fallback] if fallback else []


def effort_for(severity: str) -> str:
    """A rough, honest time-to-competence estimate per severity."""
    return {
        "critical": "4-8 weeks of focused study plus a demonstrable project",
        "important": "2-4 weeks of focused study plus a small project",
        "nice_to_have": "A few days of reading and one practical exercise",
    }.get(severity, "A few days of focused study")