"""LangSmith traces of the chat flow, to see which step caused a bad answer.

A trace holds the visitor's question, the passages found and the answer, and
LangSmith stores it. So it is off unless TRACE_CHAT=true. LANGSMITH_TRACING is
deliberately not read, and document ingestion is never traced.
"""

from langchain_core.tracers.langchain import LangChainTracer
from langsmith import Client

from app.config import Settings

PROJECT = "taars-backend-v2"


def create_tracer(settings: Settings) -> LangChainTracer | None:
    """None when tracing is off. Raises if it's on without a key."""
    if not settings.trace_chat:
        return None
    if settings.langsmith_api_key is None:
        raise RuntimeError("TRACE_CHAT is on, so set LANGSMITH_API_KEY in backend_v2/.env.")
    client = Client(
        api_key=settings.langsmith_api_key.get_secret_value(),
        api_url=settings.langsmith_endpoint,
    )
    return LangChainTracer(client=client, project_name=PROJECT)
