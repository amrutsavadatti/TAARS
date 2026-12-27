# TAARS

A chat widget for a portfolio site. The owner uploads career documents and approves what
was extracted; hiring managers ask questions and get answers grounded in that material.

| Folder | What it is |
|---|---|
| `backend_v2/` | API: FastAPI, LangGraph, PostgreSQL with pgvector |
| `dashboard_v2/` | Owner app: React |
| `widget/` | Chat widget embedded on the owner's site |

- [How to run it](backend_v2/README.md)
- [Architecture](backend_v2/docs/architecture.html)
- [Design and decisions](backend_v2/PRD.md)

The first version of TAARS is no longer in this branch. It is in the history of `main`.
