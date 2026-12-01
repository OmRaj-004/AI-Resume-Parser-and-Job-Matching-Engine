"""
Semantic candidate search.

A recruiter describes the person they need in their own words ("senior
backend engineer who has run Kubernetes in production and cares about
reliability") and this ranks the stored resumes by meaning rather than by
exact keywords.

Uses Sentence Transformers when available and falls back to a TF-IDF index, so
it works with no models installed.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import semantic
from . import skill_taxonomy as taxonomy

logger = logging.getLogger(__name__)

#: How much of the resume text is fed into the vector model. Keeps a batch
#: search fast without losing the signal that matters.
MAX_CHARS = 4000


class SearchCorpus:
    """An in-memory, searchable snapshot of the stored resumes."""

    def __init__(self, documents: Sequence[str], records: Sequence[Dict[str, Any]]):
        self.documents = list(documents)
        self.records = list(records)
        self._embeddings: Optional[List[List[float]]] = None
        self._index: Optional[semantic.TfidfIndex] = None

    def __len__(self) -> int:
        return len(self.documents)

    # -- scoring ---------------------------------------------------------

    def score(self, query: str) -> List[Tuple[int, float, str]]:
        """
        Score every document against ``query``.

        Returns ``[(index, score, backend), ...]`` in document order.
        """
        if not query.strip() or not self.documents:
            return []

        if self._embeddings is None:
            self._embeddings = semantic.embed_texts(self.documents)

        if self._embeddings:
            query_vector = semantic.embed_texts([query])
            if query_vector:
                scores = semantic.cosine_against_query(query_vector[0], self._embeddings)
                return [(i, s, "sentence-transformers") for i, s in enumerate(scores)]

        if self._index is None:
            self._index = semantic.TfidfIndex(self.documents)

        scores_map = dict(self._index.search(query, top_k=len(self.documents)))
        return [(i, scores_map.get(i, 0.0), "tf-idf") for i in range(len(self.documents))]

    def matched_terms(self, index: int, query: str, limit: int = 6) -> List[str]:
        """Query terms present in a document, for highlighting."""
        if self._index is None:
            self._index = semantic.TfidfIndex(self.documents)
        return self._index.matched_terms(index, query, limit=limit)

    # -- text extraction --------------------------------------------------

    @staticmethod
    def document_for(parsed_like: Dict[str, Any]) -> str:
        """
        Build the searchable text for one resume.

        Prefers the narrative parts a recruiter actually reads, then appends
        the skill list so named technologies still contribute.
        """
        parts: List[str] = []

        summary = parsed_like.get("summary") or ""
        if summary:
            parts.append(summary)

        experience = parsed_like.get("experience") or []
        for entry in experience[:6]:
            if isinstance(entry, dict):
                title = entry.get("title", "")
                company = entry.get("company", "")
                description = entry.get("description", "")
                header = " ".join(part for part in (title, company) if part)
                if header:
                    parts.append(header)
                if description:
                    parts.append(description[:400])

        skills = parsed_like.get("skill_display") or parsed_like.get("skills") or []
        if skills:
            parts.append(" ".join(str(skill) for skill in skills))

        if not parts:
            parts.append(str(parsed_like.get("raw_text", "")))

        return "\n".join(part for part in parts if part)[:MAX_CHARS]


def _highlight_terms(record: Dict[str, Any], terms: Iterable[str], limit: int = 6) -> List[str]:
    """
    Report which query terms are evidenced by the candidate's skills.

    Terms found as recognised skills are the strongest signal, so they are
    reported first.
    """
    terms = [term for term in terms if term][:limit]
    if not terms:
        return []

    candidate_skills = {str(s).lower() for s in (record.get("skill_display") or [])}
    out: List[str] = []
    for term in terms:
        canonical = taxonomy.canonicalize(term)
        label = taxonomy.display_name(canonical) if canonical else term
        out.append(
            {
                "term": term,
                "matched_as_skill": bool(canonical and taxonomy.display_name(canonical).lower() in candidate_skills),
                "display": label,
            }
        )
    return out


def search_candidates(
    query: str,
    corpus: SearchCorpus,
    limit: int = 10,
    min_score: float = 0.0,
    required_skills: Optional[Sequence[str]] = None,
    min_experience: Optional[float] = None,
    min_education_level: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Rank stored candidates against a natural-language query.

    Optional filters are applied *after* semantic scoring so a query that
    matches nothing returns nothing rather than silently returning weak results
    that happen to pass a filter.
    """
    query = (query or "").strip()
    if not query:
        return {
            "query": query,
            "backend": "none",
            "total_searched": len(corpus),
            "total_matched": 0,
            "results": [],
            "explanation": "Enter a description of the candidate you are looking for.",
        }

    required = [
        taxonomy.canonicalize(skill) or skill.lower()
        for skill in (required_skills or [])
        if skill
    ]

    scored = corpus.score(query)
    results: List[Dict[str, Any]] = []
    for index, score, backend in scored:
        record = corpus.records[index]

        # --- Hard filters ------------------------------------------------
        if min_score and score < min_score:
            continue

        skills = {str(s).lower() for s in (record.get("skill_display") or [])}
        canonical_present = {
            taxonomy.canonicalize(s) or str(s).lower()
            for s in (record.get("skills") or [])
        }
        if required:
            if not (set(required) & skills) and not (set(required) & canonical_present):
                continue

        experience = float(record.get("experience_years") or 0)
        if min_experience is not None and experience < min_experience:
            continue

        if min_education_level is not None:
            level = int(record.get("education_level") or 0)
            if level < min_education_level:
                continue

        # --- Why this matched --------------------------------------------
        terms = corpus.matched_terms(index, query)
        results.append(
            {
                "resume_id": record.get("id"),
                "filename": record.get("filename"),
                "name": record.get("name") or f"Candidate #{record.get('id')}",
                "email": record.get("email"),
                "location": record.get("location"),
                "relevance": round(score * 100, 1),
                "experience_years": experience,
                "education": record.get("education_label"),
                "skills": record.get("skill_display") or [],
                "skills_by_category": record.get("skills_by_category") or {},
                "summary": (record.get("summary") or "")[:280],
                "matched_terms": _highlight_terms(record, terms),
                "relevance_label": _relevance_label(score),
                "backend": backend,
            }
        )

    results.sort(key=lambda item: item["relevance"], reverse=True)
    top = results[:limit]

    return {
        "query": query,
        "backend": semantic.backend_name(),
        "total_searched": len(corpus),
        "total_matched": len(results),
        "filters_applied": {
            "required_skills": required,
            "min_experience": min_experience,
            "min_education_level": min_education_level,
            "min_score": min_score or None,
        },
        "results": top,
        "explanation": _explain(query, len(corpus), len(results), semantic.backend_name()),
    }


def _relevance_label(score: float) -> str:
    if score >= 0.6:
        return "Strong fit"
    if score >= 0.4:
        return "Good fit"
    if score >= 0.2:
        return "Partial fit"
    return "Weak fit"


def _explain(query: str, searched: int, matched: int, backend: str) -> str:
    if not searched:
        return "No resumes are stored yet. Upload a few candidates first."
    if not matched:
        return (
            f"None of the {searched} stored resume(s) matched this description "
            f"once the filters were applied."
        )
    engine = (
        "embedding similarity"
        if backend == "sentence-transformers"
        else "TF-IDF similarity (no embedding model installed)"
    )
    return (
        f"Ranked {searched} stored resume(s) by {engine}. "
        f"{matched} matched after filtering. Scores are relative relevance, not "
        f"a compatibility percentage."
    )


def suggest_queries(records: Sequence[Dict[str, Any]]) -> List[str]:
    """
    Offer example search phrasings, derived from what is actually in the pool.

    Better than hard-coded examples: these reflect the skills and roles present.
    """
    skill_counter: Dict[str, int] = {}
    for record in records:
        for skill in (record.get("skill_display") or []):
            key = str(skill)
            skill_counter[key] = skill_counter.get(key, 0) + 1

    if not skill_counter:
        return []

    top_skills = [skill for skill, _ in sorted(skill_counter.items(), key=lambda i: i[1], reverse=True)[:4]]

    suggestions = [
        f"Engineer with experience in {top_skills[0]} and {top_skills[1]}"
        if len(top_skills) > 1
        else f"Engineer with experience in {top_skills[0]}",
    ]
    if len(top_skills) > 2:
        suggestions.append(
            f"Someone who has worked with {', '.join(top_skills[:3])}"
        )

    # Prefer a role-like query when one is common in the pool.
    return suggestions[:3]