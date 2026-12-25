"""The graph's steps.

split_into_parts, research_part and write_answer are stand-ins with no model.
Later tasks replace them; the nodes around them stay.
"""

import logging
import re

from langgraph.runtime import Runtime
from langgraph.types import Send

from app.graph.state import (
    ChatContext,
    ChatState,
    PartResult,
    QuestionPart,
    ResearchInput,
)
from app.storage.conversations import Status, Turn, load_history, save_turn

logger = logging.getLogger(__name__)

# Visitors control the question, so the work it can cause needs a ceiling.
MAX_PARTS = 6


async def split_into_parts(question: str, history: list[Turn]) -> list[QuestionPart]:
    """Stand-in: one part for each question mark."""
    return [QuestionPart(text.strip()) for text in re.findall(r"[^?]+\??", question) if text.strip()]


async def research_part(part: QuestionPart, context: ChatContext) -> tuple[str, tuple]:
    """Stand-in: finds nothing. Returns a verdict and the IDs of the evidence."""
    return "none", ()


async def write_answer(parts: list[QuestionPart], results: dict[int, PartResult]) -> str:
    """Stand-in: one line for each part, in the order asked."""
    return "\n".join(
        f"{part.text} [{results[i].verdict if i in results else 'refused'}]"
        for i, part in enumerate(parts)
    )


async def load_context(state: ChatState, runtime: Runtime[ChatContext]) -> dict:
    history = await load_history(
        runtime.context.sessions, runtime.context.owner_id, state["session_id"]
    )
    return {"history": history}


async def analyze(state: ChatState) -> dict:
    parts = await split_into_parts(state["question"], state["history"])
    return {"parts": parts[:MAX_PARTS]}


def fan_out(state: ChatState) -> list[Send] | str:
    """One research branch for each part in scope, run in parallel."""
    branches = [
        Send("research", ResearchInput(index=index, part=part))
        for index, part in enumerate(state["parts"])
        if part.in_scope
    ]
    return branches or "compose"  # nothing to research


async def research(branch: ResearchInput, runtime: Runtime[ChatContext]) -> dict:
    try:
        verdict, evidence = await research_part(branch["part"], runtime.context)
    except Exception:
        # One failed branch must not lose the answers to the other parts.
        logger.exception("Research failed for one part of a question")
        verdict, evidence = "failed", ()
    return {"results": [PartResult(branch["index"], verdict, evidence)]}


async def compose(state: ChatState) -> dict:
    results = {result.index: result for result in state.get("results", [])}
    return {"answer": await write_answer(state["parts"], results)}


def overall_status(parts: list[QuestionPart], results: list[PartResult]) -> Status:
    verdicts = [result.verdict for result in results]
    if not any(verdict in ("enough", "partial") for verdict in verdicts):
        return "UNANSWERABLE"
    # A refused part has no result, and makes the whole answer partial.
    if len(results) == len(parts) and all(verdict == "enough" for verdict in verdicts):
        return "SUPPORTED"
    return "PARTIAL"


async def finalize(state: ChatState, runtime: Runtime[ChatContext]) -> dict:
    """Citations, links and the gap log are added with the answer itself."""
    results = sorted(state.get("results", []), key=lambda result: result.index)
    status = overall_status(state["parts"], results)
    evidence = dict.fromkeys(item for result in results for item in result.evidence)
    await save_turn(
        runtime.context.sessions,
        runtime.context.owner_id,
        state["session_id"],
        Turn(state["question"], state["answer"], status, tuple(evidence)),
    )
    return {"status": status, "sources": []}
