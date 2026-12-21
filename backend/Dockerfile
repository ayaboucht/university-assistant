FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 1. Dépendances lourdes en cache (PyTorch CPU uniquement pour éviter ~4 Go de CUDA)
RUN pip install --upgrade pip \
    && pip install --index-url https://download.pytorch.org/whl/cpu torch \
    && pip install numpy pypdf python-docx pdfplumber pgvector sentence-transformers

# 2. Dépendances du backend + pipeline hiérarchique en cache
COPY backend/pyproject.toml backend/alembic.ini ./
RUN mkdir -p app && touch app/__init__.py && pip install . && rm -rf app \
    && pip install pymupdf ftfy tiktoken python-pptx

# 3. Code applicatif copié en dernier (rebuild en ~1 seconde, sans retélécharger les deps)
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/eduai_pipeline ./eduai_pipeline
COPY rag ./rag
RUN pip install --no-deps .

RUN mkdir -p /app/uploads

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
