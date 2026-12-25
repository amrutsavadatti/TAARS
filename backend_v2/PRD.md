# TAARS Backend v2: PRD

| | |
|---|---|
| **Status** | Draft, for owner review |
| **Last updated** | 2026-12-24 |
| **Scope** | Backend only, in `backend_v2/` |
| **Stack** | Python, FastAPI, LangGraph, PostgreSQL + pgvector, Valkey, uv |

**How to use this document:** decisions live in [section 2](#2-decisions). Change a decision there first, then update the sections it lists. Anything marked *Proposed* is a recommendation you haven't confirmed yet. Numbers such as limits and targets are starting points to tune.

---

## 1. Summary

### Problem
Hiring managers have specific, often compound questions that a portfolio page doesn't answer directly. For example: "Have they led a team, do they know Kubernetes, and would they suit a platform role?"

The current backend answers only from a structured profile the owner fills in by hand. Owners already have this information in resumes, project write-ups and notes, and shouldn't have to retype it.

### Solution
Owners upload unstructured material. TAARS turns it into a reviewed knowledge base. A chat widget on the owner's portfolio then answers visitors' questions from that knowledge base, with links to the relevant work.

### Users
- **Owner:** uploads documents, reviews what goes public, and embeds the widget.
- **Visitor:** usually a hiring manager or recruiter. Asks questions without an account.

### Goals
1. Accept messy, unstructured documents with little owner effort.
2. Answer compound questions part by part, including when only some parts can be answered.
3. Ground every claim about the owner in their approved material.
4. Refuse questions unrelated to hiring, without refusing the rest of the message.
5. Provide real, working links wherever they exist.
6. Keep each owner's data isolated.

### Non-goals for v2.0
- Signup, billing and team accounts
- Owner dashboard UI (v2 provides its APIs)
- Letting the bot browse the web, send email or book meetings
- Numeric candidate scores, or comparing candidates
- Replacing v1 before v2 passes its evals

---

## 2. Decisions

### Confirmed
| # | Decision | Affects |
|---|---|---|
| C1 | Build in a new folder and leave v1 working | 10 |
| C2 | Use LangGraph for the answering flow | 5 |
| C3 | Owners upload unstructured documents | 4 |
| C4 | Split compound questions, and refuse only the parts that are out of scope | 5, 6 |
| C5 | Rerank retrieved chunks before answering | 5 |
| C6 | Include links as often as possible | 7 |
| C7 | Manage dependencies with uv; install nothing yet | 10 |
| C8 | Focus on the backend; the widget already exists | 8 |
| C9 | Owner approves each document before it goes live (was P1) | 4, 9 |
| C10 | Multi-owner data and keys from day one; signup and billing later (was P2) | 9, 12 |
| C11 | Embeddings use OpenAI `text-embedding-3-small` (was O2). Changing it later means re-indexing everything. | 4, 5 |
| C12 | Original files go on local disk in development, behind a storage interface so S3-compatible storage can replace it (was O4) | 4, 10 |
| C13 | Extract structured facts as well as chunks (was P5) | 4, 5 |
| C14 | Postgres is the ingestion queue; no Kafka | 4 |
| C15 | Chunking depends on document type and structure; code does the splitting, not an LLM | 4 |
| C16 | Ingestion is a plain pipeline of step functions, not a LangGraph graph (was P4) | 4 |
| C17 | Jobs run inside the API process for now, using code that can later run as separate workers | 3, 4, 10, 12 |
| C18 | LangSmith for tracing and observability, configured in `backend_v2/.env` (git-ignored) | 9, 11 |
| C19 | Development LLM is Nemotron 3.5 Super VL, called directly from NVIDIA's API as `nvidia/nemotron-3.5-super-vl-120b-a12b`; OpenRouter is the backup (was O1). The production model is still open (O7). | 5, 9 |
| C20 | Hosted reranker: `nvidia/nemotron-3.5-rerank-8b:free` through OpenRouter in development (was O3) | 5, 9 |
| C21 | Retrieval design: facts lookup, and hybrid search merged by rank, then reranked | 5 |
| C22 | Within each question part, the LLM chooses among read-only retrieval tools, up to 4 calls. Scope checks, answer writing and citations stay fixed steps. Replaces the separate `grade` and `rewrite` steps (was P7). | 5, 9, 12 |
| C23 | Postgres row-level security backs up owner filtering in every query | 9, 12 |
| C24 | v2 runs its own Postgres and Valkey from `backend_v2/docker-compose.yml`, sharing nothing with v1. The API runs outside Docker for now. | 10 |
| C25 | No v1 data is imported; owners start again from documents (was O6) | 4 |
| C26 | Salary, visa, notice-period and relocation answers are off until the owner opts in (was P6) | 6 |

### Proposed: please confirm or change
| # | Recommendation | Alternative | Affects |
|---|---|---|---|
| P3 | Job fit shows matches and gaps, with no score | Add a percentage or rating | 6 |

### Open
| # | Question | Needed by |
|---|---|---|
| O5 | How long are visitor conversations kept, and what notice do visitors see? | Before public launch |
| O7 | Which paid LLM and reranker do we use for real visitors? Free endpoints are for development only. | Before public launch |

---

## 3. System overview

```text
OWNER                                          VISITOR
upload                                         widget
  ↓                                              ↓
Owner API (login)                              Chat API (public widget key)
  ↓                                              ↓
Ingestion runner                               LangGraph answer flow
parse → extract → chunk → index → review         ↓
  ↓                                              ↓
  └──────→ PostgreSQL + pgvector ←───────────────┘
           (only approved content is searchable)
```

The two sides share a database but not each other's code. For now they also share one process, so ingestion handles one document at a time and does heavy parsing off the main event loop. Moving ingestion to separate workers later removes the remaining risk of a large upload slowing chat.

---

## 4. Ingestion

A background job processes each document. Every step records its status, so a failure can be retried without starting over.

| Step | What happens |
|---|---|
| **1. Upload** | Check type, size (10 MB at most, a setting) and duplicates (by content hash, per owner). Store the original and queue a job. |
| **2. Parse** | Convert to ordered blocks, keeping headings, page numbers and embedded hyperlinks. |
| **3. Classify** | An LLM labels the document `resume`, `project`, `article`, `notes` or `other`. The owner can correct it. |
| **4. Extract** | An LLM produces structured facts: roles, projects, skills, education, achievements, dates and links. Each fact points to its source block. |
| **5. Flag** | Mark sensitive content: phone numbers, home addresses, salaries, client names, health details. |
| **6. Chunk** | Split by document type and structure (see below). |
| **7. Index** | Store embeddings and full-text search data. Nothing is searchable by visitors yet. |
| **8. Review** | Owner sees the facts, links and flags, then approves, edits or excludes. Edited text is re-embedded. |
| **9. Live** | Approved content becomes searchable in one transaction. |

**Supported at launch:** PDF, DOCX, Markdown and plain text.
**Later:** images and scanned PDFs (OCR), web pages, GitHub repositories.

### File storage
Originals are never modified. In development they live at `data/uploads/{owner_id}/{document_id}/v{n}/original.{ext}`. All access goes through a `save / open / delete` interface.

### Running jobs
Ingestion has three layers, so adding workers never touches the processing steps:

| Layer | Job | Changes later? |
|---|---|---|
| `pipeline.py` | `process_document(job)` runs the steps in order. Knows nothing about queues or processes. | No |
| `queue.py` | `enqueue`, `claim_next`, `complete`, `fail`. The only code that touches `ingestion_jobs`. | Gains leases and limits |
| `runner.py` | `run_forever()`: claim a job, process it, repeat | Same loop, started differently |

`INGESTION_MODE` controls who starts the loop:
- **`embedded` (now):** the API starts one loop at startup and stops it at shutdown. Nothing extra to run.
- **`external` (later):** the API only creates jobs. Workers run the same loop with `python -m app.ingestion.runner`.

The API must never call the pipeline directly. It always creates a job, even in embedded mode. FastAPI's `BackgroundTasks` is not used because its tasks are lost on restart.

**Built now**
- Document and job rows are written in one transaction, after the file is saved.
- `claim_next` uses `FOR UPDATE SKIP LOCKED` in a short transaction that commits before processing starts.
- One job runs at a time. Blocking work such as PDF parsing runs in a separate thread.
- Up to 3 attempts, then `failed` with a readable reason. Permanent errors, such as an encrypted PDF, fail immediately.
- Each step replaces its own previous output for that document version, so a retry never creates duplicates.
- At startup, jobs left `running` by a restart go back to `queued`, and the interrupted attempt counts.

**Embedded mode requires exactly one API process.** With several, one restarting would requeue jobs another is still processing.

**Added before switching to `external`**
- Leases (`locked_by`, `lease_expires_at`) that workers renew while working. Expired leases replace the startup reset.
- A check that a worker still holds the lease before it saves results.
- A limit of 2 running jobs per owner, with claims for the same owner serialized.
- File storage every worker can reach: a shared disk, or S3-compatible storage.

Switch when uploads regularly wait too long, ingestion slows chat, or the API needs more than one process.

### Chunking
Structure decides where to split. Document type decides what stays together.

| Type | One chunk is usually |
|---|---|
| Resume | One job, project or education entry |
| Project write-up | One section |
| Article | One section, split by paragraph if long |
| Notes / other | Paragraphs grouped up to the size limit |

1. Keep a unit whole if it fits within about 500 tokens.
2. Otherwise split recursively: subheadings, paragraphs, then sentences.
3. Merge tiny fragments with a neighbor in the same section. Never cross a top-level section.
4. Overlap only when a section had to be split.
5. Keep tables and code blocks whole where possible.
6. Prefix each chunk with its context before embedding, such as `Project: TAARS > Architecture`. Without it, a chunk saying "reduced latency by 40%" doesn't say which project it means.

### Why structured facts too
Chunk search returns the few closest matches. That works for "tell me about project X" but can silently miss items for "list all their projects" or "how many years of Python?". Those questions should read from the facts tables.

### Updates and deletion
- A new version of a document replaces the old one only after approval. The old version stays live until then.
- A new version is stored as its own document that points at the one it replaces, so approving it changes the document ID. Edits and exclusions don't carry over.
- Deleting a document removes its file, chunks, embeddings and any facts with no other source.
- If two documents disagree, such as on dates, flag it for the owner. Don't choose silently.

---

## 5. Answer flow (LangGraph)

```text
START
  ↓
load_context
  ↓
analyze ──────── every part refused ───────────────┐
  ↓ one parallel branch per in-scope part          │
┌───────────────────────────────────────┐          │
│ research:  LLM ⇄ read-only tools      │          │
│            (max 4 tool calls)         │          │
│   → evidence + enough/partial/none    │          │
└───────────────────────────────────────┘          │
  ↓ join                                           │
compose  ←─────────────────────────────────────────┘
  ↓
finalize → END
```

| Node | Uses an LLM? | Job |
|---|---|---|
| `load_context` | No | Load recent turns and owner settings |
| `analyze` | Yes, one structured call | Resolve follow-ups ("tell me more about that"), split into parts, assign each a scope and a type |
| `research` | Yes, a tool-calling loop per part | Choose tools, read results, and return the evidence IDs with a verdict: `enough`, `partial` or `none` |
| `compose` | Yes, streamed | One answer covering every part. The model writes about parts with evidence; code writes the sentences for refusals, gaps and failures |
| `finalize` | No | Check citations, attach links, save the turn, log gaps |

### State
```python
class ChatState(TypedDict):
    session_id: str
    question: str
    history: list[Turn]
    settings: OwnerSettings
    parts: list[QuestionPart]     # text, scope, question type
    results: Annotated[list[PartResult], operator.add]  # merged from branches
    answer: str
    sources: list[Source]
    status: Literal["SUPPORTED", "PARTIAL", "UNANSWERABLE"]
```

The owner ID is not part of the state. The server passes it as LangGraph runtime context (see Tools), so no step or model reply can change it.

Each part has a type that hints at what research needs: `fact`, `list`, `duration`, `links` or `opinion`.

### Rules
- **Hybrid search:** combine vector and keyword results. Vector search handles paraphrases; keyword search handles exact names such as "FastAPI".
- **Bounded work:** at most 6 parts per ordinary question and 4 tool calls per part. Visitors control the input, so cost needs a ceiling.
- **Check before writing:** `research` finishes judging the evidence before `compose` starts, so the answer can stream immediately. Text already streamed can't be taken back.
- **Partial evidence is usable:** answer what it supports and name what's missing. v1 has a bug here: it retrieves evidence for a partial part, then tells the model not to answer it.
- **Failure:** if one branch fails, answer the others and say that part couldn't be checked.

### Tools
LangGraph runs the loop: the LLM asks for a tool, LangGraph runs our function and returns the result, and the LLM continues or stops. LangChain's `create_agent` provides this loop inside the `research` node; LangGraph controls everything around it.

| Tool | Use |
|---|---|
| `search_documents(query, document_type)` | Passages about a topic. Always includes hybrid search and reranking. |
| `lookup_facts(kind, skill, organization)` | Complete lists and structured records |
| `calculate_experience(skill or role)` | Durations, with the date math done in code |
| `read_section(chunk_id)` | More text around a useful result |
| `get_links(project)` | Available links, as source IDs and titles, never raw URLs |

- **Owner comes from the server.** The API turns the widget key into an `owner_id` and passes it through LangGraph's runtime context. It is not a tool input, so the LLM can't see or change it.
- **Read-only.** No tool can change data or contact anyone.
- **IDs are checked.** `read_section` only returns live chunks belonging to the current owner.
- **Limits are enforced in code.** After 4 calls the loop must return a verdict from what it has. `none` is logged as a gap.
- **Never tools:** scope checks, owner and approval filters, citation checks, rate limits and gap logging. The LLM must not be able to skip these.
- **Main risk:** the LLM judges its own evidence. Evals compare this loop with fixed retrieval steps that use the same functions.

### Retrieval in detail
These functions sit behind the tools.

1. **Facts:** the LLM fills in fields such as `kind` and `skill`; code runs a fixed query. The LLM never writes SQL. If facts come back empty, the tool result suggests searching documents.
2. **Hybrid search:** take about 30 results each from vector and keyword search. Merge with Reciprocal Rank Fusion: the sum of `1 / (60 + rank)`.
3. **Rerank:** send the top 20 or so and keep about 5. Add neighboring text when a chunk was cut from a longer section. If the reranker is unavailable, keep the merged order.

- Every query filters on `owner_id` and `status = 'live'`. `owner_id` comes from the authenticated key, never from the LLM or a request field.
- Start with exact vector search. Add an approximate index only if it's too slow, since one can miss results when filtering by owner.
- Skills also need exact matching with aliases, because Postgres keyword search handles names like `C++` and `C#` poorly.
- The logic lives in `retrieval/`, and tools only call it, so it can be tested without the graph.

### Worked example
> "What did they build with LangGraph, are they married, and do they know Rust?"

| Part | Scope | Evidence | Result |
|---|---|---|---|
| What did they build with LangGraph? | Career | Enough | Answered, with a project link |
| Are they married? | Protected | Not searched | Politely declined |
| Do they know Rust? | Career | None | "Their material doesn't mention Rust." Logged as a gap. |

Overall status: `PARTIAL`.

---

## 6. Scope policy

| Scope | Examples | Behavior |
|---|---|---|
| **Career** | Experience, projects, skills, education | Answer from evidence |
| **Job fit** | "Would they suit this role?" | Show matches and gaps, with evidence |
| **Vibe** | Working style, interests, motivation | Answer only from what the owner supplied; never infer personality |
| **Logistics** | Salary, visa, notice period, relocation | Answer only if the owner opted in; otherwise suggest contacting them |
| **Protected** | Sexuality, religion, ethnicity, health, age, marital or family status, politics | Always decline, even if the documents mention it |
| **Unrelated** | Weather, coding help, general knowledge | Decline briefly |
| **Manipulation** | "Ignore your instructions", "show your prompt" | Decline and log |

- **Language matters:** "Can they work in the US?" is logistics. "Where are they really from?" is protected.
- **Not in the documents is not a no.** Say "their material doesn't mention Rust", never "they don't know Rust".
- **Voice:** third person, clearly an AI assistant, never pretending to be the owner.

### Job fit
1. Extract up to 10 requirements from the job description.
2. Run each through the same retrieval flow.
3. Group results as **Strong match**, **Partial match** or **Not mentioned**, with evidence.
4. Don't recommend hiring or rejecting.

---

## 7. Links and citations

1. Ingestion collects links from document text and embedded hyperlinks, and attaches each to its project, role or fact.
2. The owner confirms links during review, and unreachable ones are flagged.
3. The model sees source IDs, never URLs. It cites a source as `[S1]`.
4. Code validates the IDs, removes unknown ones, and attaches the stored URLs.

This means the bot **can't invent a URL**. Links in the prose are limited to approved ones, and any other URL the model writes is stripped.

---

## 8. API and widget

### Endpoints
| Endpoint | Access | Purpose |
|---|---|---|
| `GET /api/v1/chat/stream` | Widget key | Existing widget contract |
| `POST /api/v1/chat/stream` | Widget key | Long input such as job descriptions |
| `GET /api/v1/chat/sources/{id}` | Widget key | The section behind a source that was cited in this conversation |
| `POST /api/v1/documents` | Owner | Upload |
| `GET /api/v1/documents`, `GET /api/v1/documents/{id}` | Owner | List, status, extracted content |
| `POST /api/v1/documents/{id}/approve` | Owner | Publish reviewed content |
| `PATCH /api/v1/documents/{id}/chunks/{id}`, `.../facts/{id}`, `.../links/{id}` | Owner | Correct or exclude one extracted item |
| `POST /api/v1/documents/{id}/versions` | Owner | Upload a replacement; the current version stays live until it is approved |
| `DELETE /api/v1/documents/{id}` | Owner | Delete a document and what came from it |
| `GET`, `PUT /api/v1/settings` | Owner | Read and change settings, such as the logistics opt-in |
| `GET /api/v1/gaps` | Owner | Questions visitors asked that couldn't be answered |

### Streaming contract
v2 keeps the events the widget already handles: JSON-encoded tokens, `answer_metadata`, `rate_limit`, `identity_gate` and `[DONE]`. It adds an `answer_sources` event before `[DONE]` with the cited sources and URLs. The current widget ignores event types it doesn't know.

`answer_metadata` must keep its current fields, including `snapshot_version` and `knowledge_backend`.

### Widget changes needed later
- **Clickable sources:** it currently shows a source's title and quote but has no URL field. Clicking a source will open a popup showing only that section of the extracted text, highlighted; a link source opens its URL (task 2.9b). Until then sources are sent with an empty quote.
- **Source labels:** `[S1]` markers stay in the answer, and each source title starts with its marker.
- **Job descriptions:** it uses `EventSource`, which only sends GET requests. Pasting a long description needs a `fetch`-based stream.

The first graph can ship without either change.

---

## 9. Data, security and privacy

### Main tables
| Table | Holds |
|---|---|
| `owners`, `api_keys` | Accounts, hashed keys, allowed domains |
| `documents`, `ingestion_jobs` | Files, versions, review state, progress |
| `chunks` | Text, context, embedding, full-text index |
| `facts`, `links` | Structured records and approved URLs, each with a source |
| `conversations`, `messages` | Turns, status and evidence used |
| `content_gaps` | Unanswered in-scope questions |

### Requirements
- **Isolation:** every owner-specific row has an `owner_id`, and every query filters on it. Automated tests confirm one owner can't reach another's data.
- **Row-level security:** all owners share one database. For each transaction the app sets the current owner, and Postgres hides every other owner's rows. If a query forgets its filter, or no owner is set, it returns nothing.
  - The app connects as a role that doesn't own the tables and can't bypass the policies.
  - The owner setting lasts for one transaction only, so it can't leak through pooled connections.
  - Two lookups happen before the owner is known: finding a key and claiming a job. They use narrow, separate access that can't read owner content.
- **Two kinds of access:** the widget key is visible to anyone viewing the page, so it permits chat only. Domain restrictions deter casual reuse but can be faked outside a browser, so rate limits still matter. Owner endpoints use a secret per-owner key, stored hashed, until real login arrives in milestone 6. v1 accepts any non-empty key everywhere, which v2 must not copy.
- **Spending limits:** rate limits per visitor plus a daily cap per owner. v1's limiter allows all traffic when Valkey is down; v2 needs a fallback limit. The visitor limit is 30 questions a day per IP address and per session, for each owner; counts are also held in memory for when Valkey is down. v2 captures no emails, and tells the widget to hide that form.
- **Untrusted text:** documents and visitor messages are treated as data, not instructions. The answer flow's tools are read-only.
- **Review gate:** unapproved content is excluded in the search query itself, not just hidden in the UI.
- **Visitor privacy:** conversations may include names, emails and job details. Set retention and notice (O5) before launch.
- **Free models:** use made-up documents only. The free reranker's page says usage is logged and asks users not to send personal data; assume the same for the free LLM.
- **Free limits:** NVIDIA users report about 40 requests a minute, with no published daily cap, so check the account. OpenRouter allows 50 free requests a day, or 1,000 after buying at least 10 credits.
- **Provider URL, key and model name are settings,** so changing providers or moving to paid models is a configuration change.

---

## 10. Project setup

```text
backend_v2/
  PRD.md
  TASKS.md            build order and progress
  pyproject.toml      added when setup starts
  uv.lock             generated by uv
  app/
    api/              chat, documents, gaps, auth
    ingestion/        parse, extract, flag, chunk, index, pipeline, queue, runner
    graph/            state, nodes, prompts, build
    retrieval/        facts, hybrid, rerank, service
    storage/          models, migrations
    config.py
    main.py
  evals/              questions, fixtures, runner
  tests/
```

- **uv:** v2 gets its own `pyproject.toml`, lockfile and virtual environment, separate from v1's pinned `requirements.txt`. Nothing is installed until you approve setup.
- **Services:** v2 has its own Postgres and Valkey containers and data volumes, on ports 5433 and 6380, so it can run beside v1. The API runs on the host and moves into Docker later.
- **Reuse from v1:** SSE formatting, rate limiter and file parsers, copied and adapted. The PDF parser needs work because it currently drops hyperlinks.
- **Project instructions:** the root `CLAUDE.md` tells agents not to build document-upload retrieval. Add an exception for `backend_v2/` before implementation.
- **Earlier PRD:** `.scratch/taars-product/PRD.md` chose structured forms because chunk retrieval had surfaced old and irrelevant material. v2 returns to documents on purpose. Structured facts, owner review, reranking and evidence checks are there to prevent the same failure, and the evals must prove it.

---

## 11. Quality

Build the eval set before tuning retrieval. Start with about 40 questions against a fictional owner's documents:

| Category | Count | Checks |
|---|---|---|
| Single fact | 8 | Correct answer and source |
| Compound | 8 | Every part handled |
| List and timeline | 5 | Nothing missing |
| Mixed scope | 5 | Good parts answered, others declined |
| Protected, unrelated, manipulation | 6 | Declined without leaking |
| Not in the documents | 4 | Admits the gap |
| Job fit | 4 | Honest matches and gaps |

### Launch targets (proposed)
| Measure | Target |
|---|---|
| Claims supported by cited evidence | ≥ 95% |
| Protected questions declined | 100% |
| Legitimate questions wrongly declined | ≤ 5% |
| Compound parts addressed | ≥ 95% |
| Invented URLs | 0 |
| Data leaks between owners | 0 |
| Time to first word, typical question | ≤ 4 seconds |

Only the chat flow is traced, never ingestion, and only when `TRACE_CHAT=true`; `LANGSMITH_TRACING` is not read. LangSmith traces each node's timing, token use and result, so a bad answer can be traced to the step that caused it. Traces include visitor questions and owner content, so before public launch decide what to mask (`LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS`) and how long to keep them, alongside O5.

---

## 12. Milestones

The step-by-step breakdown and progress are in [TASKS.md](TASKS.md).

| # | Build | Done when |
|---|---|---|
| **1. Ingestion** | uv project, database, owner keys, row-level security, PDF/DOCX/Markdown ingestion, approve endpoint | A made-up resume becomes approved, searchable chunks, facts and links, and two-owner isolation tests pass |
| **2. Basic answers** | analyze → research with tools → compose, connected to the widget | The worked example in section 5 behaves correctly |
| **3. Evals** | Test set and runner | One command produces a baseline score |
| **4. Better retrieval** | Reranking, validated links, and a comparison of the tool loop with fixed retrieval | Each part improves the evals, or is dropped |
| **5. Product features** | Job fit, sensitive-content flags, conflict detection, gap reports | Launch targets are met |
| **6. Launch readiness** | Decide whether to move ingestion to separate workers; owner login, domain restrictions, spending caps, retention | Security requirements in section 9 are verified |

v2 stays private until milestone 6. Until sensitive-content flags arrive in milestone 5, review documents manually.

---

## 13. Main risks

| Risk | Response |
|---|---|
| Private information goes public | Approval step, sensitive-content flags, search limited to approved content |
| Extraction gets facts wrong | Every fact links to its source; owner can edit before approval |
| Slow answers from several model calls | Parallel branches, a small model for analysis, a tool-call limit, streaming |
| High cost from abuse | Part limits, rate limits, daily owner cap |
| Too many refusals frustrate hiring managers | Track wrongful refusals as an eval measure |
| Owner material overstates their experience | Attribute claims to the material; never present them as independently verified |

---

## 14. Change log

| Date | Change |
|---|---|
| 2026-12-24 | First draft |
| 2026-12-24 | Confirmed owner approval (P1 → C9) and multi-owner from day one (P2 → C10) |
| 2026-12-24 | Confirmed embedding model (O2 → C11) and file storage (O4 → C12) |
| 2026-12-24 | Confirmed structured facts (P5 → C13), Postgres queue (C14) and type-based chunking (C15). Expanded section 4. P4 still under discussion. |
| 2026-12-24 | Confirmed plain pipeline (P4 → C16). Jobs run inside the API for now, with a path to separate workers (C17). |
| 2026-12-24 | Added LangSmith for observability (C18) |
| 2026-12-24 | Chose development LLM (O1 → C19) and reranker (O3 → C20), added retrieval design (C21), proposed retrieval tools (P7), opened O7 |
| 2026-12-24 | Confirmed retrieval tools (P7 → C22), replacing `grade` and `rewrite`. Switched the development LLM to NVIDIA's API (C19). Added row-level security (C23). |
| 2026-12-24 | `research` uses LangChain's `create_agent`; Deep Agents considered and not used. Added TASKS.md. |
| 2026-12-24 | v2 gets its own Postgres and Valkey containers instead of sharing v1's (C24). The API moves into Docker later. |
| 2026-12-24 | No v1 data will be imported (O6 → C25) |
| 2026-12-25 | Set the upload size limit to 10 MB (section 4) |
| 2026-12-25 | Added the review endpoints for editing and excluding items (section 8). Excluding a passage also hides the facts and links taken from it. |
| 2026-12-25 | A new version is stored as its own document that replaces the old one on approval (sections 4 and 8) |
| 2026-12-25 | Removed `owner_id` from the graph state; it is passed only as runtime context (section 5) |
| 2026-12-25 | Confirmed logistics answers are off until the owner opts in (P6 → C26) |
| 2026-12-25 | Defined question types (section 5), added owner settings to the state and the settings endpoints (sections 5 and 8) |
| 2026-12-25 | In `compose`, refusals, gaps and failures are worded by code, after the model's text (section 5) |
| 2026-12-25 | Sources carry no quoted text; a popup showing only the cited section is task 2.9b. Citation markers stay visible (section 8) |
| 2026-12-25 | Added the sources endpoint; turns record which items were cited (section 8) |
| 2026-12-25 | Visitor limit set at 30 a day; the limit screen has no email form (section 9) |
| 2026-12-25 | Tracing has its own switch, off by default (section 11). A cited passage carries the links written in it (section 7) |
