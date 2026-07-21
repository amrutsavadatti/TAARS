# Retrieval Quality and Dashboard Analytics PRD

Status: proposed

Parent: [TAARS Portfolio AI Assistant PRD](./PRD.md)

## Problem Statement

TAARS now uses the canonical profile plus published profile index as the active visitor answer path. The legacy document vector-store path has been removed, which reduces confusion, but answer quality is still hard to improve systematically.

The owner needs to know whether retrieval found the right profile evidence, why an answer was marked `SUPPORTED`, `PARTIAL`, or `UNANSWERABLE`, which visitor questions expose profile gaps, and which profile topics drive engagement. Without retrieval diagnostics and dashboard analytics, tuning becomes guesswork: thresholds, indexing, content edits, and prompt changes can be adjusted without knowing whether they improved the real visitor experience.

The next work should therefore focus first on retrieval quality and explainability, then on dashboard analytics that turn conversations and weak answers into actionable product signals. Embedding/index health remains important, but it is supporting infrastructure for retrieval quality rather than the main product headline.

## Solution

Build a retrieval quality and analytics workstream around the active `KnowledgeBackend` and `AnswerEngine` path.

The system will capture structured retrieval diagnostics for each answer plan, expose debug information to the owner/developer, and aggregate answer outcomes into dashboard views. The dashboard should make it clear which questions were answered well, which were partially supported, which were unanswerable, what evidence was selected, and what profile content should be improved.

The first implementation should use the existing PostgreSQL profile index and evidence metadata. It should avoid reintroducing document upload RAG or a parallel Chroma-style path.

## User Stories

1. As a portfolio owner, I want to see which evidence supported each answer, so that I can understand why TAARS answered the way it did.
2. As a portfolio owner, I want weak or missing evidence highlighted, so that I can improve my canonical profile instead of guessing.
3. As a portfolio owner, I want unanswered visitor questions clustered into content gaps, so that repeated missing topics become actionable.
4. As a portfolio owner, I want partial answers to identify the unsupported portion of the question, so that I know exactly what detail is missing.
5. As a portfolio owner, I want analytics grouped by projects, skills, experiences, education, certifications, achievements, and personal topics, so that I can see what visitors care about.
6. As a portfolio owner, I want answer status trends over time, so that I can tell whether quality is improving after profile edits.
7. As a portfolio owner, I want to inspect high-friction conversations, so that I can find questions that caused repeated clarification or weak answers.
8. As a portfolio owner, I want to know which profile items appear in high-intent conversations, so that I can understand what attracts qualified visitors.
9. As a developer, I want retrieval debug output with vector score, lexical overlap, final relevance, source type, source id, and selected rank, so that retrieval tuning is measurable.
10. As a developer, I want an evaluation set of representative questions and expected evidence ids, so that retrieval changes can be compared before release.
11. As a developer, I want embedding/index health surfaced in status responses, so that retrieval quality problems are not mistaken for prompt problems.
12. As a developer, I want the active backend name, backend version, snapshot version, and provider fallback state recorded for answers, so that historical behavior can be reproduced.
13. As a visitor, I want TAARS to answer only from relevant owner-approved evidence, so that answers remain trustworthy.
14. As a visitor, I want TAARS to say when the published profile does not contain enough information, so that uncertainty is not hidden.

## Implementation Decisions

- Keep `KnowledgeBackend` as the main retrieval boundary. Add diagnostics there rather than creating a second retrieval service.
- Keep `AnswerEngine` as the answer-planning boundary. It should receive evidence candidates plus diagnostic details and decide answer status from that plan.
- Store answer metadata with enough detail to reproduce a completed answer: snapshot version, backend name/version, answer status, selected evidence, and retrieval diagnostic summary.
- Add a retrieval debug API for owner/developer use. It should return query terms, expanded terms, candidate scores, lexical overlap, vector score, final relevance, selected evidence, and answer status.
- Add dashboard analytics APIs before polishing visualization. The frontend can start with tables and simple trend cards.
- Treat embedding/index health as part of index status: requested provider, actual provider, fallback used, last error summary, indexed chunk count, indexed snapshot version, and indexed timestamp.
- Do not reintroduce `/api/v1/ingest`, document vector-store retrieval, Chroma, or file-based chunk ingestion.
- Resume import remains a profile drafting helper only. It should not directly change visitor answer retrieval until the owner saves, publishes, and indexes the profile.

## Testing Decisions

- Test through the highest useful seams: profile publication/indexing, retrieval debug API, answer planning, and analytics API responses.
- Retrieval tests should assert selected evidence ids and answer status, not fragile prose.
- Dashboard analytics tests should assert aggregation behavior from stored conversations/messages/evidence, not UI implementation details.
- Add focused test fixtures with representative profile records: current role, older role, project, skill, education, certification, achievement, approved personal topic, and private/non-public item.
- Include cases for directly answerable questions, partial questions, unanswerable questions, broad recruiter questions, skill questions requiring concrete examples, chronology questions, and prompt-injection/off-topic requests.
- Keep frontend tests light until the analytics API contracts stabilize.

## Out of Scope

- Rebuilding the removed document-upload RAG path.
- Adding Chroma or another vector store.
- Full multi-tenant auth hardening.
- Cognee A/B testing.
- Automated outreach or follow-up emails.
- Pixel-perfect dashboard design before analytics contracts are clear.

## Further Notes

Suggested first slices:

1. Retrieval debug endpoint over the active profile index.
2. Local retrieval evaluation fixture and runner.
3. Answer metadata persistence improvements for diagnostics.
4. Content gap aggregation from `PARTIAL` and `UNANSWERABLE` answers.
5. Dashboard analytics API for answer status, topic interest, recurring gaps, and evidence usage.
6. Minimal dashboard panels for quality, gaps, and topic interest.
7. Embedding/index health status surfaced in API and dashboard.

The highest-value next slice is the retrieval debug endpoint plus a tiny eval set. That gives every later dashboard and tuning decision a factual base.
