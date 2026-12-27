"""Creating an account. Every person here is made up."""

import uuid

from app.api.auth import SESSION_COOKIE
from tests.test_login import HEADERS, PASSWORD, client, sign_in  # noqa: F401  (client is a fixture)


def sign_up(client, email, name="Maya Example", password=PASSWORD):
    body = {"name": name, "email": email, "password": password}
    return client.post("/api/v1/signup", json=body, headers=HEADERS)


def new_email():
    return f"{uuid.uuid4().hex}@example.com"


def test_a_new_account_is_signed_in_and_can_sign_in_again(client):
    email = new_email()

    response = sign_up(client, f"  {email.upper()} ", name=" Maya Example ")

    assert response.status_code == 200
    assert response.json() == {"name": "Maya Example", "email": email}
    assert client.get("/api/v1/me").json()["email"] == email
    client.cookies.clear()
    assert sign_in(client, email).status_code == 200


def test_a_new_account_starts_empty_and_can_get_a_chat_key(client):
    sign_up(client, new_email())

    assert client.get("/api/v1/documents").json() == []
    assert client.post("/api/v1/chat-key", headers=HEADERS).json()["chat_key"]


def test_an_email_can_only_be_used_once(client):
    email = new_email()
    sign_up(client, email)
    client.cookies.clear()

    response = sign_up(client, email, password="another-made-up-one")

    assert response.status_code == 409
    assert SESSION_COOKIE not in client.cookies
    assert sign_in(client, email).status_code == 200  # the first password still works


def test_what_is_typed_is_checked(client):
    assert sign_up(client, "not-an-email").status_code == 422
    assert sign_up(client, new_email(), name="  ").status_code == 422
    assert sign_up(client, new_email(), password="short").status_code == 422


def test_it_needs_the_apps_header(client):
    body = {"name": "Maya Example", "email": new_email(), "password": PASSWORD}

    assert client.post("/api/v1/signup", json=body).status_code == 403


def test_signing_up_can_be_closed(client):
    client.app.state.signup_enabled = False

    assert sign_up(client, new_email()).status_code == 403


def test_one_address_cannot_keep_making_accounts(client):
    codes = [sign_up(client, new_email()).status_code for _ in range(21)]

    assert codes[-1] == 429
