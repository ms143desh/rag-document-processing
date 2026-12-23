# AGENTS.md

Project notes for AI coding agents working in `rag-document-processing/`.

## Layout
- `app/` FastAPI app. Entry point `app/main.py` (`create_app()`); services wired in `app/services.py`.
- Prompts live only in `app/llm/prompts.py`; extraction schemas in `app/schemas/extraction.py`.
- `scripts/` CLI tools run as modules (`python -m scripts.<name>`). `scripts/simple_pdf.py` generates PDFs for samples/tests.
- Full design: `PROJECT_SPEC.md`.

## Commands
- Local venv (Python 3.12): `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python --only-binary bcrypt -r requirements-dev.txt`
  (`--only-binary bcrypt` avoids a Rust build on Intel macOS)
- Tests (no API keys needed, LLM + embeddings are faked in `tests/conftest.py`): `.venv/bin/pytest`
- Lint/format: `.venv/bin/ruff check app scripts tests && .venv/bin/ruff format --check app scripts tests`
- Docker: `./start.sh [--demo] [--no-build] [--logs]`, `./stop.sh [--purge --yes]`

## Web UI (`ui/`)
- React 19 + TS + Vite + Tailwind 4; API client in `ui/src/lib/api.ts`, types mirror `app/schemas/api.py` in `ui/src/lib/types.ts`.
- Build: `cd ui && npm ci && npm run build` (Node 20+; local Node 22 at `~/.nvm/versions/node/v22.23.3/bin`).
  Install new packages with `npm install --before=<date ~7 days ago> --save-exact`.
- Served by FastAPI at `/ui` (`app/main.py: mount_ui`, SPA fallback) when `ui/dist` exists; Docker builds it in a node stage.
- Server is the source of truth: chat history is server-side (`app/history.py`, `/history`); the UI keeps only
  preferences in localStorage. `useDataStoreSync` resets caches when `/health.data_id` changes (data volume purged).
- Gotcha: never return a value from `useEffect` arrow shorthand (e.g. `scrollIntoView()` returns a Promise in Chrome and
  React calls it as cleanup -> crash). Use a block body.

## Conventions
- Endpoints are sync `def` (blocking LLM/Chroma calls run in FastAPI's threadpool).
- Provider/SDK errors must go through `app.llm.factory.call_provider` (maps to 502/504, no secret leakage).
- Raise `app.errors.*` exceptions for API errors; they render as `ErrorResponse`.
- Providers: `LLM_PROVIDER=openai|anthropic|gemini`, `EMBEDDING_PROVIDER=openai|gemini|local` (factory in
  `app/llm/factory.py`; Gemini uses `langchain-google-genai` + `GOOGLE_API_KEY`, free tier available).
- Changing the embedding model requires resetting the vector DB.
- Ingestion: `app/ingestion/parsers.py` (pdfplumber -> heading/text/table blocks) + `splitter.py` (`chunk_blocks`:
  section/page-bounded chunks, atomic tables, `[file | page | section]` context header). Sample PDFs with real
  structure come from `scripts/simple_pdf.PdfBuilder`; regenerate with `python -m scripts.make_samples`.
- Retrieval: `app/rag/retriever.py` (dense + BM25 `keyword_index.py`, RRF, FlashRank `reranker.py`).
  Tests use `reranker="none"` (see `tests/conftest.py`) or inject a fake reranker; `tokenizers` is pinned <1.0 for flashrank.
- Evaluation: `python -m evals` (golden set `tests/eval/golden_dataset.jsonl`, thresholds `evals/thresholds.json`,
  reports in `output/eval/`). Needs real keys; `--no-judge` / `--limit N` for quick runs. When adding golden items,
  every evidence `terms` set must appear in one chunk on the stated page.
- Vector DB is pluggable via `VECTOR_STORE=chroma|mongodb`: interface + factory in `app/rag/vector_store.py`,
  backends in `app/rag/chroma_store.py` and `app/rag/mongodb_store.py`. Backends must return cosine similarity scores.
- MongoDB integration test: `docker run -d --name mongo-test -p 27018:27017 mongodb/mongodb-atlas-local:8.0` then
  `MONGODB_TEST_URI="mongodb://localhost:27018/?directConnection=true" .venv/bin/pytest -m integration`.
