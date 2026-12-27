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
- Billing and team accounts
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
| C19 | *Replaced by C44.* The LLM is OpenAI's `gpt-6-luna`, so that real documents don't go to a free endpoint. Reasoning is off, which it requires for tools. NVIDIA and OpenRouter can be set instead for made-up data (was O1). The production model is still open (O7). | 5, 9 |
| C20 | Hosted reranker: `nvidia/nemotron-3.5-rerank-8b:free` through OpenRouter in development (was O3) | 5, 9 |
| C21 | Retrieval design: facts lookup, and hybrid search merged by rank, then reranked | 5 |
| C22 | Within each question part, the LLM chooses among read-only retrieval tools, up to 4 calls. Scope checks, answer writing and citations stay fixed steps. Replaces the separate `grade` and `rewrite` steps (was P7). | 5, 9, 12 |
| C23 | Postgres row-level security backs up owner filtering in every query | 9, 12 |
| C24 | v2 runs its own Postgres and Valkey from `backend_v2/docker-compose.yml`, sharing nothing with v1. The API runs outside Docker for now. | 10 |
| C25 | No v1 data is imported; owners start again from documents (was O6) | 4 |
| C26 | Salary, visa, notice-period and relocation answers are off until the owner opts in (was P6) | 6 |
| C27 | An owner dashboard is part of v2, as one React app that stays separate from v1's (section 14) | 8, 12, 14 |
| C28 | Login is email and password for now, with accounts created by us. OAuth comes before going public. | 9, 14 |
| C29 | The questionnaire collects pronouns but not gender or identity | 6, 14 |
| C30 | The dashboard follows Notion's style, with a sidebar, built with Tailwind | 14 |
| C44 | The server's default model is NVIDIA's free `nvidia/nemotron-3.5-super-vl-120b-a12b`, so that other people's use isn't billed to the site owner. Documents and visitors' questions of anyone who hasn't chosen a model go to that free endpoint, which is offered for testing and may log them. Embeddings are still OpenAI's. The dashboard warns owners who are on this default. | 5, 9 |
| C43 | An owner can choose their own language model from a fixed list of providers, with their own key, which is stored encrypted. It is tested for tool calls and structured replies before it is saved. Embeddings stay the server's. An owner who picks a free provider accepts its data terms, which relaxes C19 for them. | 5, 9, 14 |
| C42 | Uploads are processed only when the owner presses **Process uploads**. The API doesn't poll the queue, so an idle server and database do no work. | 3, 4, 12 |
| C41 | The owner can set the chat header's picture. The dashboard shrinks it to a 128 px PNG, which is the only thing the server accepts, and it is stored in the database. | 8, 14 |
| C40 | A returning visitor sees the last 7 days of their chat, found by a random session ID kept in their browser, not by IP address. **Clear chat** starts another. | 8, 9 |
| C39 | Anyone can create an account with email and password, unless `SIGNUP_ENABLED=false`. Each way of signing in is a provider behind one interface; only email and password exists. Replaces C28's "accounts created by us". Email checks and password reset are not built. | 9, 14 |
| C38 | v1 is removed from this branch; its code stays in the history of `main`. This ends C1's "leave v1 working". | 10 |
| C37 | The owner can set the widget's accent, background and text colours, as `#rrggbb` only. The widget derives the rest. | 14 |
| C36 | Greetings, thanks and questions about the assistant get a fixed reply from code, with no search and no grounding label. They aren't saved or counted. | 6 |
| C35 | A visitor is offered a video chat after the 3rd answer and every 6th after, if the owner saved an `https` booking link. Only the link is stored, so any booking service works and no keys are held. A visitor who asks to meet gets the prompt at once, with a fixed reply and the shared contact details. | 14 |
| C34 | Pay, age, health and marital status are removed from document text before it is stored, on upload and on every edit. The owner sees what kind of detail went and where. Phone numbers and home addresses are only flagged. The original file is unchanged. | 4, 6 |
| C33 | A pay figure reaches a visitor only from the shared salary field or the owner's own answers. It is cut from document text, and a pay question searches no documents. | 6 |
| C32 | The owner's name is kept once, on their account. The profile edits it, it is always shown, and the widget reads it from the server. | 14 |
| C31 | No long forms: each screen shows one short section, step or item at a time | 14 |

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
| **5. Flag** | Mark sensitive content: phone numbers, home addresses, client names. Pay, age, health and marital status are removed before anything is stored (C34). |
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
| `runner.py` | `run_when_asked()`: when asked, claim jobs and process them until none are left | Same loop, started differently |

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

Cited links are also written under the answer, by code and from stored addresses only, because not every visitor opens the sources. At most six are listed.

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
- **Two kinds of access:** the widget key is visible to anyone viewing the page, so it permits chat only. Domain restrictions deter casual reuse but can be faked outside a browser, so rate limits still matter. Owner endpoints accept a secret per-owner key, stored hashed, or the simple login in section 14. OAuth login comes before going public. v1 accepts any non-empty key everywhere, which v2 must not copy.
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

Only the chat flow is traced, never ingestion, and only when `TRACE_CHAT=true`; `LANGSMITH_TRACING` is not read. With `LANGSMITH_AGENT_ID` set, traces go to that LangSmith agent (environment `LANGSMITH_AGENT_ENVIRONMENT`, default local); otherwise to the project `taars-backend-v2`. LangSmith traces each node's timing, token use and result, so a bad answer can be traced to the step that caused it. Traces include visitor questions and owner content, so before public launch decide what to mask (`LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS`) and how long to keep them, alongside O5.

---

## 12. Milestones

The step-by-step breakdown and progress are in [TASKS.md](TASKS.md).

| # | Build | Done when |
|---|---|---|
| **1. Ingestion** | uv project, database, owner keys, row-level security, PDF/DOCX/Markdown ingestion, approve endpoint | A made-up resume becomes approved, searchable chunks, facts and links, and two-owner isolation tests pass |
| **2. Basic answers** | analyze → research with tools → compose, connected to the widget | The worked example in section 5 behaves correctly |
| **A. Owner app** (built before 3) | Simple login, profile and questionnaire, owner's answers, and a React app for all of it (section 14) | An owner can set up a working widget without using a terminal, apart from account creation |
| **3. Evals** | Test set and runner | One command produces a baseline score |
| **4. Better retrieval** | Reranking, validated links, and a comparison of the tool loop with fixed retrieval | Each part improves the evals, or is dropped |
| **5. Product features** | Job fit, sensitive-content flags | Launch targets are met |
| **6. Launch readiness** | Decide whether to move ingestion to separate workers; OAuth login, domain restrictions, spending caps, retention | Security requirements in section 9 are verified |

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

## 14. Owner app

One React app where an owner sets up everything their widget answers from. Visitors only see the widget. It lives in `dashboard_v2/`; the v1 dashboard and the widget stay as they are.

### Owner's path
1. Sign in.
2. Fill in the profile and questionnaire.
3. Upload PDF and Word files.
4. Review what was extracted, correct or exclude items, and approve.
5. Write question-and-answer pairs, including answers to questions the bot couldn't answer.
6. Try the chat without leaving the app.
7. Copy the widget embed code.

### Login (deliberately simple)
- Email and password. A proper OAuth login replaces it before the product is public.
- No signup page and no email: an account is created, and a password reset, by a command we run. So only invited people can use it.
- Passwords are stored only as salted scrypt hashes. A login is a random token in an `HttpOnly`, `SameSite=Strict` cookie that expires after 7 days; only its hash is stored.
- Repeated wrong passwords are slowed down.
- Owner endpoints accept the login cookie or the owner key. Either way `owner_id` comes from it, never from a request field.
- The app is served from the same address as the API (a proxy in development), so cross-origin rules don't change.

### Profile and questionnaire
Stored as fields, not as a document. Each field has a share switch. In the app, filling in an empty field switches it on, and the owner can switch it off. An empty field is not shared, and the API shares nothing unless asked.

| Group | Fields |
|---|---|
| About | Name, pronouns, headline |
| Contact | Email, phone, LinkedIn, GitHub, website |
| Logistics | Work authorization, sponsorship, notice period, relocation, salary expectation |
| Career and vibe | Target roles, working style, motivation, interests |

- A field that isn't shared is never sent to the model.
- A logistics field also needs the logistics opt-in (C26).
- Shared contact details and links are quoted exactly as typed, and count as approved links.
- Pronouns set how the bot refers to the owner; without them it says "they".
- Gender and identity are not collected: section 6 always declines protected questions.
- The share switch covers the profile only. A detail that is also in an approved document can still be quoted from there.

### Owner's answers
- A question and an answer written by the owner, searched like document content and cited as written by the owner.
- Live as soon as it is saved. It can be edited, switched off or deleted.
- The scope policy still applies: an answer can't make the bot discuss a protected topic.
- The app lists unanswered visitor questions. Answering one creates an entry; it can also be dismissed.

### Documents
The app accepts PDF and Word. The API also takes Markdown and text, which the app can offer later. An edit to an approved document takes effect at once.

### Chat preview
The real widget, built from the same code as on a website, sits in the corner of every screen.

- It is signed in by the login cookie, so it needs no chat key and doesn't replace the live one.
- It answers as it would for a visitor: approved documents and shared profile fields only.
- Its questions don't count against the visitor limit and aren't added to unanswered questions. They still cost model calls.

### Visitor analytics
Home shows the last 30 days: chats, questions, how many were answered, questions per day, the jobs and projects that answers cited most, and the most common questions.

- The owner's preview questions are marked and never counted. Questions saved before the mark existed aren't counted either.
- A chat is one browser session, not one person. Visitors aren't tracked.
- The language model groups questions that mean the same. Each group is labelled with a question a visitor really asked, so nothing the model writes is shown.

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /api/v1/chat/owner` | Widget key | The owner's name, for the widget |
| `GET`/`PUT /api/v1/booking` | Owner | The booking link |
| `GET`/`PUT /api/v1/colors` | Owner | The widget's colours |
| `GET /api/v1/chat/history` | Chat key | This session's last 7 days |
| `GET`/`PUT /api/v1/avatar` | Owner | The chat picture |
| `POST /api/v1/documents/process` | Owner | Process the waiting uploads |
| `GET`/`PUT /api/v1/model` | Owner | Their own language model |
| `GET /api/v1/analytics` | Owner | The numbers above, by the owner's time zone |

### Similar entries
Two documents often describe the same job or degree, sometimes with different dates or names. The owner sees such entries together, with the file each came from and what differs, and decides.

- Only facts are compared, between different documents. Skills are left out: a repeated skill says nothing new.
- Code suggests the matches from kind, names and dates. No model is called, and nothing changes until the owner decides.
- **Combine** turns several into one: the owner picks the right title, employer and dates, edits the joined descriptions and skills, and the others are left out, with their links moved to the one kept. It can be undone, and is undone by itself if the file holding the combined entry is deleted or replaced. **Keep one** switches the others off, which can be undone. **Edit** corrects an entry first. **Keep separate** records that they differ, so they aren't suggested again.
- The same wording also sits in the text sections. For each entry left out, the section it came from is shown beside the entry that was kept, to correct, leave out or mark as fine. A heading above a section can't be corrected.

| Endpoint | Access | Purpose |
|---|---|---|
| `GET /api/v1/similar` | Owner | Groups of similar entries |
| `POST /api/v1/similar/keep-both` | Owner | Record that entries are different things |
| `POST /api/v1/similar/combine` | Owner | Turn several entries into one |
| `POST /api/v1/similar/{fact_id}/separate` | Owner | Undo a combination |
| `GET /api/v1/similar/sections` | Owner | Text around left-out entries |
| `POST /api/v1/similar/sections/checked` | Owner | Mark that text as fine |

### Widget
Keys are stored hashed, so an existing chat key can't be shown. The app makes a new one, shows it once, and stops the old one after a warning.

### New endpoints
| Endpoint | Access | Purpose |
|---|---|---|
| `POST /api/v1/login`, `POST /api/v1/logout`, `GET /api/v1/me` | Email and password, then cookie | Sign in and out |
| `GET`, `PUT /api/v1/profile` | Owner | Questionnaire and share switches |
| `GET`, `POST /api/v1/answers`, `PATCH`, `DELETE /api/v1/answers/{id}` | Owner | Owner's answers |
| `GET /api/v1/gaps`, `DELETE /api/v1/gaps/{id}` | Owner | Unanswered questions, grouped by wording; dismiss one. `POST /api/v1/answers` with its `gap_id` answers it |
| `POST /api/v1/chat-key` | Owner | Replace the chat key |

---

## 15. Change log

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
| 2026-12-25 | Evals (milestone 3) move to the end, after more documents have been added and tried |
| 2026-12-25 | Switched the LLM to OpenAI's gpt-6-luna before adding real documents (C19) |
| 2026-12-26 | Traces can go to a LangSmith agent; the owner uses the agent `taars` (section 11) |
| 2026-12-26 | Added the owner app: dashboard, simple login, questionnaire and owner's answers (C27 to C29, section 14). Login and the gap report move forward |
| 2026-12-26 | The owner app includes a preview of the real chat widget (section 14) |
| 2026-12-26 | Filling in a profile field shares it by default in the app (section 14) |
| 2026-12-26 | Cited links are written under the answer as well as in the sources (section 7) |
| 2026-12-27 | Conflict detection moves forward as similar entries the owner decides on (section 14) |
| 2026-12-27 | Dashboard restyle agreed (C30): look and sidebar, then Home and Documents, then Profile, Answers and Review |
| 2026-12-27 | Forms are split into steps, tabs and one-at-a-time views (C31) |
| 2026-12-27 | The dashboard opens on a Home page listing what needs the owner's attention (section 14) |
| 2026-12-27 | Similar entries can be combined into one, and taken apart again (section 14) |
| 2026-12-27 | Visitor analytics on the Home page (section 14) |
| 2026-12-27 | One source for the owner's name (C32) |
| 2026-12-26 | Pay figures in documents are never given to visitors (C33), after the evals showed a leak |
| 2026-12-26 | Private details are removed at ingestion (C34), ahead of the rest of milestone 5 |
| 2026-12-26 | Booking prompt in the widget (C35) |
| 2026-12-26 | Asking to meet shows the booking prompt (C35) |
| 2026-12-26 | Small talk gets a fixed reply (C36) |
| 2026-12-26 | Widget colours set from the dashboard (C37) |
| 2026-12-26 | Removed v1 (C38) |
| 2026-12-26 | Sign-up, and login providers (C39) |
| 2026-12-26 | Visitors get their chat back (C40) |
| 2026-12-26 | Custom chat picture (C41) |
| 2026-12-27 | Uploads are processed on request, not by polling (C42) |
| 2026-12-27 | Owners can choose their own language model (C43) |
| 2026-12-27 | The server's default model is now NVIDIA's free Nemotron (C44) |
