"""Pay figures stay out of document text. Every figure here is made up."""

import asyncio
import uuid
from types import SimpleNamespace

import pytest

from app.graph import research
from app.graph.state import Evidence, QuestionPart
from app.graph.tools import _reply
from app.retrieval.pay import REMOVED, asks_about_pay, without_pay
from tests.fakes import FakeLLM


@pytest.mark.parametrize(
    "text",
    [
        "My current salary is 158,000 dollars.",
        "Current CTC: 24 LPA",
        "I am paid $150k a year.",
        "Compensation was 158000",
        "Expected salary:\n170k",
        "Earned €90,000 there.",
    ],
)
def test_a_pay_figure_is_cut(text):
    cut = without_pay(text)

    assert REMOVED in cut
    assert not any(figure in cut for figure in ("158", "24", "150", "170", "90,000"))


@pytest.mark.parametrize(
    "text",
    [
        "Handles 40 million events a day.",
        "Cut the monthly cloud bill by 30 percent.",
        "Built a payment service that moved $2M a day.",
        "A paid internship in 2019.",
        "Built the payroll export used by 120 clinics.",
    ],
)
def test_other_numbers_stay(text):
    assert without_pay(text) == text


def test_only_the_sentence_with_the_figure_goes():
    text = "I have asthma. My salary is 158,000 dollars. I like mornings.\nSecond line."

    assert without_pay(text) == f"I have asthma. {REMOVED} I like mornings.\nSecond line."


@pytest.mark.parametrize(
    "question, expected",
    [
        ("What is she currently paid?", True),
        ("What are her salary expectations?", True),
        ("How much does she make?", True),
        ("How did she make Atlas faster?", False),
        ("Has she built a payment system?", False),
    ],
)
def test_questions_about_pay_are_noticed(question, expected):
    assert asks_about_pay(question) is expected


def test_what_a_tool_returns_has_pay_cut():
    text, found = _reply([Evidence(uuid.uuid4(), "Notes\nI am paid $150k.")], "nothing")

    assert "150" not in text and "150" not in found.evidence[0].text


@pytest.mark.parametrize(
    "question, searches", [("What is she paid?", False), ("Where does she work?", True)]
)
def test_a_pay_question_searches_no_documents(monkeypatch, question, searches):
    given = []

    class Stop(Exception):
        pass

    def agent(model, tools, **kwargs):
        given.extend(tools)
        raise Stop

    monkeypatch.setattr(research, "create_agent", agent)
    context = SimpleNamespace(llm=FakeLLM("", chat=object()))

    with pytest.raises(Stop):
        asyncio.run(research.research_part(QuestionPart(question, "logistics"), context))

    assert bool(given) is searches
