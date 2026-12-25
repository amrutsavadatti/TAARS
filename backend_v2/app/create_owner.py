"""Create an owner and print their keys: python -m app.create_owner "Name" """

import argparse
import asyncio

from app.config import Settings
from app.keys import NewOwner, create_owner
from app.storage.db import create_engine, create_session_factory


async def _create(name: str) -> NewOwner:
    engine = create_engine(Settings().admin_database_url)
    try:
        async with create_session_factory(engine).begin() as session:
            return await create_owner(session, name)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Create an owner and their API keys.")
    parser.add_argument("name", help="the owner's name")
    name = parser.parse_args(argv).name.strip()
    if not name:
        parser.error("the name can't be empty")

    owner = asyncio.run(_create(name))

    print(f"Created owner {name}")
    print(f"  owner_id:  {owner.owner_id}")
    print(f"  chat key:  {owner.chat_key}   (public, for the widget)")
    print(f"  owner key: {owner.owner_key}   (secret)")
    print("The keys are not stored and can't be shown again.")


if __name__ == "__main__":
    main()
