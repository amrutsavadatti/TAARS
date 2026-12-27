"""Getting an earlier chat back. Every person here is made up."""

from tests.conftest import make_owner
from tests.test_chat import ask, client, evidence, owner, read  # noqa: F401  (fixtures)
from tests.test_jobs import admin

URL = "/api/v1/chat/history"


def history(client, owner, session_id="s1"):
    return client.get(URL, params={"api_key": owner.chat_key, "session_id": session_id}).json()


def test_a_past_answer_comes_back_with_its_status_and_sources(client, owner, evidence):
    events, answer = read(ask(client, owner))
    live = dict(events)

    (turn,) = history(client, owner)

    assert (turn["question"], turn["answer"]) == ("What did they build?", answer)
    assert turn["sources"] == live["answer_sources"]
    assert turn["metadata"]["status"] == live["answer_metadata"]["status"]
    assert turn["metadata"]["evidence"] == live["answer_metadata"]["evidence"]


def test_only_that_session_and_that_owner_see_it(client, owner, evidence):
    ask(client, owner)

    assert history(client, owner, "another-session") == []
    assert history(client, make_owner("Sam Example")) == []


def test_it_is_not_shown_after_a_week(client, owner, evidence):
    ask(client, owner)

    admin(
        "UPDATE messages SET created_at = now() - interval '8 days' WHERE owner_id = :owner",
        owner=owner.owner_id,
    )

    assert history(client, owner) == []


def test_a_withdrawn_source_is_not_offered_again(client, owner, evidence):
    ask(client, owner)

    admin("UPDATE facts SET excluded = true WHERE owner_id = :owner", owner=owner.owner_id)

    assert history(client, owner)[0]["sources"] == []
