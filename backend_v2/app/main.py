"""The FastAPI application."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import rate_limit, tracing
from app.login_throttle import LoginThrottle
from app.owner_llm import OwnerModels
from app.api import analytics, answers, avatar, booking, chat, chat_key, colors, documents, gaps, login, model, profile, review
from app.api import settings as settings_api
from app.api import similar
from app.config import Settings
from app.embeddings import create_embedder
from app.ingestion import pipeline, runner
from app.ingestion.pipeline import Job
from app.llm import create_llm
from app.storage.db import create_engine, create_session_factory
from app.storage.files import LocalFileStorage

settings = Settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Creating the engine does not connect, so the app starts without a database.
    engine = create_engine(settings.app_database_url)
    app.state.sessions = create_session_factory(engine)
    app.state.storage = LocalFileStorage(settings.upload_dir)
    app.state.max_upload_bytes = settings.max_upload_bytes
    # Needed with or without the job loop: edited text is embedded by the API.
    app.state.embedder = create_embedder(settings)
    app.state.llm = create_llm(settings)
    app.state.models = OwnerModels(app.state.sessions, settings, app.state.llm)
    app.state.tracer = tracing.create_tracer(settings)
    app.state.login_throttle = LoginThrottle(enabled=settings.login_throttle)
    app.state.signup_enabled = settings.signup_enabled
    valkey = rate_limit.connect(settings.valkey_url)
    app.state.rate_limiter = rate_limit.RateLimiter(valkey, settings.chat_daily_limit)

    job_loop = None
    # Set by the Process button. The job loop waits for it.
    app.state.process_uploads = asyncio.Event()
    if settings.ingestion_mode == "embedded":

        async def process(job: Job) -> None:
            await pipeline.process_document(
                job,
                app.state.sessions,
                app.state.storage,
                await app.state.models.for_owner(job.owner_id),
                app.state.embedder,
            )

        job_loop = asyncio.create_task(
            runner.run_when_asked(
                app.state.sessions,
                process,
                app.state.process_uploads,
                retry_seconds=settings.ingestion_retry_seconds,
            )
        )
    yield
    if job_loop:
        # A job cut off here is queued again at the next start.
        job_loop.cancel()
        with suppress(asyncio.CancelledError):
            await job_loop
    if app.state.tracer:
        app.state.tracer.client.flush()  # send what is still queued
    await valkey.aclose()
    await engine.dispose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
# The widget runs on the owner's own site. Only simple GETs are allowed from a
# browser elsewhere: no owner key header, and no changes.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])
app.include_router(chat.router)
app.include_router(login.router)
app.include_router(model.router)
app.include_router(profile.router)
app.include_router(answers.router)
app.include_router(gaps.router)
app.include_router(chat_key.router)
app.include_router(similar.router)
app.include_router(analytics.router)
app.include_router(avatar.router)
app.include_router(booking.router)
app.include_router(colors.router)
app.include_router(documents.router)
app.include_router(review.router)
app.include_router(settings_api.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
