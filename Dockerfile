# ---- Stage 1: build the web UI (React + Vite) ----
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui/ ./
RUN npm run build

# ---- Stage 2: API + UI runtime ----
FROM python:3.12-slim

ARG INSTALL_LOCAL_EMBEDDINGS=false
ARG RERANKER_MODEL=ms-marco-MiniLM-L-12-v2

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ANONYMIZED_TELEMETRY=False \
    DATA_DIR=/app/data \
    MODELS_DIR=/app/models \
    HF_HOME=/app/data/hf_cache

WORKDIR /app

COPY requirements.txt requirements-local-embeddings.txt ./
RUN pip install -r requirements.txt \
    && if [ "$INSTALL_LOCAL_EMBEDDINGS" = "true" ]; then \
         pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-local-embeddings.txt; \
       fi

# Bake the FlashRank reranker model (~22 MB) into the image so containers start without downloading it
RUN python -c "from flashrank import Ranker; Ranker(model_name='${RERANKER_MODEL}', cache_dir='/app/models', log_level='WARNING')" \
    && rm -f /app/models/*.zip

RUN useradd --create-home --uid 1000 appuser && mkdir -p /app/data && chown -R appuser:appuser /app/data /app/models

COPY app ./app
COPY scripts ./scripts
COPY evals ./evals
COPY samples ./samples
COPY tests/eval ./tests/eval
COPY --from=ui /ui/dist ./ui/dist

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
