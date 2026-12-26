"""Email and password logins, and the sessions they start.

A login happens before the owner is known, so the app reaches these tables only
through the database functions made in migration 0015.
"""

import asyncio
import secrets
import uuid
from datetime import timedelta
from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.keys import hash_key
from app.passwords import hash_password, verify_password

SESSION_LIFETIME = timedelta(days=7)
# Checked when the email is unknown, so that it takes as long as a wrong password.
_NO_ACCOUNT = hash_password(secrets.token_urlsafe(16))


class Account(NamedTuple):
    owner_id: uuid.UUID
    name: str
    email: str


async def check_password(session: AsyncSession, email: str, password: str) -> uuid.UUID | None:
    """The owner with this email and password, or None."""
    result = await session.execute(
        text("SELECT owner_id, password_hash FROM public.find_login(:email)"),
        {"email": email.strip().lower()},
    )
    row = result.one_or_none()
    stored = row.password_hash if row else _NO_ACCOUNT
    # In a thread, so that hashing doesn't hold up other requests.
    matches = await asyncio.to_thread(verify_password, password, stored)
    return row.owner_id if row and matches else None


async def start_session(session: AsyncSession, owner_id: uuid.UUID) -> str:
    """A new random token. Only its hash is stored."""
    token = secrets.token_urlsafe(32)
    await session.execute(
        text("SELECT public.create_login_session(:owner_id, :token_hash, :lifetime)"),
        {"owner_id": owner_id, "token_hash": hash_key(token), "lifetime": SESSION_LIFETIME},
    )
    return token


async def find_session(session: AsyncSession, token: str) -> Account | None:
    result = await session.execute(
        text("SELECT owner_id, name, email FROM public.find_login_session(:token_hash)"),
        {"token_hash": hash_key(token)},
    )
    row = result.one_or_none()
    return Account(row.owner_id, row.name, row.email) if row else None


async def end_session(session: AsyncSession, token: str) -> None:
    await session.execute(
        text("SELECT public.delete_login_session(:token_hash)"), {"token_hash": hash_key(token)}
    )
