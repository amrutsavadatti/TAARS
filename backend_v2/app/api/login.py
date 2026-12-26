"""Signing in to the owner app and out of it."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import logins
from app.api.auth import SESSION_COOKIE, require_app_header, signed_in
from app.passwords import MAX_LENGTH

router = APIRouter(prefix="/api/v1", tags=["login"])


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=MAX_LENGTH)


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


@router.post("/login", dependencies=[Depends(require_app_header)])
async def login(request: Request, response: Response, body: LoginIn) -> AccountOut:
    throttle = request.app.state.login_throttle
    address = request.client.host if request.client else "unknown"
    if throttle.blocked(address, body.email):
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")

    async with request.app.state.sessions.begin() as session:
        owner_id = await logins.check_password(session, body.email, body.password)
        if owner_id is None:
            throttle.failed(address, body.email)
            raise HTTPException(401, "Wrong email or password.")
        token = await logins.start_session(session, owner_id)
        account = await logins.find_session(session, token)

    throttle.succeeded(address, body.email)
    response.set_cookie(
        value=token,
        max_age=int(logins.SESSION_LIFETIME.total_seconds()),
        **_cookie_settings(request),
    )
    return AccountOut(name=account.name, email=account.email)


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
