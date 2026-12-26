"""Give an owner an email and password: python -m app.set_login OWNER_ID EMAIL

Also resets a forgotten password, and signs that owner out everywhere.
"""

import argparse
import asyncio
import getpass
import uuid

from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.passwords import MAX_LENGTH, MIN_LENGTH, hash_password
from app.storage.db import create_engine, create_session_factory
from app.storage.models import LoginSession, Owner


async def set_login(session: AsyncSession, owner_id: uuid.UUID, email: str, password: str) -> None:
    """Needs the admin connection."""
    email = email.strip().lower()
    if "@" not in email or len(email) > 254:
        raise ValueError("That doesn't look like an email address.")
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise ValueError(f"The password needs {MIN_LENGTH} to {MAX_LENGTH} characters.")
    try:
        result = await session.execute(
            update(Owner)
            .where(Owner.id == owner_id)
            .values(email=email, password_hash=hash_password(password))
        )
    except IntegrityError:
        raise ValueError("Another owner already uses that email.") from None
    if result.rowcount == 0:
        raise ValueError("No owner has that ID.")
    await session.execute(delete(LoginSession).where(LoginSession.owner_id == owner_id))


async def _run(owner_id: uuid.UUID, email: str, password: str) -> None:
    engine = create_engine(Settings().admin_database_url)
    try:
        async with create_session_factory(engine).begin() as session:
            await set_login(session, owner_id, email, password)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Set an owner's email and password.")
    parser.add_argument("owner_id", type=uuid.UUID)
    parser.add_argument("email")
    args = parser.parse_args(argv)

    # Typed, not passed as an argument, so it stays out of the shell history.
    password = getpass.getpass("Password: ")
    if getpass.getpass("Again: ") != password:
        parser.error("the passwords don't match")
    try:
        asyncio.run(_run(args.owner_id, args.email, password))
    except ValueError as error:
        parser.error(str(error))
    print(f"Login set for {args.email.strip().lower()}")


if __name__ == "__main__":
    main()
