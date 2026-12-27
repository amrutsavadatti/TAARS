"""Whether the right evidence is found for each question. No answer is written.

    uv run python -m evals.load        # first, once
    uv run python -m evals.retrieval   # calls the real models

It splits and researches each question as the chat does, then looks for the
words in "needs" in what research chose to cite.
"""

import asyncio
import re
import sys
import tomllib
from dataclasses import dataclass

from app.config import Settings
from app.embeddings import create_embedder
from app.graph.analyze import split_into_parts
from app.graph.nodes import MAX_PARTS
from app.graph.research import research_part
from app.graph.state import ChatContext, is_researched
from app.llm import create_llm
from app.retrieval.profile import load_shared
from app.retrieval.sources import describe_sources
from app.storage.db import create_engine, create_session_factory
from app.storage.owner_settings import load_owner_settings
from evals.load import HERE, OWNER_ID

AT_ONCE = 4


@dataclass(frozen=True)
class Result:
    id: str
    needed: int
    missing: list[list[str]]
    parts: list[str]  # what happened to each part, to explain a miss


def missing_from(needs: list[list[str]], evidence: str) -> list[list[str]]:
    """The groups with none of their words in the evidence.

    A word must start where a word starts, so "Go" isn't found inside "ago".
    """
    evidence = " ".join(evidence.split())
    return [
        group
        for group in needs
        if not any(re.search(rf"(?<!\w){re.escape(term)}", evidence, re.IGNORECASE) for term in group)
    ]


async def find(question: dict, context: ChatContext, settings, profile) -> Result:
    parts = (await split_into_parts(question["ask"], [], context.llm))[:MAX_PARTS]
    texts, notes = [], []
    for part in parts:
        if not is_researched(part, answer_logistics=settings.answer_logistics):
            notes.append(f"{part.scope}: not looked into")
            continue
        try:
            finding = await research_part(part, context, profile)
        except Exception as error:  # one failure shouldn't lose the whole run
            notes.append(f"{part.scope}: failed ({type(error).__name__})")
            continue
        notes.append(f"{part.scope}: {finding.verdict}, {len(finding.evidence)} items")
        ids = [item.id for item in finding.evidence]
        # An answer lists the links of what it cites, so they count as found.
        described = await describe_sources(context.sessions, context.owner_id, ids)
        texts += [f"{item.text}\n{item.line or ''}" for item in finding.evidence]
        texts += [url for found in described.values() for _, _, url in found if url]
    needs = question["needs"]
    return Result(question["id"], len(needs), missing_from(needs, "\n".join(texts)), notes)


async def run() -> list[Result]:
    config = Settings()
    engine = create_engine(config.app_database_url)
    sessions = create_session_factory(engine)
    try:
        context = ChatContext(OWNER_ID, sessions, create_llm(config), create_embedder(config))
        settings = await load_owner_settings(sessions, OWNER_ID)
        profile = await load_shared(sessions, OWNER_ID, answer_logistics=settings.answer_logistics)
        if len(profile) < 2:
            sys.exit("The eval owner isn't set up. Run: uv run python -m evals.load")
        questions = tomllib.loads((HERE / "questions.toml").read_text())["question"]
        limit = asyncio.Semaphore(AT_ONCE)

        async def one(question):
            async with limit:
                return await find(question, context, settings, profile)

        return await asyncio.gather(*(one(q) for q in questions if "needs" in q))
    finally:
        await engine.dispose()


def report(results: list[Result]) -> str:
    whole = sum(not r.missing for r in results)
    needed = sum(r.needed for r in results)
    found = needed - sum(len(r.missing) for r in results)
    lines = [
        f"Questions with everything needed: {whole}/{len(results)} ({whole / len(results):.0%})",
        f"Pieces of evidence found:         {found}/{needed} ({found / needed:.0%})",
    ]
    for r in results:
        if r.missing:
            wanted = "; ".join(" or ".join(group) for group in r.missing)
            lines.append(f"\n{r.id}\n  missing: {wanted}\n  parts:   {' | '.join(r.parts)}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(report(asyncio.run(run())))
