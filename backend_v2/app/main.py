"""The FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import documents
from app.config import Settings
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
    yield
    await engine.dispose()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(documents.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
