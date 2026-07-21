# TAARS Phase-One Vertical Slice Breakdown

Status: in-progress

Parent: [TAARS Portfolio AI Assistant PRD](./PRD.md)

This breakdown turns the phase-one PRD into tracer-bullet issues. Each slice delivers a narrow, demoable path through the required data model, application behavior, API, UI, and tests.

Reference questions for the next retrieval slice live in [NEXT-SLICE-QUESTIONS.txt](./NEXT-SLICE-QUESTIONS.txt).

## Implementation Status

- Slice 1 is done: the repo has an end-to-end profile publish, index, ask, evidence metadata, and widget chat test path.
- Slice 2 is mostly done: versioned drafts/snapshots, validation, stale-index behavior, atomic activation, and rollback are implemented; required qualitative outcomes and required project dates still need tightening.
- Slices 3, 4, 5, 6, 7, 8, and 9 have partial implementation, with chronology, owner-emphasis, retrieval-quality basics, and first-pass ranking/chunking now implemented.
- Slice 10 is not done.

The current highest-value next slice after this is deeper chronology and owner-emphasis behavior: make broad/current/trajectory questions reliably choose representative evidence before starting Cognee.

## Proposed Slices

### 1. Publish One Experience and Answer with pgvector Evidence

**Status:** Done

**Blocked by:** None

**User stories covered:** 1, 3, 4, 23, 26, 29, 33-36, 87, 90, 92, 101-103

Establish the first complete tracer path: create a minimal owner profile and experience in the Profile UI, persist canonical data in PostgreSQL, publish it, index it through the PostgreSQL/pgvector backend, ask a question in the widget, and receive a grounded answer with expandable evidence references.

This slice also establishes the application seams that later slices extend: canonical profile storage, published snapshots, normalized evidence candidates, retrieval backend selection, the answer engine, and one complete chat turn.

Implemented evidence:

- `backend/tests/test_profile_indexing.py` covers draft save, publish, index, ask, and retrieval debug.
- `backend/tests/test_grounded_chat.py` covers widget chat metadata and stored evidence.
- Active APIs include `/api/v1/profile/index`, `/api/v1/ask`, and `/api/v1/profile/retrieval-debug`.

### 2. Make Profile Publication Versioned and Recoverable

**Status:** Mostly done

**Blocked by:** 1

**User stories covered:** 24-32, 47-50, 55

Extend the tracer path with draft isolation, minimum-profile validation, required month-and-year dates, explicit ongoing status, required qualitative outcomes, immutable published snapshots, backend indexing readiness, atomic activation, and rollback.

The currently published version remains answerable while a new version is being validated and indexed. Invalid or incomplete items cannot enter a published snapshot.

Implemented evidence:

- `backend/tests/test_profile_publication.py` covers draft isolation, publication validation, snapshot reload, active published profile isolation, and duplicate publish behavior.
- `backend/tests/test_profile_indexing.py` covers stale index detection, re-indexing, and rollback through `/api/v1/profile/versions/{version}/activate`.

Remaining work:

- Require qualitative `outcome` for experiences and projects before publication.
- Decide whether project start/end dates are required for phase one, then align backend and dashboard validation.

### 3. Connect Projects and Skills Through Demonstrated Evidence

**Status:** Partial

**Blocked by:** 2

**User stories covered:** 5, 6, 8-11, 39, 51-52

Add project and skill management to the Profile UI and canonical model. Projects exist independently and can link to experiences or education. Skills are normalized with owner approval and explicitly connected to the work that demonstrates them.

Visitors can ask about a project or skill and receive answers grounded in the relevant contribution, qualitative outcome, optional verified metrics, technologies, and linked experience evidence.

Implemented:

- Profile draft/snapshot schema, dashboard sections, chunking, and tests cover projects and skills as independent profile records.
- Skill and project questions can retrieve grounded evidence.

Remaining work:

- Explicit project-to-experience or project-to-education links are not complete.
- Skill normalization approval and explicit demonstrated-skill relationships are not complete.

### 4. Answer Career Chronology Across Organizations, Roles, and Education

**Status:** Partial

**Blocked by:** 2

**User stories covered:** 7, 22, 38, 40, 47-48, 53-54

Add canonical organizations, separate role records for promotions, visual grouping by organization, education entries, and explicit current or ongoing status.

Visitors can ask about the current role, a historical role, education, or overall career chronology. Retrieval returns representative evidence across the requested timeline instead of allowing the newest item to crowd out relevant history.

Current state:

- Education entries and dated experiences exist.
- Chronology questions now use representative timeline ranking across education and experiences.

Implemented:

- Detect chronology and trajectory questions such as "walk me through Amrut's career."
- Select representative evidence across current roles, historical roles, and education instead of returning only the highest-scoring recent chunks.
- Preserve direct-answer behavior for specific questions about a named role, school, project, or skill.
- Add eval cases for career timeline, current role, older-but-explicitly-relevant work, and education chronology.

Remaining work:

- Canonical organizations, promotion grouping, and Profile UI grouping are not complete.

### 5. Let Owners Control Emphasis and Public Visibility

**Status:** Partial

**Blocked by:** 3, 4

**User stories covered:** 12, 14-22, 37, 55, 78

Complete the phase-one Profile view with achievements, approved personal topics, per-item visibility, featured state, public display rank, and answer priority.

Broad questions reflect owner-selected emphasis, while explicit questions continue to prefer the most relevant evidence. Private information is excluded before indexing. Display order and answer priority have linked defaults but remain independently editable.

Implemented:

- Profile sections include achievements, approved personal topics, visibility, and display ordering.
- Private projects and unapproved personal topics are excluded from indexing.
- Featured state, display order, and answer priority are now preserved into profile chunks and used as bounded retrieval ranking signals.
- Detect broad summary questions such as "what should I know about Amrut?", "give me a quick overview", and "what is Amrut best known for?"
- Use featured state, answer priority, and display order as stronger signals for broad questions across experiences, projects, achievements, and approved personal topics.
- Keep explicit relevance dominant for targeted questions, including older work that directly matches the visitor's wording.
- Add eval cases for broad summary, featured work, important projects, current projects, and broad background questions.
- The Profile UI exposes owner controls for featured state, answer priority, current status, visibility or approval, and editable display rank across the item types that support those fields.
- Per-item visibility is available for experiences, projects, skills, education, certifications, and achievements; approved personal topics remain the personal-topic publication gate.

Remaining work:

- Skill normalization approval is still not complete.

### 6. Preserve Conversation Continuity and Expose Transcripts

**Status:** Partial

**Blocked by:** 1

**User stories covered:** 43-46, 57-63, 80, 82, 105

Store each completed visitor and assistant message as an immutable row linked to a conversation. Maintain bounded recent context, a running summary, active topics, and resolved references without resending the entire transcript on every turn.

Add the Conversations dashboard view with ordered transcript display, pagination or incremental loading, search, answer status, profile version, retrieval backend, and supporting evidence. Visitor statements remain conversation context and never become owner-profile facts.

Implemented:

- Chat stores user and assistant messages, answer status, profile version, backend version, and supporting evidence.
- `/api/v1/conversations` and `/api/v1/conversations/{conversation_id}` expose transcripts.
- Recent session context is used for generation.

Remaining work:

- Pagination/search, running summaries, active topics, and resolved references are not complete.

### 7. Turn Unsupported Questions into Actionable Content Gaps

**Status:** Partial

**Blocked by:** 5, 6

**User stories covered:** 41-42, 64-69, 73, 79

Implement `SUPPORTED`, `PARTIAL`, and `UNANSWERABLE` answer outcomes across retrieval, answer generation, transcript storage, and UI presentation.

Cluster legitimate unsupported questions into content gaps, record only the unsupported portion of partial questions, link gaps to relevant profile items, track frequency and session intent, and expose an actionable Content Gaps dashboard view.

Implemented:

- `SUPPORTED`, `PARTIAL`, and `UNANSWERABLE` statuses are produced and stored.
- Weak answers can create or increment `content_gaps`.
- `/api/v1/content-gaps` exposes gap list/update behavior.
- Multi-part questions are scored per allowed subquestion so supported-plus-missing questions become `PARTIAL`.
- Answer metadata and retrieval debug responses expose `unsupported_questions`.
- Partial content gaps prefer the unsupported subquestion instead of storing the whole visitor message.
- Stored assistant messages persist answer metadata JSON so transcripts can show unsupported subquestions.

Remaining work:

- Gap clustering is simple normalized-question matching, not semantic clustering.
- Session intent and high-friction conversation signals are not complete.

### 8. Reject Unrelated and Adversarial Use Without Polluting Gaps

**Status:** Partial

**Blocked by:** 7

**User stories covered:** 56, 69, 83-86

Add deterministic input and output limits, scope enforcement, prompt-injection defenses, untrusted-profile-content handling, and tool-free bounded generation.

Benign out-of-scope, adversarial, spam, and resource-abuse requests receive cheap bounded responses and separate security events. They do not create content gaps or profile recommendations.

Implemented:

- The question planner blocks obvious external/live/off-topic subquestions before retrieval.
- The answer prompt treats profile evidence as untrusted data.
- Some off-topic terms are excluded from content gap creation.

Remaining work:

- Dedicated abuse/security event storage is not implemented.
- Prompt-injection and resource-abuse handling need broader deterministic tests.

### 9. Evaluate Publication and Surface Assistant Quality

**Status:** Partial

**Blocked by:** 5, 7, 8

**User stories covered:** 30-32, 61, 73, 81, 96-99, 104

Generate profile-specific evaluation cases for direct facts, chronology, relationships, partial answers, legitimate abstention, private data, off-topic requests, and prompt injection.

Block publication on critical failures and expose lower-severity warnings. Add the Quality dashboard view with evidence recall, irrelevant-evidence rate, supported-claim rate, correct abstention, chronology accuracy, latency, token usage, estimated cost, and retrieval diagnostics.

Implemented:

- Retrieval debug API returns planned subquestions, query terms, candidate scores, selected evidence, and answer status.
- Retrieval eval fixture and runner exist through `/api/v1/profile/retrieval-eval` and `scripts/eval_retrieval.py`.
- Analytics summary exposes status counts, weak-answer rate, gap count, evidence source types, and profile topic usage.
- Index status surfaces embedding provider/fallback health.
- Retrieval eval responses include pass rate and failed case ids.
- Analytics summary includes quality score, weak conversation count, high-friction conversation count, and open gap count.
- The dashboard surfaces quality score, weak conversations, eval pass rate, and unsupported subquestions.
- Long profile records are split into passage-level chunks while preserving source ids.
- Retrieval ranking now includes intent-aware source-type boosts, currentness boosts, featured/display-order/answer-priority boosts, and a bumped backend version.
- Retrieval eval responses include selected and expected source ids, using exact ids when eval fixtures provide them.
- Retrieval eval now covers chronology, broad summary, featured work, and older-but-explicitly-relevant work.

Remaining work:

- Publication is not blocked by profile-specific evaluation failures.
- Quality metrics for supported-claim rate, chronology accuracy, latency, token usage, and cost are not complete.
- Full retrieval diagnostic summaries are not yet persisted with each historical answer.
- Broad-question quality exists in retrieval eval but is not yet exposed as a distinct dashboard category.

### 10. A/B Test Cognee Against PostgreSQL/pgvector Retrieval

**Status:** Partial

**Blocked by:** 9

**User stories covered:** 90-94, 97

Implement the Cognee knowledge backend against the same indexing and normalized evidence-candidate contract as PostgreSQL/pgvector.

Both variants receive the same published canonical snapshot and use the same answer engine, model, prompt policy, verification, and presentation. Assignment remains stable within a session, backend versions are recorded, and the Quality view compares retrieval correctness, chronology, latency, and cost without mixing ingestion differences into the experiment.

Current state:

- The `KnowledgeBackend` contract exists for pgvector.
- A Cognee retrieval adapter exists behind the same `KnowledgeBackend` contract and keeps answer generation in TAARS.
- `RETRIEVAL_BACKEND` can select `postgres_pgvector`, `cognee`, or session-stable `ab`.
- Retrieval eval reports side-by-side backend results for pgvector and Cognee when Cognee/A-B mode is enabled.
- The dashboard shows per-backend eval pass counts.
- Answer metadata records retrieval experiment mode, assignment salt, backend, and backend version.
- Cognee runs behind an optional isolated local worker so its dependency stack does not force upgrades into the main TAARS backend.
- A local Cognee validation script checks TAARS configuration, optional worker health, and can run index/eval smoke tests against a local TAARS API.
- Retrieval eval cases are categorized, with `graph_advantage` cases for skill-project, project-outcome, and education-to-career relationship questions.
- Retrieval eval responses and the dashboard expose category summaries, per-backend summaries, and per-backend retrieval latency.

Remaining work:

- Harden Cognee worker packaging, credentials, process supervision, and dataset lifecycle cleanup beyond the local worker/API smoke.
- Add token and cost comparison metrics to the quality dashboard.

## Dependency Graph

```text
1 Minimal experience-to-answer tracer
├── 2 Versioned publication
│   ├── 3 Projects and skills
│   └── 4 Career chronology
│       └── 5 Emphasis and visibility
└── 6 Conversation continuity

5 + 6
└── 7 Content gaps
    └── 8 Scope and abuse controls

5 + 7 + 8
└── 9 Evaluation and quality
    └── 10 Cognee retrieval A/B
```

## Review Questions

1. Does the granularity feel right, or is any slice too coarse or too fine?
2. Are the dependency relationships correct?
3. Should any slices be merged or split before individual issue files are created?
