# Multi-stage build for the AI Resume Parser & Job Matching Engine.

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# --- Dependencies -----------------------------------------------------------
# System packages needed by some NLP wheels (Rust toolchain for tokenizers).
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Install without the optional sentence-transformers stack first so the image
# stays small; uncomment the line below to enable embedding-based similarity.
RUN pip install --upgrade pip && \
    pip install \
        fastapi==0.115.6 \
        uvicorn[standard]==0.32.1 \
        python-multipart==0.0.20 \
        pydantic==2.10.4 \
        SQLAlchemy==2.0.36 \
        pypdf==5.1.0 \
        pdfminer.six==20241230 \
        python-docx==1.1.2 \
        spacy==3.8.3

# spaCy English model
RUN python -m spacy download en_core_web_sm

# --- Application ------------------------------------------------------------
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY samples/ ./samples/

RUN useradd --create-home --shell /bin/bash appuser && \
    mkdir -p /app/backend/data/uploads && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD curl -fsS http://localhost:8000/api/health || exit 1

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]