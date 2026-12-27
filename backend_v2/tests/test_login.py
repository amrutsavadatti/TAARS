"""Email and password login for the owner app. Every account here is made up."""

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app import main
from app.api.auth import APP_HEADER, SESSION_COOKIE
from app.login_throttle import WINDOW_SECONDS, LoginThrottle
from app.set_login import set_login
from app.storage.db import create_engine as create_async_engine
from app.storage.db import create_session_factory
from tests.conftest import ADMIN_URL, APP_URL, make_owner

PASSWORD = "made-up-password-1"
HEADERS = dict([APP_HEADER])


def give_login(owner_id, email, password=PASSWORD):
    async def run():
        engine = create_async_engine(ADMIN_URL)
        try:
            async with create_session_factory(engine).begin() as session:
                await set_login(session, owner_id, email, password)
        finally:
            await engine.dispose()

    asyncio.run(run())


def admin(statement, **values):
    engine = create_engine(ADMIN_URL)
    with engine.begin() as connection:
        result = connection.execute(text(statement), values)
        rows = result.fetchall() if result.returns_rows else []
    engine.dispose()
    return rows


@pytest.fixture
def client(migrated_db, monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "app_database_url", APP_URL)
    monkeypatch.setattr(main.settings, "upload_dir", tmp_path)
    with TestClient(main.app) as client:
        yield client


def new_account(name="Maya Example"):
    owner = make_owner(name)
    email = f"{uuid.uuid4().hex}@example.com"
    give_login(owner.owner_id, email)
    return owner, email


def sign_in(client, email, password=PASSWORD):
    return client.post(
        "/api/v1/login", json={"email": email, "password": password}, headers=HEADERS
    )


def upload(client, **kwargs):
    files = {"file": ("notes.txt", b"Made-up notes about a made-up person.", "text/plain")}
    return client.post("/api/v1/documents", files=files, **kwargs)


def test_signing_in_sets_a_cookie_that_owner_endpoints_accept(client):
    _, email = new_account()

    response = sign_in(client, email.upper())

    assert response.json() == {"name": "Maya Example", "email": email}
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    assert client.get("/api/v1/me").json()["email"] == email
    assert upload(client, headers=HEADERS).status_code == 201
    assert len(client.get("/api/v1/documents").json()) == 1


def test_a_change_made_with_the_cookie_needs_the_app_header(client):
    _, email = new_account()
    sign_in(client, email)

    assert upload(client).status_code == 403
    assert client.get("/api/v1/documents").json() == []
    body = {"email": email, "password": PASSWORD}
    assert client.post("/api/v1/login", json=body).status_code == 403


def test_the_owner_key_still_works_without_a_login(client):
    owner = make_owner("Sam Example")

    response = client.get("/api/v1/documents", headers={"X-API-Key": owner.owner_key})

    assert response.status_code == 200


def test_one_owner_cannot_reach_another_owners_documents(client):
    _, maya = new_account("Maya Example")
    sam, _ = new_account("Sam Example")
    theirs = upload(client, headers={"X-API-Key": sam.owner_key}).json()["id"]

    sign_in(client, maya)

    assert client.get("/api/v1/documents").json() == []
    assert client.get(f"/api/v1/documents/{theirs}").status_code == 404
    assert client.delete(f"/api/v1/documents/{theirs}", headers=HEADERS).status_code == 404


def test_a_wrong_password_and_an_unknown_email_look_the_same(client):
    _, email = new_account()

    wrong = sign_in(client, email, "not-the-password")
    unknown = sign_in(client, "nobody@example.com")

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert SESSION_COOKIE not in client.cookies


def test_repeated_wrong_passwords_are_blocked(client):
    _, email = new_account()
    for _ in range(5):
        assert sign_in(client, email, "not-the-password").status_code == 401

    assert sign_in(client, email).status_code == 429


def test_the_block_ends_after_a_while():
    now = [0.0]
    throttle = LoginThrottle(clock=lambda: now[0])
    for _ in range(5):
        throttle.failed("1.2.3.4", "maya@example.com")

    assert throttle.blocked("1.2.3.4", "MAYA@example.com")
    assert not throttle.blocked("5.6.7.8", "maya@example.com")
    now[0] = WINDOW_SECONDS + 1
    assert not throttle.blocked("1.2.3.4", "maya@example.com")


def test_signing_out_ends_the_session_for_good(client):
    _, email = new_account()
    sign_in(client, email)
    token = client.cookies[SESSION_COOKIE]

    assert client.post("/api/v1/logout", headers=HEADERS).status_code == 204

    client.cookies.set(SESSION_COOKIE, token)  # as if the cookie had been copied
    assert client.get("/api/v1/me").status_code == 401


def test_a_session_expires(client):
    owner, email = new_account()
    sign_in(client, email)

    admin(
        "UPDATE login_sessions SET expires_at = now() - interval '1 minute' WHERE owner_id = :id",
        id=owner.owner_id,
    )

    assert client.get("/api/v1/documents").status_code == 401


def test_a_new_password_signs_the_owner_out(client):
    owner, email = new_account()
    sign_in(client, email)

    give_login(owner.owner_id, email, "another-made-up-password")

    assert client.get("/api/v1/me").status_code == 401
    assert sign_in(client, email).status_code == 401


def test_neither_password_nor_token_is_stored(client):
    owner, email = new_account()
    sign_in(client, email)

    ((stored,),) = admin("SELECT password_hash FROM owners WHERE id = :id", id=owner.owner_id)
    ((token_hash,),) = admin(
        "SELECT token_hash FROM login_sessions WHERE owner_id = :id", id=owner.owner_id
    )

    assert PASSWORD not in stored and stored.startswith("scrypt$")
    assert token_hash != client.cookies[SESSION_COOKIE]


@pytest.mark.parametrize(
    ("email", "password", "message"),
    [("not-an-email", PASSWORD, "email"), ("short@example.com", "short", "characters")],
)
def test_a_bad_email_or_short_password_is_refused(migrated_db, email, password, message):
    owner = make_owner("Maya Example")

    with pytest.raises(ValueError, match=message):
        give_login(owner.owner_id, email, password)


def test_two_owners_cannot_share_an_email(migrated_db):
    _, email = new_account()
    other = make_owner("Sam Example")

    with pytest.raises(ValueError, match="already uses"):
        give_login(other.owner_id, email)


def test_the_block_can_be_switched_off_for_development():
    throttle = LoginThrottle(enabled=False)
    for _ in range(50):
        throttle.failed("1.2.3.4", "maya@example.com")

    assert not throttle.blocked("1.2.3.4", "maya@example.com")
