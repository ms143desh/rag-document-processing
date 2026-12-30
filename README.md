# RAG Document Processing PoC

AI-powered document processing and workflow automation: upload PDFs / text documents, search them semantically, ask grounded questions with citations (RAG), extract structured JSON (invoice, contract, generic or custom fields), summarise, and run a tool-calling agent – all through a FastAPI REST API.

- **Stack:** Python 3.12, FastAPI, LangChain, OpenAI, Anthropic Claude or Google Gemini (free tier), ChromaDB (embedded) **or** MongoDB Atlas Vector Search, pypdf
- **Design & prompts:** see [`PROJECT_SPEC.md`](PROJECT_SPEC.md)

## Features

- **Structure-aware ingestion** – PDF / TXT / MD; headings, Markdown tables, header/footer removal; section-aware chunks that never split tables or lose their heading context
- **Hybrid retrieval** – dense embeddings (Chroma or MongoDB) + BM25 keyword search fused with RRF, then a local FlashRank cross-encoder reranker
- **Grounded Q&A (RAG)** – answers only from your documents, with `[S#]` citations (file + page + quote), confidence and "not found" handling
- **Structured extraction** – validated JSON for `generic`, `invoice`, `contract` or **custom fields** defined per request; ISO-date and invoice-total checks
- **Summaries** and a **tool-calling agent** that chains list / search / Q&A / extract / summarise for free-form requests
- **Configurable providers** – LLM: OpenAI, Claude, Gemini (free tier); embeddings: OpenAI, Gemini, local; vector DB: Chroma or MongoDB
- **Evaluation framework** – 55-question golden dataset; retrieval recall/MRR, citation accuracy, LLM-judged faithfulness & correctness, latency; thresholds as a deploy gate
- **Workflow automation** – bulk-ingest a folder to JSON + CSV
- **Web UI** – dashboard, documents, chat with citations, search explorer, extraction, agent trace, settings (light/dark, responsive)
- **One-command Docker** – `./start.sh` / `./stop.sh`

---

## Quick start (Docker – recommended)

Prerequisites: Docker Desktop (with Compose v2) and an API key: OpenAI, Anthropic, or a **free Google Gemini key** (https://aistudio.google.com/apikey).

```bash
cd rag-document-processing
cp .env.example .env        # if not already present
# edit .env -> set OPENAI_API_KEY (or ANTHROPIC_API_KEY + LLM_PROVIDER=anthropic,
#              or GOOGLE_API_KEY + LLM_PROVIDER=gemini + EMBEDDING_PROVIDER=gemini for a free setup)

./start.sh --demo           # build, start, wait for health, upload the sample documents
```

Open the web app at **http://localhost:8000/ui/** (or the Swagger API docs at http://localhost:8000/docs).

| Script | What it does |
|--------|--------------|
| `./start.sh` | Validates Docker + `.env`, builds the image, starts the container, waits until `/health` is OK |
| `./start.sh --demo` | …and uploads everything in `samples/` |
| `./start.sh --no-build` | Start without rebuilding the image |
| `./start.sh --logs` | Follow container logs after startup |
| `./stop.sh` | Stop and remove the container (documents & vectors are kept in the `rag_data` volume) |
| `./stop.sh --purge` | Also delete the data volumes incl. bundled MongoDB data (asks for confirmation; `--yes` to skip) |

Data (uploaded files, Chroma DB, registry) is persisted in the Docker volume `rag-document-processing_rag_data`; the bundled MongoDB uses the `mongodb_data` / `mongodb_config` / `mongodb_mongot` volumes (fixed container hostname `mongodb`, so data and vector indexes survive restarts).

## Web application (DocuMind UI)

A React single-page app in `ui/` covering every API feature. It is built into the Docker image and served by FastAPI at **`/ui/`** (`/` redirects there), so `./start.sh` is all you need.

| Page | What you can do |
|------|-----------------|
| **Dashboard** | Knowledge-base stats (documents, pages, chunks, warnings), active AI configuration, recent documents, quick actions |
| **Documents** | Drag-and-drop multi-file upload with progress, duplicate re-ingest toggle, searchable library, per-document drawer with AI summary and SHA-256, re-index one/all, delete with confirmation |
| **Ask** | Chat with grounded answers; clickable `S1` citation chips open a Sources panel (file, page, section, quote); confidence, latency, "not found" state; document scope and passage count; conversation history stored on the server |
| **Search** | Hybrid retrieval explorer: ranked chunks with section breadcrumb, table rendering, and dense / BM25 / reranker score bars |
| **Extract** | Pick a document and schema (generic, invoice, contract or a custom field builder), extra instructions; results as a structured view (nested objects, line-item tables) or JSON with copy/download |
| **Agent** | Free-form tasks with example prompts; result card plus an expandable step-by-step tool trace (inputs and outputs) |
| **Settings** | API connection test, optional `X-API-Key`, dark mode, clear local history |

**All data shown in the UI comes from the server.** Documents, chunks and the Q&A history live in the data volumes; the browser only keeps preferences (theme, passage count, API key). `/health` returns a `data_id` that changes when the data store is recreated (e.g. `./stop.sh --purge`): open pages detect it, drop every cached result and refresh. Citations pointing to deleted documents are flagged.

Light/dark themes, responsive layout (sidebar on desktop, drawer menu on mobile), skeleton loaders, toasts and keyboard shortcuts (`Enter` to ask, `Ctrl/⌘+Enter` to run the agent).

**UI development** (hot reload, proxies API calls to `localhost:8000`; requires Node 20+):

```bash
cd ui
npm ci
npm run dev        # http://localhost:5173/ui/
npm run build      # type-check + production build to ui/dist (served by FastAPI when present)
```

Stack: React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query, React Router, react-markdown, lucide-react, sonner.

## Vector database (Chroma or MongoDB)

Exactly one vector database is used at a time, selected with `VECTOR_STORE` in `.env`:

| `VECTOR_STORE` | `MONGODB_URI` | What runs |
|----------------|---------------|-----------|
| `chroma` (default) | – | Embedded ChromaDB inside the API container (no extra service) |
| `mongodb` | *empty* | `./start.sh` also starts a bundled **`mongodb/mongodb-atlas-local`** container (MongoDB + Atlas Vector Search), reachable from your machine at `mongodb://localhost:27017/?directConnection=true` |
| `mongodb` | `mongodb+srv://user:pass@cluster.mongodb.net/` | Your **MongoDB Atlas** cluster (or any MongoDB with Atlas Vector Search) |

MongoDB details:
- Chunks are stored in `MONGODB_DATABASE.MONGODB_COLLECTION` (default `rag_documents.chunks`), one document per chunk: `_id` (chunk id), `text`, `embedding`, `document_id`, `filename`, `page`, `chunk_index`.
- A `vectorSearch` index (`MONGODB_VECTOR_INDEX`, cosine, with a `document_id` filter field) is created automatically on the first upload; its dimension comes from the embedding model. Search uses `$vectorSearch`.
- Uploads wait until new chunks are searchable (Atlas Search indexes are eventually consistent), so a query right after an upload works.
- Relevance scores are normalised to cosine similarity in both backends, so `RELEVANCE_SCORE_THRESHOLD` means the same thing for Chroma and MongoDB.
- Inside Docker, `localhost` is the API container – leave `MONGODB_URI` empty for the bundled DB or use `host.docker.internal` for a MongoDB on your machine.
- For a local (non-Docker) run, set `MONGODB_URI=mongodb://localhost:27017/?directConnection=true` and start a container with `docker run -d -p 27017:27017 mongodb/mongodb-atlas-local:8.0`.

Switching backends: the document registry (file list) is shared, but vectors are not migrated. Re-upload your documents after switching – files already known are re-indexed into the new store automatically. When you switch back to `chroma`, `./start.sh` stops the bundled MongoDB container (its data is kept).

## Provider configuration

All settings are environment variables (see `.env.example`).

| Goal | `.env` |
|------|--------|
| **Free: Gemini only** (one key for chat + embeddings) | `LLM_PROVIDER=gemini`, `EMBEDDING_PROVIDER=gemini`, `GOOGLE_API_KEY=...` |
| OpenAI only | `LLM_PROVIDER=openai`, `EMBEDDING_PROVIDER=openai`, `OPENAI_API_KEY=...` |
| Claude + Gemini embeddings | `LLM_PROVIDER=anthropic`, `EMBEDDING_PROVIDER=gemini`, `ANTHROPIC_API_KEY=...`, `GOOGLE_API_KEY=...` |
| Claude + OpenAI embeddings | `LLM_PROVIDER=anthropic`, `EMBEDDING_PROVIDER=openai`, both keys |
| Claude only (local embeddings) | `LLM_PROVIDER=anthropic`, `EMBEDDING_PROVIDER=local`, `INSTALL_LOCAL_EMBEDDINGS=true`, `ANTHROPIC_API_KEY=...` |

Notes:
- **Google Gemini free tier:** create a key (no credit card) at https://aistudio.google.com/apikey. Defaults: `GEMINI_CHAT_MODEL=gemini-3.5-flash-lite` (fast, less often overloaded than `gemini-3.5-flash`), `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`, `GEMINI_THINKING_BUDGET=512`. With these defaults the evaluation set scores 100% (Q&A p50 ≈ 3 s). Gemini models occasionally return "503 high demand" – the API reports this as a 502 "temporarily overloaded; retry later". Free-tier limits are per minute/day; when exceeded the API returns `502` with "rate limit / quota exceeded". Google may use free-tier prompts to improve its products, so don't send confidential documents on the free tier.
- Anthropic has no embeddings API, so a Claude-only setup uses a local `sentence-transformers` model (adds PyTorch to the image; first start downloads the model).
- Model IDs (`OPENAI_CHAT_MODEL`, `ANTHROPIC_CHAT_MODEL`) change over time – verify them in the provider docs.
- **Changing the embedding provider/model requires resetting the vector DB** (`./stop.sh --purge`, then re-upload). With MongoDB you can instead point `MONGODB_COLLECTION` at a new collection.

### Configuration reference

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `openai` | `openai` \| `anthropic` \| `gemini` |
| `EMBEDDING_PROVIDER` | `openai` | `openai` \| `gemini` \| `local` |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` | – | Keys for the selected providers |
| `OPENAI_CHAT_MODEL` / `ANTHROPIC_CHAT_MODEL` / `GEMINI_CHAT_MODEL` | `gpt-4o-mini` / `claude-sonnet-4-5` / `gemini-3.5-flash-lite` | Chat model per provider |
| `OPENAI_EMBEDDING_MODEL` / `GEMINI_EMBEDDING_MODEL` / `LOCAL_EMBEDDING_MODEL` | `text-embedding-3-small` / `gemini-embedding-001` / `all-MiniLM-L6-v2` | Embedding model per provider |
| `LLM_TEMPERATURE`, `LLM_MAX_TOKENS`, `LLM_TIMEOUT_SECONDS` | `0.0`, `1500`, `60` | Generation settings (truncated structured output is rejected with a 502 instead of returning partial data) |
| `GEMINI_THINKING_BUDGET` | `512` | Gemini "thinking" tokens, reserved on top of `LLM_MAX_TOKENS` (`-1` dynamic, `0` off where supported) |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | `1000`, `150` | Chunking (characters) |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_FETCH_K`, `RETRIEVAL_USE_MMR` | `5`, `20`, `true` | Passages given to the LLM, candidates per retriever, MMR (dense mode without reranker only) |
| `RETRIEVAL_MODE` | `hybrid` | `hybrid` (dense + BM25, RRF fusion) \| `dense` |
| `RERANKER`, `RERANKER_MODEL` | `flashrank`, `ms-marco-MiniLM-L-12-v2` | Cross-encoder reranker (`none` to disable) |
| `RERANK_CANDIDATES`, `RERANK_WEIGHT`, `RERANK_MIN_SCORE` | `20`, `0.7`, `0.3` | Reranker pool size; final score = weight × reranker + (1 − weight) × normalised fused score; min final score |
| `RRF_K` | `60` | Reciprocal rank fusion constant |
| `RELEVANCE_SCORE_THRESHOLD` | *empty* = per embedding provider (OpenAI/local `0.25`, Gemini `0.6`) | Min cosine similarity for a chunk to be used (lower = more permissive) |
| `QUERY_REWRITE` | `false` | LLM rewrites questions into search queries before retrieval |
| `EXTRACTION_FULL_TEXT_MAX_CHARS` | `60000` | Above this, extraction uses retrieved passages instead of full text |
| `AGENT_MAX_ITERATIONS` | `5` | Max agent tool calls |
| `VECTOR_STORE` | `chroma` | `chroma` \| `mongodb` |
| `MONGODB_URI`, `MONGODB_DATABASE`, `MONGODB_COLLECTION`, `MONGODB_VECTOR_INDEX` | *(bundled)*, `rag_documents`, `chunks`, `vector_index` | MongoDB settings |
| `DATA_DIR`, `CHROMA_COLLECTION` | `./data`, `documents` | Local storage |
| `MAX_UPLOAD_MB` | `20` | Upload size limit |
| `API_KEY` | – | If set, all endpoints except `/health` require header `X-API-Key` |
| `LOG_LEVEL` | `INFO` | Logging level |
| `APP_PORT`, `MONGODB_PORT`, `INSTALL_LOCAL_EMBEDDINGS` | `8000`, `27017`, `false` | Docker only |

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Liveness + provider info |
| POST | `/documents` | Upload one or more `.pdf` / `.txt` / `.md` files (multipart field `files`; `?force=true` to re-ingest duplicates) |
| GET | `/documents` | List documents |
| GET | `/documents/{id}` | Document info |
| DELETE | `/documents/{id}` | Delete document, file and vectors |
| POST | `/documents/{id}/summary` | Summarise a document |
| POST | `/documents/{id}/reindex`, `/documents/reindex` | Re-parse, re-chunk and re-embed one / all documents (run after upgrading the chunking pipeline or changing embeddings) |
| POST | `/search` | Semantic search (`query`, `top_k`, `document_ids`) |
| POST | `/query` | RAG Q&A with citations and confidence (saved to history unless `save_history=false`) |
| GET / DELETE | `/history`, `/history/{id}` | Saved Q&A history (stored in `DATA_DIR/history.json`, cleared with the data volume) |
| POST | `/extract` | Structured JSON (`schema_name`: `generic` \| `invoice` \| `contract` \| `custom`) |
| POST | `/agent` | Free-form instruction handled by a tool-calling agent |

Errors are returned as `{"error": ..., "detail": ..., "request_id": ...}` (400, 401, 404, 413, 422, 502 provider error, 504 timeout).

### Examples

```bash
# Upload
curl -F "files=@samples/invoice_acme.pdf" -F "files=@samples/service_agreement.pdf" http://localhost:8000/documents

# Ask a question (grounded answer + citations)
curl -H "Content-Type: application/json" \
  -d '{"question": "What is the notice period for terminating the agreement for convenience?"}' \
  http://localhost:8000/query

# Semantic search
curl -H "Content-Type: application/json" -d '{"query": "late payment fee", "top_k": 3}' http://localhost:8000/search

# Structured extraction
curl -H "Content-Type: application/json" \
  -d '{"document_id": "<id>", "schema_name": "invoice"}' http://localhost:8000/extract

# Custom fields
curl -H "Content-Type: application/json" -d '{
  "document_id": "<id>", "schema_name": "custom",
  "custom_fields": [
    {"name": "policy_owner", "type": "string", "description": "Team that owns the policy"},
    {"name": "review_date", "type": "date", "description": "Next review date"},
    {"name": "applies_to", "type": "list[string]", "description": "Who the policy applies to"}
  ]}' http://localhost:8000/extract

# Agent
curl -H "Content-Type: application/json" \
  -d '{"instruction": "Find the service agreement and tell me when it expires and how it renews."}' \
  http://localhost:8000/agent
```

Example `/query` response:

```json
{
  "question": "When is payment due for the ACME invoice?",
  "answer": "Payment for the ACME invoice is due on January 15, 2026 [S1].",
  "answer_found": true,
  "confidence": "high",
  "citations": [{"source_id": "S1", "document_id": "doc_…", "filename": "invoice_acme.pdf", "page": 1,
                 "quote": "Payment due: January 15, 2026"}],
  "warnings": [],
  "model": "openai:gpt-4o-mini",
  "latency_ms": 1840
}
```

## Ingestion & chunking pipeline (structure-aware)

`app/ingestion/parsers.py` turns every file into ordered **blocks** (heading / text / table) with page numbers; `app/ingestion/splitter.py` turns blocks into chunks.

| Step | What happens |
|------|--------------|
| PDF parsing (pdfplumber) | Words with font size/weight -> lines -> paragraphs; ruled/aligned **tables -> Markdown tables**; headings from larger fonts, bold lines, numbering (`3.1 ...`) and ALL-CAPS titles |
| Noise removal | Running headers/footers (text repeated in page margins), page numbers and small print in margins are dropped |
| Markdown / text | `#` headings and `\|` tables kept as structure; numbered / ALL-CAPS lines become headings in `.txt` |
| Chunking | Chunks never cross a section or page boundary; paragraphs packed up to `CHUNK_SIZE`; oversized paragraphs split with overlap |
| Tables | Kept whole as `chunk_type=table`; oversized tables split by rows with the **header row repeated** in every part |
| Context | Every chunk is prefixed `[file \| page N \| Section > Subsection]` before embedding/indexing, so a paragraph like "Revenue grew 31%" under *3.1 Cloud Platform* is still found for "Cloud Platform growth" |

Chunk metadata: `document_id, filename, page, chunk_index, chunk_id, section, chunk_type` (returned in `/search` results and citations). Corrupt pages fall back to plain text; unreadable PDFs fall back to pypdf.

## Hybrid retrieval & reranking

```
question ─┬─> dense vector search (Chroma / MongoDB)  top 20 ─┐
          └─> BM25 keyword search (in-memory index)   top 20 ─┴─> reciprocal rank fusion ─> FlashRank cross-encoder
                                                                 rerank (top 20) ─> blend 0.7·rerank + 0.3·fused
                                                                 ─> keep score >= RERANK_MIN_SCORE ─> top-k context
```

- **BM25** catches exact identifiers, codes and numbers (`INV-2026-0042`, `GX-7781`, plan names) that embeddings blur. The index is built from the vector store and rebuilt automatically after uploads/deletes, so it works with both Chroma and MongoDB.
- **FlashRank** (`ms-marco-MiniLM-L-12-v2`, ONNX on CPU, ~22 MB, no PyTorch) reorders candidates by true query-passage relevance; it is baked into the Docker image. If it fails, retrieval falls back to the fused ranking.
- Cross-encoders under-score Markdown tables and bare numbers, so the final score blends the reranker with the normalised fusion score (`RERANK_WEIGHT`); tuned on the golden set (see below). The LLM still refuses when the passages don't answer the question.
- Latency: the L-12 reranker costs ~0.5–1.5 s for 20 passages on a laptop CPU. For lower latency use `RERANKER_MODEL=ms-marco-TinyBERT-L-2-v2` (~20 ms, lower quality) or `RERANK_CANDIDATES=10`.
- `/search` returns `score` plus `dense_score`, `keyword_score`, `rerank_score`, `section` and `chunk_type` for debugging.
- Switch back with `RETRIEVAL_MODE=dense` and/or `RERANKER=none`.

## Evaluation framework (golden dataset)

A custom pytest-compatible harness in `evals/` runs a **golden dataset of 55 questions** (`tests/eval/golden_dataset.jsonl`) through the real pipeline (real LLM + embeddings, isolated temp vector store) and reports:

| Metric | Meaning |
|--------|---------|
| Retrieval hit rate @k, MRR, context recall | Whether / how high the gold evidence (file + page + key terms) appears in the retrieved context |
| Citation accuracy / precision | Whether the chunks the answer cites actually contain the gold evidence |
| Answer accuracy | Deterministic: required facts (`must_contain`) present in the answer |
| Correctness, Faithfulness | LLM judge: answer vs reference answer; fraction of answer claims supported by the retrieved context |
| Refusal accuracy / false refusal rate | "Not found" on the 6 unanswerable questions, and not on answerable ones |
| Latency p50/p95, retrieval p95 | End-to-end and retrieval-only timings |
| Extraction field accuracy | Structured extraction vs labelled invoices/contract (`extraction_labels.json`) |

Question mix: tables (17), section/header context (15), factoid (12), multi-hop (2), identifiers (2), cross-document (1), unanswerable (6) over 7 sample documents (annual report with financial tables, employee handbook, 19-row vendor comparison table, invoices, contract, policy).

```bash
python -m evals                              # hybrid vs dense baseline + LLM judge (make eval)
python -m evals --configs hybrid --no-judge  # fast, no judge calls (make eval-fast)
python -m evals --limit 10                   # smoke test
python -m evals --retrieval-only --configs hybrid,hybrid-norerank,dense   # embeddings only, no chat calls
RUN_EVAL=1 pytest tests/eval -m eval -s      # same as a pytest deploy gate
docker compose exec api python -m evals      # inside the running container
```

Reports are written to `output/eval/<timestamp>/report.md` and `report.json` (per-question answers, retrieved chunks, citations, judge reasons). The command exits with code 1 when the first config misses a threshold in `evals/thresholds.json`, so it can gate deployments. Configs available: `hybrid`, `hybrid-norerank`, `dense`. Transient provider errors (free-tier rate limits / overloads) are retried with backoff.

**Results on the sample corpus** (Gemini `gemini-3.5-flash-lite` + `gemini-embedding-001`, 55 questions):

| Metric | hybrid + rerank | dense baseline |
|---|---|---|
| Retrieval hit rate @5 | 98.0% | 97.9% |
| MRR | 0.949 | 0.927 |
| Citation precision | 97.9% | 96.5% |
| Answer accuracy (must-contain) | 95.9% | 93.8% |
| Answer correctness (judge) | 96.9% | 90.6% |
| Faithfulness (judge) | 100% | 95.7% |
| Refusal accuracy (unanswerable) | 100% | 100% |
| Latency p50 / p95 | 3.6 s / 7.0 s | 2.3 s / 6.1 s |
| Extraction field accuracy | 100% | – |

The biggest gains are on table lookups across a split vendor table, exact identifiers (BM25) and multi-row answers; the cost is ~0.5–1.5 s of CPU reranking. After that run, table lead-in context, prompt v2 and blended rerank scoring were added; a retrieval-only re-run gave hit rate 98% / MRR 0.959 for hybrid + rerank (simulated 98% / 0.959 / recall 98% with the blended scoring). Remaining known miss: "total revenue" questions where the cross-encoder prefers the CEO letter over the financial table.

**Free-tier quota:** a full two-config run with judge uses ~220 chat requests and ~70 embedding requests (query embeddings are cached across configs). The Gemini free tier allows ~500 chat / 1,000 embedding requests per day per model; when the daily quota is exhausted the run stops with `aborted ... daily quota exhausted` and writes a partial report. Use `--retrieval-only` (embeddings only) while tuning chunking/retrieval.

**Using your own data:** put documents in a folder and write one JSON line per question (`id, question, category, answerable, reference_answer, must_contain, evidence[{file, page, terms}]`), then run `python -m evals --corpus my_docs/ --dataset my_golden.jsonl`.

## Workflow automation

With the API running (Docker or local), from the project folder:

```bash
# Ingest a folder of invoices and write one JSON per file + a CSV
python -m scripts.ingest_folder samples/ --pattern "invoice_*.pdf" --schema invoice --out output/
```

Sample documents are generated by `python -m scripts.make_samples`.

## Local development (without Docker)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt          # Intel macOS: add --only-binary bcrypt
cp .env.example .env                         # add your key(s)
uvicorn app.main:app --reload --port 8000
```

Tests run without any API keys (LLM and embeddings are faked):

```bash
pytest            # or: make test
make lint

# MongoDB backend integration test (needs a MongoDB with Atlas Vector Search)
docker run -d --name mongo-test -p 27018:27017 mongodb/mongodb-atlas-local:8.0
MONGODB_TEST_URI="mongodb://localhost:27018/?directConnection=true" pytest -m integration
```

## Project structure

```
app/
  main.py            FastAPI app factory, middleware (request ids), error handlers
  config.py          Settings (env / .env)
  services.py        Wires all services together
  api/               Routers: documents, search, query, extract, agent
  schemas/           API models + extraction schemas (generic, invoice, contract, custom builder)
  llm/               Provider factory (OpenAI / Claude / Gemini / local embeddings) + all prompts
  ingestion/         Structure-aware parsers (pdfplumber), section/table-aware chunker, JSON registry, document service
  rag/               Vector store interface + Chroma / MongoDB backends, BM25 keyword index, FlashRank reranker,
                     hybrid retriever (RRF), grounded Q&A
  extraction/        Structured extraction (full-text or retrieval mode, retry, post-validation) + summary
  agent/             Tool definitions + bounded tool-calling loop
evals/               Evaluation harness: dataset, metrics, LLM judge, runner, reports, thresholds.json
scripts/             make_samples, ingest_folder, simple_pdf (PDF generator with headings/tables)
samples/             Demo documents (see samples/README.md)
tests/               Unit + API tests; tests/eval: golden_dataset.jsonl, extraction_labels.json, eval gate test
ui/                  React + Vite + Tailwind web app (src/pages, src/components, src/lib/api.ts)
Dockerfile, docker-compose.yml, start.sh, stop.sh
```

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `./start.sh` says a key is empty | Add the key required by your `LLM_PROVIDER` / `EMBEDDING_PROVIDER` to `.env` |
| `502 ... rejected the credentials` | The API key is invalid or lacks access – check it in the provider console |
| `502 ... rate limit / quota exceeded` | Free-tier/account limits reached – wait and retry, or use a paid key |
| Valid questions return "not found" | Lower `RELEVANCE_SCORE_THRESHOLD` (e.g. `0.15`), raise `RETRIEVAL_TOP_K`; check the upload had no "scanned" warning |
| Chroma dimension mismatch / MongoDB "expects N-dimensional vectors" | Embedding model changed – `./stop.sh --purge` (or new `MONGODB_COLLECTION`) and re-upload |
| Model not found error | Update `*_CHAT_MODEL` / `*_EMBEDDING_MODEL` to a current model ID |
| Port 8000 / 27017 already in use | Change `APP_PORT` / `MONGODB_PORT` in `.env` |
| Container keeps restarting | `docker compose logs api` – usually a missing key or unreachable `MONGODB_URI` |
| `another start.sh/stop.sh is already running` | The scripts use a lock so two runs can't recreate/remove each other's containers – wait for the other run to finish |
| Bundled MongoDB unhealthy / API logs `NotPrimaryError` | MongoDB data from an older project version – `./stop.sh --purge` (re-upload documents afterwards) |

## Security notes

- `.env` holds your API keys and is excluded by `.gitignore` and `.dockerignore` – never commit it; share `.env.example` instead.
- Set `API_KEY` before exposing the service beyond your machine; the bundled MongoDB port is bound to `127.0.0.1` only.
- Uploaded files are stored under generated IDs (never the user-supplied path); prompts treat document content as untrusted data.

## Limitations (PoC)

- No OCR: scanned/image-only PDFs produce a warning and no searchable text.
- Tables are extracted as plain text (layout is not preserved).
- The document registry is a JSON file – single process only.
- Document text is sent to the configured LLM/embedding provider; check this is acceptable for your data.
- No user management (optional single shared API key).

See `PROJECT_SPEC.md` §20 for the roadmap.
