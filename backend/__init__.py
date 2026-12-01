"""
AI Resume Parser & Job Matching Engine - backend package.

Layering:

    config          tunable constants and score weights
    skill_taxonomy  canonical skills, aliases, related-skill graph
    semantic        embedding / TF-IDF similarity service
    resume_parser   document text extraction + field extraction
    job_parser      job description parsing
    matching_engine weighted, explainable scoring (no I/O, no web deps)
    database        SQLAlchemy persistence
    schemas         Pydantic HTTP contract
    main            FastAPI routes

``matching_engine`` depends only on the parsers and ``semantic``, so it can be
reused from a CLI or test without touching the database or the web layer.
"""

__version__ = "1.0.0"