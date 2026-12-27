# TAARS Backend v2: Tasks

Built from [PRD.md](PRD.md). The PRD says what and why; this file tracks the order of work.

**Next task:** milestone 4 (better retrieval).

## How we work
1. Do **one task**, then stop for review.
2. Each task ends with passing tests and a short summary: what changed, which files to read first, and how to try it.
3. The next task starts only after you approve.
4. If a task grows past roughly 300 lines of non-test code, split it.
5. Add a dependency only in the task that first needs it.
6. If a decision changes, update the PRD first, then this file.
7. Record new concerns and edge cases in [CONCERNS.md](CONCERNS.md).

**Status:** `[ ]` to do · `[~]` ready for your review · `[x]` approved

Milestones 1 and 2 are detailed. Later ones are rougher on purpose, and get refined once we've learned from the earlier work.

---

## Milestone 1: Ingestion
**Result:** upload a made-up resume, approve it, and see its chunks, facts and links stored for the right owner only.

### Foundation
| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **1.1 Project skeleton** | uv project, settings, FastAPI app with `/health`, pytest | App starts, `/health` responds, one test passes |
| [x] | **1.2 Database** | v2's own Postgres and Valkey in Docker, connection code, migrations, `owners` table | One command creates the schema from nothing |
| [x] | **1.3 Owner keys** | `api_keys` table with hashed keys; a public chat key and a secret owner key; command to create an owner | Each key resolves to its owner; a chat key is rejected on owner endpoints |
| [x] | **1.4 Tenant isolation** | `documents` table, row-level security, a database session tied to one owner | With no filter in the query, Maya still can't see Sam's rows |

### Upload and jobs
| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **1.5 File storage** | `save / open / delete` interface with a local disk version | Files land in the owner's folder; unsafe filenames can't escape it |
| [x] | **1.6 Upload API** | Upload, list and detail endpoints; type, size and duplicate checks; creates a job | An upload returns "queued"; a repeat upload is recognized |
| [x] | **1.7 Job runner** | Claim, complete, fail and retry; loop inside the API; placeholder pipeline | A job runs to completion, retries on failure and survives a restart |

### Reading documents
| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **1.8 Markdown and text parsers** | The shared block format, and the two simplest parsers | Headings, lists, code and links are kept in order |
| [x] | **1.9 DOCX parser** | Word documents to blocks, including hyperlinks | A sample file gives the expected blocks |
| [x] | **1.10 PDF parser** | Inferred headings, page numbers, embedded hyperlinks | A sample resume gives sensible sections; a scanned PDF fails with a clear message |

### Understanding documents
| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **1.11 LLM client and classifier** | Swappable LLM client (NVIDIA, plus a fake for tests); document type label; uploads are parsed, labelled and saved with the label | Sample documents get the right label |
| [x] | **1.12 Chunker** | Splitting by type and structure, with context prefixes; no LLM | Sample documents split where a person would expect |
| [x] | **1.13 Facts and links** | `facts` and `links` tables; extraction with a source for each item | Facts from a sample resume point back to the right text |
| [x] | **1.14 Embeddings and index** | `chunks` table, OpenAI embeddings (plus a fake), keyword index | Chunks are stored; running it twice creates no duplicates |

### Going live
| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **1.15 Review and approve** | View, edit, exclude and approve extracted content; edited text is re-embedded | Content becomes live only after approval |
| [x] | **1.16a Deletion** | Delete a document with everything it produced | Deletion leaves nothing behind |
| [x] | **1.16b Versions** | Replace a document safely | The old version stays live until the new one is approved |
| [x] | **1.17 Milestone check** | One script running the whole flow for two made-up owners | Everything works with real models, and isolation holds |

---

## Milestone 2: Basic answers
**Result:** the PRD's worked example (section 5) works in the real widget.

| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **2.1 Hybrid search** | Vector and keyword search merged by rank; a debug command | The command shows each result with both ranks |
| [x] | **2.2 Other lookups** | Facts, experience, section and link functions | Each works without an LLM and stays within one owner |
| [x] | **2.3 Conversations** | `conversations` and `messages` tables; load and save turns | Recent turns load in the right order |
| [x] | **2.4 Graph skeleton** | State, nodes and branches using placeholder logic | A three-part question fans out and joins again |
| [x] | **2.5 Analyze and scope** | Split questions, resolve follow-ups, apply the scope policy | Protected and unrelated parts are refused; the rest continue |
| [x] | **2.6 Research with tools** | LangChain `create_agent` with the five read-only tools and a 4-call limit | It finds evidence, stops at the limit, and can't switch owner |
| [x] | **2.7 Compose** | One streamed answer covering answers, gaps and refusals | Every part of the question is addressed |
| [x] | **2.8 Citations and links** | Check source IDs, attach stored URLs, strip any others, log gaps | An invented source or URL never reaches the visitor |
| [x] | **2.9 Chat endpoint** | Streaming endpoint using the current widget's events | The existing widget works unchanged |
| [x] | **2.9b Source popup** | Clicking a source in the widget opens a popup with that section of the extracted text, highlighted. A link source opens its URL. Needs a widget change and a chat-key endpoint | Only a cited section of an approved document can be opened; excluded text never shows |
| [x] | **2.10 Rate limits** | Per-visitor limits, with a fallback if Valkey is down | Limits still apply with Valkey stopped |
| [x] | **2.11 Milestone check** | Worked example in the widget, with LangSmith traces | You can follow each step of the answer in LangSmith |

---

## Milestone A: Owner app
**Result:** an owner signs in, sets up their profile, documents and answers, and gets a working widget (PRD section 14).

### Backend
| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **A.1 Simple login** | Email and password on owners, a command to set them, login, logout and session cookie | Owner endpoints work with the cookie or the owner key; one owner can't reach another's data |
| [x] | **A.2 Profile** | Questionnaire fields with share switches; read and save | Saved fields come back for that owner only |
| [x] | **A.3 Profile in answers** | Shared fields become evidence; pronouns set the wording | A shared field is answered; an unshared one never reaches the model |
| [x] | **A.4 Owner's answers** | Create, edit and delete; searched and cited in chat | A saved answer is used; a protected question is still declined |
| [x] | **A.5 Unanswered questions** | List and dismiss gaps; answering one closes it | An answered question leaves the list |

### React app (`dashboard_v2/`)
| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **A.6 Shell and sign in** | React and Vite app, API client, sign in and out | A signed-out visitor sees only the sign-in screen |
| [x] | **A.7 Profile screen** | Questionnaire form with share switches | Answers survive a reload |
| [x] | **A.8 Documents screen** | PDF and Word upload, progress, list, delete | An upload shows its progress to "ready to review" |
| [x] | **A.9 Review screen** | View, edit, exclude and approve extracted content; replace a document with a new version | A correction shows up in chat after approval |
| [x] | **A.10 Answers screen** | Own answers and unanswered questions | Answering a gap makes the bot answer it |
| [x] | **A.11 Chat preview** | The real widget on every screen, signed in by the login cookie | It answers like the public widget, without using the visitor limit or logging gaps |
| [x] | **A.12 Widget screen and check** | New chat key, embed code, full run from sign-in to chat | A made-up owner gets a working widget from the app |

---

## Milestone B: Similar entries
**Result:** when two documents describe the same thing, the owner sees both and decides (PRD section 14).

| | Task | What gets built | Done when |
|---|---|---|---|
| [x] | **B.1 Find similar entries** | Match facts across documents by kind, names and dates; remember "keep both" | Two made-up documents about one job are grouped; two different jobs aren't |
| [x] | **B.2 Decide in the dashboard** | See each group with its sources and differences; keep one, edit, or keep both | The entries left out stop being used, and can be brought back |
| [x] | **B.3 Matching text sections** | Show the sections that still hold a left-out wording, to correct or leave out | A wrong date can be removed from everything the chat reads |

---

## Milestone 3: Evals
**Result:** one command gives a baseline score.

| | Task | What gets built |
|---|---|---|
| [x] | **3.1 Test owner** | A fictional person with a realistic set of documents |
| [x] | **3.2 Question set** | About 40 questions with expected behavior, for you to review |
| [x] | **3.3 Retrieval score** | Whether the right evidence was found |
| [x] | **3.4 Answer score** | Support, coverage, refusals and links; saves a baseline |

## Milestone 4: Better retrieval
**Result:** each addition is kept only if the evals improve.

| | Task | What gets built |
|---|---|---|
| [ ] | **4.1 Reranker** | Nemotron reranker, falling back to merged order if unavailable |
| [ ] | **4.2 Tools vs fixed steps** | Compare the tool loop with fixed retrieval on quality, speed and cost |
| [ ] | **4.3 Tuning** | Improve chunking, prompts and search using the failures found |
| [ ] | **4.4 Clickable links** | Flag dead links during ingestion; small widget change to show URLs |

## Milestone 5: Product features
| | Task | What gets built |
|---|---|---|
| [x] | **5.1 Sensitive content** | Remove pay, age, health and marital status at ingestion; flag phone numbers and addresses before approval. Done ahead of milestone 4 |
| [ ] | **5.3 Job fit** | Long input by POST; requirements grouped as strong, partial or not mentioned |
| [ ] | **5.4 Job fit in the widget** | Let visitors paste a job description |

## Milestone 6: Launch readiness
| | Task | What gets built |
|---|---|---|
| [ ] | **6.1 OAuth login** | Replaces the simple email and password login from A.1 |
| [ ] | **6.2 Abuse controls** | Allowed domains and a daily spending cap per owner |
| [ ] | **6.3 Privacy** | Conversation retention, visitor notice, masked traces (needs O5) |
| [ ] | **6.4 Production models** | Choose paid models using the evals (needs O7) |
| [ ] | **6.5 Separate workers** | Decide whether they're needed; build leases and limits if so |
| [ ] | **6.6 Launch check** | Verify every security requirement and launch target in the PRD |

---

## What I need from you
| Before | Needed |
|---|---|
| 1.2 | Docker running, for v2's Postgres and Valkey |
| 1.11 (real calls) | `NVIDIA_API_KEY` in `backend_v2/.env` |
| 1.14 (real calls) | `OPENAI_API_KEY` in `backend_v2/.env` |
| 4.1 | `OPENROUTER_API_KEY` in `backend_v2/.env` |
| 5.3 | Decision P3 (job fit without a score) |
