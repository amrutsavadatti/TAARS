"""The graph's steps.

Analyzing, researching and writing each have a module of their own.
"""

import logging

from langgraph.runtime import Runtime
from langgraph.types import Send

from app.graph.analyze import split_into_parts
from app.graph.clean import Cleaner
from app.graph.compose import number_sources, write_answer
from app.graph.research import contact_evidence, research_part
from app.graph.state import (
    ChatContext,
    ChatState,
    Finding,
    PartResult,
    SMALL_TALK,
    QuestionPart,
    ResearchInput,
    Source,
    is_researched,
    is_small_talk,
)
from app.retrieval.profile import load_shared
from app.retrieval.sources import approved_urls, describe_sources
from app.storage.conversations import Status, Turn, load_history, save_turn
from app.storage.gaps import save_gaps
from app.storage.owner_settings import load_owner_settings

logger = logging.getLogger(__name__)

# Visitors control the question, so the work it can cause needs a ceiling.
MAX_PARTS = 6


async def load_context(state: ChatState, runtime: Runtime[ChatContext]) -> dict:
    sessions, owner_id = runtime.context.sessions, runtime.context.owner_id
    settings = await load_owner_settings(sessions, owner_id)
    return {
        "history": await load_history(sessions, owner_id, state["session_id"]),
        "settings": settings,
        "profile": await load_shared(
            sessions, owner_id, answer_logistics=settings.answer_logistics
        ),
    }


async def analyze(state: ChatState, runtime: Runtime[ChatContext]) -> dict:
    parts = await split_into_parts(state["question"], state["history"], runtime.context.llm)
    dropped = max(0, len(parts) - MAX_PARTS)
    parts = parts[:MAX_PARTS]
    if any(part.scope == "manipulation" for part in parts):
        logger.warning("Manipulation attempt for owner %s", runtime.context.owner_id)
    return {"parts": parts, "dropped": dropped}


def fan_out(state: ChatState) -> list[Send] | str:
    """One research branch for each part in scope, run in parallel."""
    can_book = bool(state["settings"].booking_url)
    branches = [
        Send(
            "research",
            ResearchInput(index=index, part=part, profile=state["profile"], can_book=can_book),
        )
        for index, part in enumerate(state["parts"])
        if is_researched(part, answer_logistics=state["settings"].answer_logistics)
    ]
    return branches or "compose"  # nothing to research


async def research(branch: ResearchInput, runtime: Runtime[ChatContext]) -> dict:
    # Someone who wants to meet needs no research: code gives them the booking
    # prompt and the shared contact details. With neither, it is looked up as usual.
    if branch["part"].connect:
        contacts = contact_evidence(branch["profile"])
        if contacts or branch["can_book"]:
            return {"results": [PartResult(branch["index"], Finding("enough", contacts))]}
    try:
        finding = await research_part(branch["part"], runtime.context, branch["profile"])
    except Exception:
        # One failed branch must not lose the answers to the other parts.
        logger.exception("Research failed for one part of a question")
        finding = Finding("failed")
    return {"results": [PartResult(branch["index"], finding)]}


async def compose(state: ChatState, runtime: Runtime[ChatContext]) -> dict:
    """Each piece is also sent to anyone streaming the graph with "custom" mode."""
    results = {result.index: result for result in state.get("results", [])}
    urls = await approved_urls(runtime.context.sessions, runtime.context.owner_id)
    profile = state["profile"]
    urls |= {item.url for item in profile if item.url}
    offer_booking = bool(state["settings"].booking_url) and any(p.connect for p in state["parts"])
    pieces = []
    async for piece in write_answer(
        state["parts"], results, state["dropped"], runtime.context.llm, urls, profile, offer_booking
    ):
        runtime.stream_writer(piece)
        pieces.append(piece)
    answer = "".join(pieces)

    # Listed in the answer too, since not every visitor opens the sources.
    try:
        sources = await cited_sources({**state, "answer": answer}, runtime.context)
    except Exception:
        logger.exception("Couldn't list the links for owner %s", runtime.context.owner_id)
        sources = []
    if block := links_block(sources, answer):
        runtime.stream_writer(block)
        answer += block
    return {"answer": answer, "offer_booking": offer_booking}


def overall_status(parts: list[QuestionPart], results: list[PartResult]) -> Status:
    verdicts = [result.finding.verdict for result in results]
    if not any(verdict in ("enough", "partial") for verdict in verdicts):
        return "UNANSWERABLE"
    # A refused part has no result, and makes the whole answer partial.
    asked = [part for part in parts if part.scope not in SMALL_TALK]
    if len(results) == len(asked) and all(verdict == "enough" for verdict in verdicts):
        return "SUPPORTED"
    return "PARTIAL"


async def cited_sources(state: ChatState, context: ChatContext) -> list[Source]:
    """The sources the answer cites, with their stored titles and links."""
    results = {result.index: result for result in state.get("results", [])}
    cited = {
        label: item
        for label, item in number_sources(state["parts"], results).items()
        if f"[{label}]" in state["answer"]
    }
    ids = [item.id for item in cited.values()]
    found = await describe_sources(context.sessions, context.owner_id, ids)
    for item in state["profile"]:
        found[item.id] = [("profile", f"Profile: {item.label}", item.url)]
    return [
        Source(label, item.id, kind, title, url)
        for label, item in cited.items()
        for kind, title, url in found.get(item.id, [])
    ]


# A passage can hold many links, and the answer shouldn't turn into a directory.
MAX_LINKS = 6


def links_block(sources: list[Source], answer: str) -> str:
    """The cited links, written out. Only stored addresses, never the model's."""
    shown = {word.rstrip("/.,") for word in answer.split()}  # already written out
    lines = {}
    for source in sources:
        if not source.url or source.url.rstrip("/") in shown:
            continue
        # A passage's or answer's title says nothing about where its link goes.
        named = source.type in ("fact", "link", "profile")
        lines.setdefault(source.url, f"{source.title}: {source.url}" if named else source.url)
    if not lines:
        return ""
    return "\n\nLinks:\n" + "\n".join(list(lines.values())[:MAX_LINKS])


async def finalize(state: ChatState, runtime: Runtime[ChatContext]) -> dict:
    """Attach the cited sources, save the turn and log what couldn't be answered."""
    sessions, owner_id = runtime.context.sessions, runtime.context.owner_id
    results = sorted(state.get("results", []), key=lambda result: result.index)
    status = overall_status(state["parts"], results)
    evidence = dict.fromkeys(e.id for result in results for e in result.finding.evidence)
    sources = await cited_sources(state, runtime.context)
    researched = {result.index: result.finding.verdict for result in results}
    unanswered = [
        part.text
        for i, part in enumerate(state["parts"])
        if researched.get(i) != "enough" and part.scope not in SMALL_TALK
    ]
    small_talk = is_small_talk(state["parts"])
    # The visitor already has the answer, so failing to record it is only logged.
    try:
        cited = tuple(dict.fromkeys(source.id for source in sources))
        turn = Turn(
            state["question"], state["answer"], status, tuple(evidence), cited,
            preview=runtime.context.preview,
        )
        if not small_talk:  # a hello isn't a question to count or remember
            await save_turn(sessions, owner_id, state["session_id"], turn)
        gaps = [state["parts"][r.index].text for r in results if r.finding.verdict == "none"]
        if runtime.context.preview:  # these aren't a visitor's questions
            gaps = []
        await save_gaps(sessions, owner_id, gaps)
    except Exception:
        logger.exception("Couldn't save a turn for owner %s", owner_id)
    cleaner = Cleaner(set(), set())  # these are the visitor's words
    unanswered = [cleaner.feed(text) + cleaner.flush() for text in unanswered]
    # A hello or a bare "pick a time" claims nothing, so there is nothing to grade.
    labelled = bool(sources) or not (small_talk or state["offer_booking"])
    return {
        "status": status, "sources": sources, "unanswered": unanswered, "labelled": labelled
    }
