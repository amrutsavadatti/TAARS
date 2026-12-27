"""API keys: creating them and finding who one belongs to.

A chat key is public, because it sits in the widget on the owner's page. An
owner key is secret and manages the owner's documents.
"""

import hashlib
import secrets
import uuid
from typing import Literal, NamedTuple

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.storage.models import ApiKey, Owner

KeyKind = Literal["chat", "owner"]


class KeyMatch(NamedTuple):
    owner_id: uuid.UUID
    kind: KeyKind


class NewOwner(NamedTuple):
    owner_id: uuid.UUID
    chat_key: str
    owner_key: str


def generate_key(kind: KeyKind) -> str:
    # The prefix lets a person tell the two apart. It is never trusted by the code.
    return f"taars_{kind}_{secrets.token_urlsafe(32)}"


def hash_key(key: str) -> str:
    # A fast hash is enough: keys are long and random, so they can't be guessed.
    return hashlib.sha256(key.encode()).hexdigest()


async def create_owner(
    session: AsyncSession, name: str, *, owner_id: uuid.UUID | None = None
) -> NewOwner:
    """Add an owner with one key of each kind. Needs the admin connection.

    An ID is only given for the made-up eval owner, so it can be set up again.
    """
    owner = Owner(name=name, id=owner_id)
    session.add(owner)
    await session.flush()  # assigns owner.id

    chat_key = generate_key("chat")
    owner_key = generate_key("owner")
    session.add_all(
        [
            ApiKey(owner_id=owner.id, kind="chat", key_hash=hash_key(chat_key)),
            ApiKey(owner_id=owner.id, kind="owner", key_hash=hash_key(owner_key)),
        ]
    )
    return NewOwner(owner.id, chat_key, owner_key)


async def find_key(session: AsyncSession, key: str) -> KeyMatch | None:
    result = await session.execute(
        text("SELECT owner_id, kind FROM public.find_api_key(:key_hash)"),
        {"key_hash": hash_key(key)},
    )
    row = result.one_or_none()
    return KeyMatch(row.owner_id, row.kind) if row else None


async def replace_chat_key(session: AsyncSession, owner_id: uuid.UUID) -> str:
    """A new chat key. The old one stops working. owner_id must come from their login or key."""
    key = generate_key("chat")
    await session.execute(
        text("SELECT public.replace_chat_key(:owner_id, :key_hash)"),
        {"owner_id": owner_id, "key_hash": hash_key(key)},
    )
    return key
