"""What a way of signing in has to do."""

import uuid
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession


class AccountExists(Exception):
    """Someone already signed up as this person."""


class LoginProvider(Protocol):
    name: str
    path: str  # where its /login and /signup are, under /api/v1
    sign_in_form: type[BaseModel]  # what the app sends to prove who they are
    sign_up_form: type[BaseModel]

    def identity(self, form: BaseModel) -> str:
        """Who is being claimed, so that repeated guesses can be slowed down."""

    async def sign_in(self, session: AsyncSession, form: BaseModel) -> uuid.UUID | None:
        """The owner this proves, or None."""

    async def sign_up(self, session: AsyncSession, form: BaseModel) -> uuid.UUID:
        """Create the owner. Raises AccountExists."""
