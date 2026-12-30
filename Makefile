.PHONY: install install-local-embeddings run test lint format eval eval-fast samples docker-up docker-down reset-db

PY ?= .venv/bin/python

install:
	python3 -m venv .venv && $(PY) -m pip install -r requirements-dev.txt

install-local-embeddings:
	$(PY) -m pip install -r requirements-local-embeddings.txt

run:
	$(PY) -m uvicorn app.main:app --reload --port 8000

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check app scripts tests evals && $(PY) -m ruff format --check app scripts tests evals

format:
	$(PY) -m ruff check --fix app scripts tests evals && $(PY) -m ruff format app scripts tests evals

# Golden-set evaluation (hybrid vs dense baseline, LLM judge); exits 1 if thresholds fail
eval:
	$(PY) -m evals

# Retrieval/citation/answer metrics only (no judge calls), hybrid config
eval-fast:
	$(PY) -m evals --configs hybrid --no-judge

samples:
	$(PY) -m scripts.make_samples

docker-up:
	./start.sh --demo

docker-down:
	./stop.sh

# Deletes locally stored documents and vectors (non-Docker run). Docker: ./stop.sh --purge
reset-db:
	rm -rf data/chroma data/registry.json data/uploads
