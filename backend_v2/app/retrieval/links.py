"""The links an answer may offer. The model gets an ID and a title, never the URL."""

import uuid
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ingestion.parse.urls import find_links
from app.storage.db import owner_session
from app.storage.live import live_facts, live_links
from app.storage.models import Link
from app.text import mentions

SITES = {"github.com": "GitHub", "linkedin.com": "LinkedIn", "youtube.com": "YouTube",
         "youtu.be": "YouTube"}


@dataclass(frozen=True)
class LinkInfo:
    id: uuid.UUID  # what an answer cites. Code swaps it for the URL.
    title: str
    about: str | None  # the project, job or degree it belongs to


def link_title(link: Link) -> str:
    """The link's text, unless that would show an address."""
    if link.text != link.url and not find_links(link.text) and "://" not in link.text:
        return link.text
    host = (urlsplit(link.url).hostname or "").removeprefix("www.")
    return f"{SITES[host]} page" if host in SITES else "Web page"


async def get_links(
    sessions: async_sessionmaker[AsyncSession],
    owner_id: uuid.UUID,
    project: str | None = None,
) -> list[LinkInfo]:
    """The owner's live links, or those about one project.

    owner_id must come from the API key.
    """
    async with owner_session(sessions, owner_id) as session:
        facts = await session.scalars(live_facts(owner_id))
        names = {fact.id: fact.title for fact in facts}
        links = await session.scalars(
            live_links(owner_id).order_by(Link.document_id, Link.source_block, Link.url)
        )
        found: dict[str, LinkInfo] = {}  # url -> info, so each address is listed once
        for link in links:
            info = LinkInfo(link.id, link_title(link), names.get(link.fact_id))
            if project is None or mentions(f"{info.about or ''} {info.title}", project):
                if link.url not in found or (info.about and not found[link.url].about):
                    found[link.url] = info
    return list(found.values())
