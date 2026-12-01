"""
Semantic similarity service.

Primary engine: Sentence Transformers (local, no API keys).
Fallback engine: a pure-Python TF-IDF cosine similarity.

Both engines expose the same interface, so the matching engine never needs to
know which one is active. Models load lazily on first use and every failure is
contained - the application must remain usable with no models installed at all.
"""

from __future__ import annotations

import importlib.util
import logging
import math
import re
import threading
from collections import Counter
from typing import Dict, List, Optional, Sequence, Tuple

from . import config

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_MODEL_STATE: Dict[str, object] = {
    "embedder": None,       # SentenceTransformer
    "embedder_loaded": False,
    "embedder_error": None,
    "spacy": None,
    "spacy_loaded": False,
    "spacy_error": None,
}


# --------------------------------------------------------------------------
# Status reporting (used by /api/health)
# --------------------------------------------------------------------------


def _module_installed(name: str) -> bool:
    """Cheap check for whether a package is importable, without importing it."""
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def _spacy_model_installed() -> bool:
    """Check the spaCy pipeline is present without paying the load cost."""
    if not _module_installed("spacy"):
        return False
    try:
        import spacy.util

        return spacy.util.is_package(config.SPACY_MODEL)
    except Exception:  # pragma: no cover - environment dependent
        return False


def model_status() -> dict:
    """
    Report which ML backends are installed, loaded, and usable.

    ``installed`` is checked without importing so the health endpoint stays
    fast; ``loaded`` reflects whether the model is already in memory. A
    backend that is installed but not loaded is still fully functional - it
    simply has not been triggered yet.
    """
    embedder_installed = _module_installed("sentence_transformers")
    spacy_installed = _spacy_model_installed()

    return {
        "sentence_transformers": {
            "installed": embedder_installed,
            "loaded": bool(_MODEL_STATE["embedder_loaded"]),
            "model": config.EMBEDDING_MODEL,
            "error": _MODEL_STATE["embedder_error"],
        },
        "spacy": {
            "installed": spacy_installed,
            "loaded": bool(_MODEL_STATE["spacy_loaded"]),
            "model": config.SPACY_MODEL,
            "error": _MODEL_STATE["spacy_error"],
        },
        "active_semantic_backend": (
            "sentence-transformers" if _MODEL_STATE["embedder"] is not None else "tf-idf"
        ),
        "fallback": "tf-idf",
    }


# --------------------------------------------------------------------------
# Sentence Transformers
# --------------------------------------------------------------------------


def get_embedder():
    """Return the shared SentenceTransformer instance, or ``None``."""
    if _MODEL_STATE["embedder"] is not None:
        return _MODEL_STATE["embedder"]

    with _LOCK:
        if _MODEL_STATE["embedder"] is not None:
            return _MODEL_STATE["embedder"]
        try:
            from sentence_transformers import SentenceTransformer

            logger.info("Loading sentence-transformers model %s", config.EMBEDDING_MODEL)
            _MODEL_STATE["embedder"] = SentenceTransformer(config.EMBEDDING_MODEL)
            _MODEL_STATE["embedder_loaded"] = True
            logger.info("Sentence-transformers model ready")
        except Exception as exc:  # pragma: no cover - environment dependent
            _MODEL_STATE["embedder_error"] = f"{type(exc).__name__}: {exc}"
            logger.warning(
                "Sentence-transformers unavailable (%s). Falling back to TF-IDF.",
                _MODEL_STATE["embedder_error"],
            )
        return _MODEL_STATE["embedder"]


def get_spacy():
    """Return the shared spaCy pipeline, or ``None`` when unavailable."""
    if _MODEL_STATE["spacy"] is not None:
        return _MODEL_STATE["spacy"]

    with _LOCK:
        if _MODEL_STATE["spacy"] is not None:
            return _MODEL_STATE["spacy"]
        try:
            import spacy

            try:
                nlp = spacy.load(config.SPACY_MODEL)
            except OSError:
                logger.warning(
                    "spaCy model %s not installed. Run: python -m spacy download %s",
                    config.SPACY_MODEL,
                    config.SPACY_MODEL,
                )
                raise
            _MODEL_STATE["spacy"] = nlp
            _MODEL_STATE["spacy_loaded"] = True
            logger.info("spaCy model %s ready", config.SPACY_MODEL)
        except Exception as exc:  # pragma: no cover - environment dependent
            _MODEL_STATE["spacy_error"] = f"{type(exc).__name__}: {exc}"
            logger.warning("spaCy unavailable (%s). Using regex rules.", _MODEL_STATE["spacy_error"])
        return _MODEL_STATE["spacy"]


# --------------------------------------------------------------------------
# Public similarity API
# --------------------------------------------------------------------------


def thresholds_for(backend: str) -> Tuple[float, float]:
    """
    Return ``(weak, strong)`` similarity bands for a backend.

    Embedding cosines and TF-IDF cosines have different distributions for the
    same pair of documents, so each backend gets its own calibration band.
    """
    return config.SEMANTIC_BANDS.get(backend, config.SEMANTIC_BANDS["tf-idf"])


def similarity_detail(text_a: str, text_b: str) -> Tuple[float, str]:
    """
    Return ``(similarity, backend_name)``.

    The backend name matters because the caller rescales the raw cosine using
    thresholds appropriate to that backend.
    """
    if not text_a or not text_b:
        return 0.0, "tf-idf"

    too_short = (
        len(text_a.strip()) < config.MIN_TEXT_FOR_SEMANTICS
        or len(text_b.strip()) < config.MIN_TEXT_FOR_SEMANTICS
    )

    if too_short:
        # Too short for reliable embeddings - lexical overlap is more honest.
        return tfidf_similarity(text_a, text_b), "tf-idf"

    embedder = get_embedder()
    if embedder is None:
        return tfidf_similarity(text_a, text_b), "tf-idf"

    try:
        vectors = embedder.encode(
            [text_a, text_b],
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        score = float(vectors[0] @ vectors[1])
        # Embedding cosines for unrelated short docs land near 0 but can go
        # slightly negative; clamp into the reportable range.
        return max(0.0, min(1.0, score)), "sentence-transformers"
    except Exception as exc:  # pragma: no cover - environment dependent
        logger.warning("Embedding failed (%s). Falling back to TF-IDF.", exc)
        return tfidf_similarity(text_a, text_b), "tf-idf"


def similarity(text_a: str, text_b: str) -> float:
    """
    Cosine similarity between two texts, in the range 0.0 - 1.0.

    Uses Sentence Transformers when available, otherwise TF-IDF.
    """
    return similarity_detail(text_a, text_b)[0]


def sentence_overlap(text_a: str, text_b: str, top_k: int = 5) -> List[dict]:
    """
    Return the most similar sentence pairs between two documents.

    This powers the explainability panel: it shows *which sentences* in the
    resume align with the job description.
    """
    if not text_a or not text_b:
        return []

    # Sentence-level pairs are always scored with TF-IDF when embeddings are
    # unavailable, so keep the display threshold modest and consistent.
    floor = min(
        config.SEMANTIC_WEAK_THRESHOLD_TFIDF,
        thresholds_for("sentence-transformers")[0],
    )

    sentences_a = split_sentences(text_a)
    sentences_b = split_sentences(text_b)
    if not sentences_a or not sentences_b:
        return []

    # Cap the work so very long documents stay responsive.
    sentences_a = sentences_a[:120]
    sentences_b = sentences_b[:120]

    embedder = get_embedder()
    if embedder is not None:
        try:
            vectors = embedder.encode(
                sentences_a + sentences_b,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            matrix_a = vectors[: len(sentences_a)]
            matrix_b = vectors[len(sentences_a) :]
            scores = matrix_a @ matrix_b.T

            pairs: List[Tuple[float, int, int]] = []
            for i in range(scores.shape[0]):
                for j in range(scores.shape[1]):
                    pairs.append((float(scores[i, j]), i, j))
            pairs.sort(reverse=True)

            return [
                {
                    "resume_sentence": sentences_a[i],
                    "job_sentence": sentences_b[j],
                    "score": round(max(0.0, score), 4),
                }
                for score, i, j in pairs[:top_k]
                if score >= floor
            ]
        except Exception as exc:  # pragma: no cover - environment dependent
            logger.warning("Sentence-level embedding failed (%s).", exc)

    # TF-IDF fallback over sentences.
    results = []
    for sentence_a in sentences_a:
        for sentence_b in sentences_b:
            score = tfidf_similarity(sentence_a, sentence_b)
            if score >= floor:
                results.append(
                    {
                        "resume_sentence": sentence_a,
                        "job_sentence": sentence_b,
                        "score": round(score, 4),
                    }
                )
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:top_k]


# --------------------------------------------------------------------------
# TF-IDF fallback (no external dependencies)
# --------------------------------------------------------------------------

_TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9+#.\-]*")

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "for",
    "from", "has", "have", "he", "her", "his", "in", "into", "is", "it", "its",
    "of", "on", "or", "our", "that", "the", "their", "there", "these", "they",
    "this", "to", "was", "were", "will", "with", "we", "you", "your", "i",
    "my", "me", "us", "not", "no", "so", "such", "than", "then", "too", "very",
    "can", "will", "just", "should", "now", "about", "who", "which", "when",
    "where", "all", "also", "any", "each", "more", "most", "other", "over",
    "up", "down", "out", "if", "do", "does", "did", "done", "am",
}


def _tokenize(text: str) -> List[str]:
    return [token for token in _TOKEN_PATTERN.findall((text or "").lower()) if len(token) > 1]


def _content_tokens(text: str) -> List[str]:
    return [token for token in _tokenize(text) if token not in _STOPWORDS]


def tfidf_similarity(text_a: str, text_b: str) -> float:
    """
    Cosine similarity using TF-IDF vectors computed on the two documents.

    Self-contained so the project keeps working when no ML libraries are
    installed. Good enough to detect meaningful topical overlap.
    """
    tokens_a = _content_tokens(text_a)
    tokens_b = _content_tokens(text_b)
    if not tokens_a or not tokens_b:
        return 0.0

    counts_a = Counter(tokens_a)
    counts_b = Counter(tokens_b)

    all_tokens = set(counts_a) | set(counts_b)
    doc_freq = {
        token: (1 if token in counts_a else 0) + (1 if token in counts_b else 0)
        for token in all_tokens
    }
    num_docs = 2

    def vector(counts: Counter) -> Dict[str, float]:
        vec = {}
        for token, count in counts.items():
            idf = math.log((1 + num_docs) / (1 + doc_freq[token])) + 1.0
            vec[token] = (count / sum(counts.values())) * idf
        return vec

    vec_a = vector(counts_a)
    vec_b = vector(counts_b)

    shared = set(vec_a) & set(vec_b)
    if not shared:
        return 0.0

    numerator = sum(vec_a[token] * vec_b[token] for token in shared)
    norm_a = math.sqrt(sum(value * value for value in vec_a.values()))
    norm_b = math.sqrt(sum(value * value for value in vec_b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0

    return max(0.0, min(1.0, numerator / (norm_a * norm_b)))


# --------------------------------------------------------------------------
# Text utilities
# --------------------------------------------------------------------------

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def split_sentences(text: str, min_length: int = 25, max_length: int = 320) -> List[str]:
    """Split text into sentence-like fragments suitable for embedding."""
    if not text:
        return []

    fragments = []
    for raw in _SENTENCE_SPLIT.split(text):
        cleaned = re.sub(r"\s+", " ", raw).strip(" -*•\t")
        if len(cleaned) < min_length:
            continue
        if len(cleaned) > max_length:
            cleaned = cleaned[:max_length].rsplit(" ", 1)[0] + "..."
        fragments.append(cleaned)

    return fragments


def keyword_density(text: str, keywords: Sequence[str]) -> float:
    """Fraction of ``keywords`` that appear in ``text``."""
    if not keywords:
        return 0.0
    lowered = (text or "").lower()
    hits = sum(1 for keyword in keywords if keyword.lower() in lowered)
    return hits / len(keywords)


def warm_up() -> None:
    """
    Pre-load models in a background thread.

    Called at application startup when ``ARM_LAZY_LOADING`` is disabled, so
    the first user request is not penalised by model load time.
    """
    if config.LAZY_MODEL_LOADING:
        return
    get_embedder()
    get_spacy()


# --------------------------------------------------------------------------
# Corpus-level operations (used by semantic candidate search)
# --------------------------------------------------------------------------


def embed_texts(texts: Sequence[str]) -> Optional[list]:
    """
    Embed many texts in one batch.

    Returns ``None`` when no embedding model is available, which is the signal
    for callers to fall back to :class:`TfidfIndex`.
    """
    cleaned = [text or "" for text in texts]
    if not cleaned:
        return None

    embedder = get_embedder()
    if embedder is None:
        return None

    try:
        vectors = embedder.encode(
            list(cleaned),
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
            batch_size=32,
        )
        return [list(map(float, vector)) for vector in vectors]
    except Exception as exc:  # pragma: no cover - environment dependent
        logger.warning("Batch embedding failed (%s).", exc)
        return None


def cosine_against_query(query_vector: Sequence[float], matrix: Sequence[Sequence[float]]) -> List[float]:
    """Cosine similarity of one normalised query against many normalised vectors."""
    if not query_vector:
        return [0.0] * len(matrix)
    denominator = math.sqrt(sum(value * value for value in query_vector)) or 1.0
    scores: List[float] = []
    for vector in matrix:
        numerator = sum(a * b for a, b in zip(query_vector, vector))
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        scores.append(max(0.0, min(1.0, numerator / (denominator * norm))))
    return scores


class TfidfIndex:
    """
    A tiny in-memory TF-IDF index for corpus search.

    Used when no embedding model is available, so semantic candidate search
    still works out of the box. IDF weights are computed over the corpus, which
    is what lets a rare term such as "kubernetes" carry more signal than
    "developer".
    """

    def __init__(self, documents: Sequence[str]) -> None:
        self._docs = [document or "" for document in documents]
        self._token_counts = [Counter(_content_tokens(doc)) for doc in self._docs]
        self._doc_freq: Counter = Counter()
        for counts in self._token_counts:
            self._doc_freq.update(counts.keys())
        self._n_docs = len(self._docs)

    def _idf(self, token: str) -> float:
        return math.log((1 + self._n_docs) / (1 + self._doc_freq.get(token, 0))) + 1.0

    def _vector(self, index: int) -> Dict[str, float]:
        counts = self._token_counts[index]
        total = sum(counts.values()) or 1
        return {token: (count / total) * self._idf(token) for token, count in counts.items()}

    def search(self, query: str, top_k: int = 10) -> List[Tuple[int, float]]:
        """Return ``[(document_index, score), ...]`` ranked best-first."""
        query_counts = Counter(_content_tokens(query))
        if not query_counts or not self._docs:
            return []

        query_vector = {
            token: (count / sum(query_counts.values())) * self._idf(token)
            for token, count in query_counts.items()
        }
        query_norm = math.sqrt(sum(v * v for v in query_vector.values())) or 1.0

        results: List[Tuple[int, float]] = []
        for index in range(self._n_docs):
            doc_vector = self._vector(index)
            shared = set(query_vector) & set(doc_vector)
            if not shared:
                continue
            numerator = sum(query_vector[t] * doc_vector[t] for t in shared)
            doc_norm = math.sqrt(sum(v * v for v in doc_vector.values())) or 1.0
            results.append((index, max(0.0, min(1.0, numerator / (query_norm * doc_norm)))))

        results.sort(key=lambda item: item[1], reverse=True)
        return results[:top_k]

    def matched_terms(self, index: int, query: str, limit: int = 6) -> List[str]:
        """Query terms that actually occur in a document, for highlighting."""
        doc_tokens = set(self._token_counts[index].keys())
        hits = [
            token for token in _content_tokens(query)
            if token in doc_tokens
        ]
        # Preserve order, de-duplicate.
        seen: List[str] = []
        for token in hits:
            if token not in seen:
                seen.append(token)
        return seen[:limit]


def backend_name() -> str:
    """Which similarity backend would be used for corpus search right now."""
    return "sentence-transformers" if get_embedder() is not None else "tf-idf"


def preload_corpus_index(documents: Sequence[str]) -> Optional[TfidfIndex]:
    """Build a TF-IDF index eagerly (cheap, no models required)."""
    return TfidfIndex(documents)


def cosine_from_vectors(vector_a: Sequence[float], vector_b: Sequence[float]) -> float:
    """Manual cosine similarity - exposed for tests and offline use."""
    numerator = sum(a * b for a, b in zip(vector_a, vector_b))
    norm_a = math.sqrt(sum(a * a for a in vector_a))
    norm_b = math.sqrt(sum(b * b for b in vector_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return max(0.0, min(1.0, numerator / (norm_a * norm_b)))


def get_optional_embedder() -> Optional[object]:
    """Public accessor used by tests to verify model availability."""
    return get_embedder()