"""Signing in with an email and password."""

import asyncio
import uuid

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import logins
from app.login_providers.base import AccountExists
from app.passwords import MAX_LENGTH, MIN_LENGTH, hash_password


class SignIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=MAX_LENGTH)


class SignUp(BaseModel):
    name: str = Field(max_length=100)
    email: str = Field(max_length=254)
    password: str = Field(min_length=MIN_LENGTH, max_length=MAX_LENGTH)

    @field_validator("name")
    @classmethod
    def has_a_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter your name.")
        return value.strip()

    @field_validator("email")
    @classmethod
    def looks_like_an_email(cls, value: str) -> str:
        value = value.strip().lower()
        name, _, domain = value.partition("@")
        if not name or "." not in domain or any(map(str.isspace, value)):
            raise ValueError("That doesn't look like an email address.")
        return value


class PasswordProvider:
    name = "password"
    path = ""  # /api/v1/login and /api/v1/signup
    sign_in_form = SignIn
    sign_up_form = SignUp

    def identity(self, form: SignIn | SignUp) -> str:
        return form.email

    async def sign_in(self, session: AsyncSession, form: SignIn) -> uuid.UUID | None:
        return await logins.check_password(session, form.email, form.password)

    async def sign_up(self, session: AsyncSession, form: SignUp) -> uuid.UUID:
        # In a thread, so that hashing doesn't hold up other requests.
        hashed = await asyncio.to_thread(hash_password, form.password)
        try:
            result = await session.execute(
                text("SELECT public.create_account(:name, :email, :password_hash)"),
                {"name": form.name, "email": form.email, "password_hash": hashed},
            )
        except IntegrityError:
            raise AccountExists from None
        return result.scalar_one()
