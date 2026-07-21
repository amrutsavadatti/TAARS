# TAARS Agent Notes

The current system is a profile-grounded portfolio assistant. Work on the canonical profile, published snapshots, and `profile_index_chunks` retrieval path unless a task explicitly says otherwise.

## Active Path

```text
Visitor chat
  -> backend/api/chat.py
  -> backend/answer_engine.py
  -> backend/knowledge_backend.py
  -> published_profile_snapshots + profile_index_chunks
  -> backend/core/llm_client.py
```

## Removed Path

The old document-upload vector-store implementation has been removed. Do not tune, restore, or build against:

- `/api/v1/ingest`
- `/api/v1/documents`
- `backend/api/ingest.py`
- `backend/api/documents.py`
- `backend/storage/vector_store.py`
- `backend/core/retriever.py`
- `backend/core/rag_engine.py`
- `backend/core/chunker.py`
- `backend/core/embeddings.py`
- `backend/ingestion/pipeline.py`
- `scripts/ingest_all.py`

Resume import is still valid, but only as a draft-profile import helper:

```text
backend/api/profile.py
  -> backend/profile_import_service.py
  -> backend/ingestion/parser.py
```

## Useful Commands

```bash
pytest backend/tests
docker compose up --build
rg -n "profile_index|AnswerEngine|KnowledgeBackend" backend
```

## Debugging Bad Answers

Check these in order:

1. The canonical profile draft contains the fact.
2. The draft was published.
3. The published snapshot was indexed and activated.
4. `profile_index_chunks` contains the expected record text.
5. Retrieval returned the expected evidence candidates.
6. The answer status is correct: `SUPPORTED`, `PARTIAL`, or `UNANSWERABLE`.
7. The generated answer stays within the selected evidence.
