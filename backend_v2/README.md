# TAARS v2

A portfolio owner uploads career documents, approves what was extracted, and visitors
ask about them in a chat widget.

| Folder | What it is | Address when running |
|---|---|---|
| `backend_v2/` | API (FastAPI, LangGraph) | http://127.0.0.1:8010 |
| `dashboard_v2/` | Owner app (React) | http://localhost:5174 |
| `widget/` | Visitor chat widget | built into the dashboard |

More: [PRD.md](PRD.md) (decisions), [docs/architecture.html](docs/architecture.html) (diagrams),
[CONCERNS.md](CONCERNS.md) (known problems), [TASKS.md](TASKS.md) (order of work).

## What you need

- Docker (Postgres and Valkey)
- [uv](https://docs.astral.sh/uv/) (it installs Python 3.13 if needed)
- Node 20.19 or newer
- An OpenAI API key

## First-time setup

Paths are from the repository root.

```bash
cd backend_v2
cp .env.example .env              # then put NVIDIA_API_KEY and OPENAI_API_KEY in .env
docker compose up -d --wait       # Postgres on 5433, Valkey on 6380
uv sync
uv run alembic upgrade head       # create the tables

cd ../widget && npm install
cd ../dashboard_v2 && npm install
```

Don't overwrite a `.env` you already have.

### Create your account

Once it is running, open http://localhost:5174 and click **Create an account**. Then make a
chat key on the **Widget** screen for the embed code.

Anyone who can reach the app can do this, and their use is billed to your OpenAI key. Set
`SIGNUP_ENABLED=false` in `.env` before hosting it.

From the terminal instead, which also gives an owner key for scripts:

```bash
cd backend_v2
uv run python -m app.create_owner "Your Name"       # prints owner_id and two keys, once only
uv run python -m app.set_login OWNER_ID you@example.com   # asks for a password
```

## Run it

Start Docker first, then use two terminals.

```bash
# Terminal 1: the API
cd backend_v2
docker compose up -d --wait
uv run alembic upgrade head       # needed after pulling new code
uv run uvicorn app.main:app --host 127.0.0.1 --port 8010
```

```bash
# Terminal 2: the dashboard (rebuilds the widget first)
cd dashboard_v2
npm run dev
```

Open http://localhost:5174 and sign in.

- Run **one** API process: it also processes uploads, when you ask it to.
- To trace chats once, without editing `.env`: put `TRACE_CHAT=true` before `uv run uvicorn`.
- Restart the API after changing Python code or `.env`, or add `--reload`.
- After changing widget code: `npm run widget` in `dashboard_v2`, then reload the page.

### Stop it

`Ctrl+C` in both terminals, then `docker compose stop` in `backend_v2`. Your data is kept.

## Use it

1. **Profile:** fill in what you're happy to share.
2. **Documents:** upload a resume or project write-up (PDF, Word, Markdown or text, up to 10 MB),
   then press **Process uploads**. Nothing is read until you do.
3. **Review** each document and **approve** it. Nothing reaches visitors before this.
4. Try the chat in the corner of the dashboard. Your own questions aren't counted.
5. **Widget:** set the colours and booking link, and copy the embed code.
6. **Model** (optional): use your own model and API key. The server needs `SECRETS_KEY` first:
   `echo "SECRETS_KEY=$(openssl rand -base64 32)" >> .env` in `backend_v2`, then restart the API.

The embed code points at your computer until TAARS is hosted.

### Try the widget on a separate page

Put the embed code from the **Widget** screen into any HTML file, then serve its folder:

```bash
python3 -m http.server 8011 --bind 127.0.0.1 --directory path/to/folder
```

Open http://127.0.0.1:8011. Keep the API and dashboard running. Don't commit the file.

## Settings

`backend_v2/.env` holds your settings; [.env.example](.env.example) lists the useful ones and
[app/config.py](app/config.py) all of them. A variable set in the shell wins over the file.

## Tests and evals

```bash
cd backend_v2 && uv run pytest -q        # needs Docker running; uses fake models
cd dashboard_v2 && npm test && npm run build
```

Tests use their own database (`taars_v2_test`), so your data is safe.

Evals call the real models and cost a little. They use a made-up owner; see
[evals/README.md](evals/README.md), and log results in [evals/JOURNAL.md](evals/JOURNAL.md).

## When something goes wrong

| Problem | Try |
|---|---|
| Connection refused on 5433 | Start Docker, then `docker compose up -d --wait` |
| "relation does not exist" or "column does not exist" | `uv run alembic upgrade head` |
| Upload stays queued or fails | Press **Process uploads**. If it fails, read the API's terminal |
| "Set the model's API key" | `NVIDIA_API_KEY` in `backend_v2/.env`, then restart the API |
| Too many failed sign-ins | `LOGIN_THROTTLE=false` in `.env` (local only), then restart |
| Forgot your password | Run `app.set_login` again with the same owner ID |
| "Today's question limit" | Test from the dashboard, or raise `CHAT_DAILY_LIMIT` |
| Port already in use | An earlier run is still going: `lsof -i :8010` shows it |
| A bad answer | Was the document approved? Is the fact in it? Turn tracing on and look |

## Start over

This **permanently deletes** every account, document and chat in v2:

```bash
cd backend_v2
docker compose down -v && rm -rf data/uploads
```

Then repeat the first-time setup from `docker compose up`, and create your account again.
