# TAARS Agent Notes

The system is `backend_v2/` (API), `dashboard_v2/` (owner app) and `widget/` (visitor chat).
The first version has been removed; it is only in git history.

- `backend_v2/PRD.md` is the source of truth. Read it before working in `backend_v2/`, and
  record decision changes in its section 2 and change log.
- `backend_v2/README.md` says how to run everything. `backend_v2/TASKS.md` holds the order of
  work and `backend_v2/CONCERNS.md` the known problems.
- Manage Python dependencies with uv, inside `backend_v2/`.
- Tests use fake models and made-up documents.
- Never print, commit or overwrite `backend_v2/.env`.

## Useful commands

```bash
cd backend_v2 && uv run pytest -q
cd dashboard_v2 && npm test && npm run build
```

## Debugging bad answers

Check these in order:

1. The document was processed and **approved**, and the fact's passage isn't excluded.
2. The question was split and labelled as expected.
3. Research found the evidence and judged it `enough` or `partial`.
4. The answer cites that evidence and stays within it.

Tracing (`TRACE_CHAT=true`) shows each step.
