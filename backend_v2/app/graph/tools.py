"""The five read-only tools the research step can choose from.

The model fills in the arguments it can see. The owner comes from the runtime
context, which it can neither see nor set. Each tool returns text for the model,
plus the evidence behind that text, so that code knows what was really found.
"""

import uuid
from dataclasses import dataclass, replace
from typing import Literal

from langchain.tools import ToolRuntime, tool

from app.graph.state import ChatContext, Evidence
from app.retrieval.experience import Duration, calculate_experience
from app.retrieval.facts import FactInfo, lookup_facts
from app.retrieval.hybrid import hybrid_search
from app.retrieval.links import get_links
from app.retrieval.pay import without_pay
from app.retrieval.section import read_section

# What one call may return. Whatever it returns is paid for on every later call.
MAX_CHUNKS = 8
MAX_FACTS = 40

SEARCH_INSTEAD = "Try search_documents: the documents may say it even so."


@dataclass(frozen=True)
class Found:
    evidence: tuple[Evidence, ...] = ()
    notes: tuple[str, ...] = ()  # what code worked out, such as a length of time


def _reply(evidence: list[Evidence], empty: str, *notes: str) -> tuple[str, Found]:
    # Everything a tool returns comes from documents, so pay is cut here.
    evidence = [replace(item, text=without_pay(item.text)) for item in evidence]
    lines = [f"[{item.id}] {item.text}" for item in evidence] or [empty]
    return "\n\n".join([*notes, *lines]), Found(tuple(evidence), notes)


def _fact_line(fact: FactInfo) -> str:
    title = f"{fact.title} at {fact.organization}" if fact.organization else fact.title
    end = "now" if fact.is_current else fact.end_date
    dates = f"{fact.start_date or '?'} to {end or '?'}" if fact.start_date or end else ""
    skills = f"skills: {', '.join(fact.skills)}" if fact.skills else ""
    return " | ".join(filter(None, [f"{fact.kind}: {title}", dates, skills, fact.summary]))


def _months(duration: Duration) -> str:
    low, high = duration.at_least_months, duration.at_most_months
    return f"{low} months" if low == high else f"between {low} and {high} months"


@tool(response_format="content_and_artifact")
async def search_documents(query: str, runtime: ToolRuntime[ChatContext]):
    """Find passages in their documents, by meaning and by exact words.

    Use it for descriptions, how they did something, and anything the other
    tools don't cover.
    """
    context = runtime.context
    results = await hybrid_search(context.sessions, context.embedder, context.owner_id, query)
    evidence = [
        Evidence(r.chunk.id, f"{r.chunk.context}\n{r.chunk.content}") for r in results[:MAX_CHUNKS]
    ]
    return _reply(evidence, "Nothing found.")


@tool("lookup_facts", response_format="content_and_artifact")
async def lookup_facts_tool(
    runtime: ToolRuntime[ChatContext],
    kind: Literal["role", "project", "skill", "education", "achievement"] | None = None,
    skill: str | None = None,
    organization: str | None = None,
):
    """A complete list of their roles, projects, skills, education or achievements.

    Use it to list all of something, or to see whether they have a skill or
    worked somewhere. Give only the filters you need.
    """
    context = runtime.context
    facts = await lookup_facts(
        context.sessions, context.owner_id, kind=kind, skill=skill, organization=organization
    )
    evidence = [Evidence(f.id, _fact_line(f)) for f in facts[:MAX_FACTS]]
    hidden = len(facts) - len(evidence)
    notes = [f"{hidden} more are not shown."] if hidden else []
    return _reply(evidence, f"No matching facts. {SEARCH_INSTEAD}", *notes)


@tool("calculate_experience", response_format="content_and_artifact")
async def calculate_experience_tool(
    runtime: ToolRuntime[ChatContext],
    skill: str | None = None,
    role: str | None = None,
    organization: str | None = None,
):
    """How long they have used a skill, held a kind of role, or been with an employer.

    Give a skill or a role, not both. When the question names an employer or
    school, give it as organization, alone or with the skill or role: a job
    title can be shared by jobs at different places. Never work out dates
    yourself.
    """
    if (skill and role) or not (skill or role or organization):
        return "Give a skill or a role, not both, or an organization.", Found()
    context = runtime.context
    found = await calculate_experience(
        context.sessions, context.owner_id, skill=skill, role=role, organization=organization
    )
    asked = " at ".join(filter(None, [skill or role, organization]))
    if not found.listed:
        return f"'{asked}' is not in their facts. {SEARCH_INSTEAD}", Found()
    total = (
        f"Experience with '{asked}', from the dated entries below: "
        f"{_months(found.work)} in jobs, {_months(found.projects)} in projects."
    )
    if found.undated:
        total += f" {len(found.undated)} matching entries have no usable dates."
    entries = (*found.counted, *found.undated)
    evidence = [Evidence(f.id, _fact_line(f)) for f in entries[:MAX_FACTS]]
    return _reply(evidence, f"It is listed, but with no job or project. {SEARCH_INSTEAD}", total)


@tool("read_section", response_format="content_and_artifact")
async def read_section_tool(chunk_id: str, runtime: ToolRuntime[ChatContext]):
    """Read the text around a passage that search_documents returned."""
    try:
        wanted = uuid.UUID(chunk_id)
    except ValueError:
        return "Give the ID in square brackets before a search result.", Found()
    context = runtime.context
    chunks = await read_section(context.sessions, context.owner_id, wanted)
    evidence = [Evidence(c.id, f"{c.context}\n{c.content}") for c in chunks]
    return _reply(evidence, "There is no passage with that ID.")


@tool("get_links", response_format="content_and_artifact")
async def get_links_tool(runtime: ToolRuntime[ChatContext], project: str | None = None):
    """Links to their work, profiles and demos. Give a project name to narrow it.

    You get titles and IDs, not addresses. Cite the ID to offer the link.
    """
    context = runtime.context
    links = await get_links(context.sessions, context.owner_id, project)
    evidence = [
        Evidence(link.id, f"link: {link.title}" + (f" (about {link.about})" if link.about else ""))
        for link in links[:MAX_FACTS]
    ]
    return _reply(evidence, "No links found.")


TOOLS = [
    search_documents,
    lookup_facts_tool,
    calculate_experience_tool,
    read_section_tool,
    get_links_tool,
]
