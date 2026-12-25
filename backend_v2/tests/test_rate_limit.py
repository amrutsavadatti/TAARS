"""Daily question limits. Some tests need the Valkey from docker compose."""

import asyncio
import uuid
from datetime import date

import pytest

from app import main, rate_limit
from app.api.chat import LIMIT_MESSAGE
from app.rate_limit import RateLimiter, connect
from tests.test_chat import ask, client, evidence, owner, read  # noqa: F401 (fixtures)

LIMIT = 3
UP = "redis://localhost:6380/15"
DOWN = "redis://localhost:1/0"
MONDAY, TUESDAY = date(2026, 3, 2), date(2026, 3, 3)


def run(scenario, url=DOWN, limit=LIMIT):
    async def wrapper():
        valkey = connect(url)
        try:
            return await scenario(RateLimiter(valkey, limit))
        finally:
            await valkey.aclose()

    return asyncio.run(wrapper())


async def times(limiter, count, who="10.0.0.1", session="s1", owner_id=None, day=MONDAY):
    owner_id = owner_id or uuid.UUID(int=1)
    return [await limiter.allow(owner_id, who, session, day) for _ in range(count)]


@pytest.mark.parametrize("url", [UP, DOWN])
def test_questions_past_the_limit_are_refused(url):
    who = str(uuid.uuid4())  # so counts left in Valkey by earlier runs don't matter

    allowed = run(lambda lim: times(lim, 5, who=who, session=who), url)

    assert allowed == [True] * LIMIT + [False] * 2


def test_a_new_session_does_not_reset_the_address():
    async def scenario(limiter):
        await times(limiter, LIMIT)
        return await times(limiter, 1, session="another")

    assert run(scenario) == [False]


def test_a_new_address_does_not_reset_the_session():
    async def scenario(limiter):
        await times(limiter, LIMIT)
        return await times(limiter, 1, who="10.0.0.2")

    assert run(scenario) == [False]


def test_each_owner_and_each_day_count_separately():
    async def scenario(limiter):
        await times(limiter, LIMIT)
        other = await times(limiter, 1, owner_id=uuid.UUID(int=2))
        return other + await times(limiter, 1, day=TUESDAY)

    assert run(scenario) == [True, True]


def test_one_ipv6_network_counts_as_one_visitor():
    async def scenario(limiter):
        for n in range(LIMIT):
            await times(limiter, 1, who=f"2001:db8:1:2::{n}", session=f"s{n}")
        same = await times(limiter, 1, who="2001:db8:1:2:ffff::9", session="new")
        return same + await times(limiter, 1, who="2001:db8:1:3::1", session="other")

    assert run(scenario) == [False, True]


def test_the_count_survives_a_restart_of_the_api():
    who = str(uuid.uuid4())
    run(lambda limiter: times(limiter, LIMIT, who=who, session=who), UP)

    assert run(lambda limiter: times(limiter, 1, who=who, session=who), UP) == [False]


def test_valkey_stopping_part_way_does_not_reset_the_count():
    async def scenario(limiter):
        who = str(uuid.uuid4())
        await times(limiter, LIMIT, who=who, session=who)
        limiter.valkey = connect(DOWN)
        return await times(limiter, 1, who=who, session=who)

    assert run(scenario, UP) == [False]


def test_memory_is_bounded(monkeypatch):
    monkeypatch.setattr(rate_limit, "MAX_MEMORY_KEYS", 2)

    async def scenario(limiter):
        await times(limiter, 1)
        refused = await times(limiter, 1, who="10.0.0.2", session="s2")
        return refused, len(limiter.memory)

    assert run(scenario) == ([False], 2)  # nowhere to count, so nothing gets through


def test_the_chat_sends_the_event_the_widget_knows(client, owner, evidence, monkeypatch):
    monkeypatch.setattr(main.app.state.rate_limiter, "daily_limit", 1)
    ask(client, owner)
    calls = len(main.app.state.llm.calls)

    events, _ = read(ask(client, owner))

    assert events == [
        ("rate_limit", {"message": LIMIT_MESSAGE, "lead_capture": False}),
        ("message", "[DONE]"),
    ]
    assert len(main.app.state.llm.calls) == calls  # no model was called


def test_the_default_limit_is_thirty(client):
    assert main.app.state.rate_limiter.daily_limit == 30
