"""Tracing is off unless switched on. Nothing here talks to LangSmith."""

import pytest
from langchain_core.callbacks import BaseCallbackHandler

from app import main, tracing
from app.config import Settings
from tests.test_chat import ask, client, evidence, owner, read  # noqa: F401 (fixtures)


class Steps(BaseCallbackHandler):
    """The names of the steps a trace would show."""

    def __init__(self) -> None:
        self.names: list[str] = []

    def on_chain_start(self, serialized, inputs, **kwargs) -> None:
        self.names.append(kwargs.get("name", ""))


def settings(**values) -> Settings:
    return Settings(_env_file=None, **values)


def test_it_is_off_by_default_even_if_langsmith_tracing_is_set(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.delenv("TRACE_CHAT", raising=False)

    assert tracing.create_tracer(settings(langsmith_api_key="k")) is None


def test_traces_go_to_the_agent_when_one_is_named():
    named = settings(trace_chat=True, langsmith_api_key="k", langsmith_agent_id="taars")
    unnamed = settings(trace_chat=True, langsmith_api_key="k", langsmith_agent_id=None)

    agent = tracing.create_tracer(named)
    assert agent.address["id"] == "taars"
    assert agent.project_name is None
    assert tracing.create_tracer(unnamed).project_name == tracing.PROJECT


def test_switching_it_on_without_a_key_says_so(monkeypatch):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="LANGSMITH_API_KEY"):
        tracing.create_tracer(settings(trace_chat=True))


def test_a_trace_shows_every_step_of_an_answer(client, owner, evidence):
    steps = Steps()
    main.app.state.tracer = steps

    try:
        read(ask(client, owner))
    finally:
        main.app.state.tracer = None  # shutdown expects a real tracer

    assert steps.names[0] == "chat"
    for step in ("load_context", "analyze", "research", "compose", "finalize"):
        assert step in steps.names


def test_nothing_is_traced_when_it_is_off(client, owner, evidence):
    assert main.app.state.tracer is None
    assert ask(client, owner).status_code == 200
