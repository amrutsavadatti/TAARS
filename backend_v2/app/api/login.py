"""Creating an account, signing in to the owner app and out of it.

How someone proves who they are is up to a provider (app/login_providers). What
follows is the same for all of them: a session, kept in a cookie.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app import logins
from app.api.auth import SESSION_COOKIE, require_app_header, signed_in
from app.login_providers import PROVIDERS, AccountExists, LoginProvider

router = APIRouter(prefix="/api/v1", tags=["login"])


class AccountOut(BaseModel):
    name: str
    email: str


def _cookie_settings(request: Request) -> dict:
    return {
        "key": SESSION_COOKIE,
        "path": "/api",
        "httponly": True,
        "samesite": "strict",
        # Development runs on plain http, where a Secure cookie would be dropped.
        "secure": request.url.scheme == "https",
    }


def _address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_throttle(request: Request, identity: str) -> None:
    if request.app.state.login_throttle.blocked(_address(request), identity):
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")


async def start_session(request: Request, response: Response, owner_id: uuid.UUID) -> AccountOut:
    """The last step of every way of signing in."""
    async with request.app.state.sessions.begin() as session:
        token = await logins.start_session(session, owner_id)
        account = await logins.find_session(session, token)
    response.set_cookie(
        value=token,
        max_age=int(logins.SESSION_LIFETIME.total_seconds()),
        **_cookie_settings(request),
    )
    return AccountOut(name=account.name, email=account.email)


def _add_routes(provider: LoginProvider) -> None:
    async def login(
        request: Request, response: Response, body: provider.sign_in_form
    ) -> AccountOut:
        identity = provider.identity(body)
        _check_throttle(request, identity)
        throttle = request.app.state.login_throttle
        async with request.app.state.sessions.begin() as session:
            owner_id = await provider.sign_in(session, body)
        if owner_id is None:
            throttle.failed(_address(request), identity)
            raise HTTPException(401, "Wrong email or password.")
        throttle.succeeded(_address(request), identity)
        return await start_session(request, response, owner_id)

    async def signup(
        request: Request, response: Response, body: provider.sign_up_form
    ) -> AccountOut:
        if not request.app.state.signup_enabled:
            raise HTTPException(403, "Signing up is closed.")
        identity = provider.identity(body)
        _check_throttle(request, identity)
        # Every try counts, so one address can't make accounts without end.
        request.app.state.login_throttle.failed(_address(request), identity)
        try:
            async with request.app.state.sessions.begin() as session:
                owner_id = await provider.sign_up(session, body)
        except AccountExists:
            raise HTTPException(409, "That email already has an account. Sign in.") from None
        return await start_session(request, response, owner_id)

    for action, endpoint in (("login", login), ("signup", signup)):
        router.add_api_route(
            f"{provider.path}/{action}",
            endpoint,
            methods=["POST"],
            name=f"{provider.name}_{action}",
            dependencies=[Depends(require_app_header)],
        )


for _provider in PROVIDERS:
    _add_routes(_provider)


@router.post("/logout", status_code=204, dependencies=[Depends(require_app_header)])
async def logout(request: Request, response: Response) -> None:
    if token := request.cookies.get(SESSION_COOKIE):
        async with request.app.state.sessions.begin() as session:
            await logins.end_session(session, token)
    response.delete_cookie(**_cookie_settings(request))


@router.get("/me")
async def me(request: Request) -> AccountOut:
    account = await signed_in(request)
    return AccountOut(name=account.name, email=account.email)
