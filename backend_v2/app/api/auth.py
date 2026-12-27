"""Turns the API key or login cookie on a request into an owner_id.

Endpoints get the owner only through ChatOwnerId or OwnerId, never from a
request field.
"""

import uuid
from typing import Annotated, NamedTuple

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader, APIKeyQuery

from app import logins
from app.keys import KeyKind, find_key

key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
# The widget streams with EventSource, which can't send headers.
key_query = APIKeyQuery(name="api_key", auto_error=False)

SESSION_COOKIE = "taars_session"
# A browser sends the cookie by itself, even for a request another page made.
# This header it only sends when our own app asks: CORS stops any other page.
APP_HEADER = ("X-Requested-With", "taars-dashboard")


def require_app_header(request: Request) -> None:
    name, value = APP_HEADER
    if request.headers.get(name) != value:
        raise HTTPException(status_code=403, detail=f"This request needs the {name} header.")


async def signed_in(request: Request) -> logins.Account:
    """The account behind the login cookie."""
    token = request.cookies.get(SESSION_COOKIE)
    account = None
    if token:
        async with request.app.state.sessions() as session:
            account = await logins.find_session(session, token)
    if account is None:
        raise HTTPException(status_code=401, detail="Sign in first.")
    return account


async def _authenticate(request: Request, key: str | None, required: KeyKind) -> uuid.UUID:
    if not key:
        raise HTTPException(status_code=401, detail="Missing API key.")
    async with request.app.state.sessions() as session:
        match = await find_key(session, key)
    if match is None:
        raise HTTPException(status_code=401, detail="Invalid API key.")
    if match.kind != required:
        raise HTTPException(status_code=403, detail=f"This endpoint needs a {required} key.")
    return match.owner_id


async def require_chat_key(
    request: Request,
    header_key: Annotated[str | None, Depends(key_header)],
    query_key: Annotated[str | None, Depends(key_query)],
) -> uuid.UUID:
    return await _authenticate(request, header_key or query_key, "chat")


async def require_owner(
    request: Request,
    header_key: Annotated[str | None, Depends(key_header)],
) -> uuid.UUID:
    """The owner key, for scripts, or else the login cookie, for the app."""
    if header_key or SESSION_COOKIE not in request.cookies:
        # Header only: a secret key in a URL would end up in access logs.
        return await _authenticate(request, header_key, "owner")
    if request.method not in ("GET", "HEAD"):
        require_app_header(request)
    return (await signed_in(request)).owner_id


# What the widget inside the owner app sends in place of a key. Real keys all
# start with "taars_", so it can't be one.
PREVIEW_KEY = "preview"


class ChatCaller(NamedTuple):
    owner_id: uuid.UUID
    preview: bool  # the owner trying their own assistant


async def require_chat_caller(
    request: Request,
    header_key: Annotated[str | None, Depends(key_header)],
    query_key: Annotated[str | None, Depends(key_query)],
) -> ChatCaller:
    """A visitor with a chat key, or the signed-in owner trying the widget."""
    key = header_key or query_key
    if key != PREVIEW_KEY:
        return ChatCaller(await _authenticate(request, key, "chat"), preview=False)
    # The widget can't add our header, and another page could point a browser
    # here. Browsers say where a request came from, so only our own page may.
    if request.headers.get("sec-fetch-site") != "same-origin":
        raise HTTPException(status_code=403, detail="The preview only works inside the app.")
    return ChatCaller((await signed_in(request)).owner_id, preview=True)


ChatOwnerId = Annotated[uuid.UUID, Depends(require_chat_key)]
Caller = Annotated[ChatCaller, Depends(require_chat_caller)]
OwnerId = Annotated[uuid.UUID, Depends(require_owner)]
