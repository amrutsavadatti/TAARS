# TAARS

Embeddable portfolio chat backed by an owner-reviewed canonical profile.

The active visitor answer path is:

```text
Widget -> FastAPI SSE chat endpoint
       -> published profile snapshot
       -> PostgreSQL profile_index_chunks / pgvector when available
       -> evidence gate
       -> OpenAI or Anthropic streaming response
```

There is no document-upload vector-store path in the application. Resume upload is only an import helper for drafting the canonical profile; it does not directly power visitor answers.

## Services

Docker Compose starts:

- `api`: FastAPI backend
- `postgres`: PostgreSQL with pgvector image
- `valkey`: Redis-compatible cache/session store

## Backend Surface

Primary API modules:

- `backend/api/chat.py`: SSE visitor chat
- `backend/api/profile.py`: draft profile, resume import, publish/read versions
- `backend/api/profile_indexing.py`: index and activate published profile snapshots
- `backend/api/analytics.py`: owner-facing answer quality and topic interest summary
- `backend/api/content_gaps.py`: owner-facing weak-answer/content-gap analytics
- `backend/api/leads.py`: captured visitor leads

Core answer modules:

- `backend/answer_engine.py`: evidence planning and response streaming
- `backend/knowledge_backend.py`: profile chunk construction, indexing, and retrieval
- `backend/core/llm_client.py`: OpenAI/Anthropic clients
- `backend/core/prompt_builder.py`: conversation-history formatting helper

Resume import modules:

- `backend/profile_import_service.py`: PDF/DOCX resume extraction into draft profile records
- `backend/ingestion/parser.py`: file parser router used by resume import
- `backend/ingestion/pdf_parser.py`, `image_parser.py`, `text_parser.py`: parser implementations

## Configuration

Common backend settings are in `backend/config.py` and can be overridden through `.env`.

```text
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=...
EMBEDDING_PROVIDER=openai
EMBEDDING_MODEL=text-embedding-3-small
DATABASE_URL=postgresql+asyncpg://taars:taars@postgres:5432/taars
VALKEY_URL=redis://valkey:6379
```

Retrieval knobs for the active answer engine:

- `RETRIEVAL_TOP_K`
- `PROFILE_PARTIAL_THRESHOLD`
- `PROFILE_SUPPORTED_THRESHOLD`
- `RETRIEVAL_BACKEND`: `postgres_pgvector` (default), `cognee`, or `ab`
- `RETRIEVAL_AB_SALT`: stable salt used for session-level A/B assignment
- `COGNEE_DATASET_PREFIX`: dataset name prefix for Cognee profile snapshots
- `COGNEE_SERVICE_URL`: local isolated Cognee worker URL, default `http://localhost:8765`

When `RETRIEVAL_BACKEND=ab`, chat sessions are deterministically assigned to either pgvector or Cognee by `session_id`. Retrieval eval reports side-by-side backend results while answer generation stays in TAARS.

Cognee runs outside the main TAARS backend environment so its dependency stack does not force FastAPI, OpenAI, SQLAlchemy, or httpx upgrades into the product server. Start it from a separate virtualenv:

```bash
python -m venv .venv-cognee
source .venv-cognee/bin/activate
pip install -r requirements-cognee-worker.txt
uvicorn scripts.cognee_worker:app --host 127.0.0.1 --port 8765
```

Validate the TAARS-to-worker path before running an A/B:

```bash
.venv/bin/python scripts/validate_cognee_local.py --worker-health
```

With a local API already running under `RETRIEVAL_BACKEND=ab`, run the full local smoke:

```bash
.venv/bin/python scripts/validate_cognee_local.py --index --eval
```

The eval response includes category summaries, including `graph_advantage`, so pgvector and Cognee can be compared on relationship and trajectory questions instead of only the aggregate pass rate.

## Development

Install backend dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run tests:

```bash
pytest backend/tests
```

Run the retrieval eval against a running local API:

```bash
source .venv/bin/activate
python scripts/eval_retrieval.py
```

The eval calls `POST /api/v1/profile/retrieval-debug` and checks the cases in `backend/evals/retrieval_cases.json`.

Run with Docker Compose:

```bash
docker compose up --build
```

## Data Flow

1. Owner imports or edits profile data in the dashboard.
2. Publishing creates an immutable `published_profile_snapshots` row.
3. Indexing converts the published snapshot into `profile_index_chunks`.
4. Visitor chat retrieves approved evidence from that profile index.
5. The answer engine emits metadata with answer status and evidence, then streams the answer.

When debugging answer quality, inspect the source profile draft, published snapshot, index status, retrieved evidence, answer status, and final prompt in that order.

For retrieval diagnostics, use `POST /api/v1/profile/retrieval-debug` with `{ "question": "..." }`. It returns query terms, expanded terms, ranked candidates, vector score, lexical overlap, final relevance, selected evidence, and the answer status implied by the current thresholds.

For dashboard content-gap analytics, use `GET /api/v1/content-gaps`. Weak in-scope answers with `PARTIAL` or `UNANSWERABLE` status are aggregated by normalized question; clearly off-topic requests are filtered out of the gap list.

For dashboard summary metrics, use `GET /api/v1/analytics/summary`. It returns conversation and question totals, answer status counts, weak-answer rate, content gap count, top evidence source types, and top profile topics by evidence usage.
