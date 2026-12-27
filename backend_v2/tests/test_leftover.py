"""Text that still holds a left-out wording. Everything here is made up."""

from tests.conftest import make_owner
from tests.test_lookups import add, chunk, fact, link
from tests.test_similar import URL, client, key  # noqa: F401  (client is a fixture)

SECTIONS = f"{URL}/sections"
OLD = "Web Developer at Acme, until July 2024."


def two_documents(owner):
    """One job in two documents; the second has the wrong end date."""
    right = fact("role", "Web Developer", "Acme", start="2021-08", end="2024-05")
    wrong = fact("role", "Web Developer", "Acme", start="2021-08", end="2024-07")
    other = fact("role", "Barista", "Beans")
    add(owner, right, chunk(0, "Web Developer at Acme, until May 2024."))
    section = chunk(0, OLD)
    add(owner, wrong, other, section, link("https://example.com/beans", "Beans"))
    return right, wrong, section


def set_fact(client, owner, item, **change):
    path = f"/api/v1/documents/{item.document_id}/facts/{item.id}"
    assert client.patch(path, json=change, headers=key(owner)).status_code == 200


def sections(client, owner):
    return client.get(SECTIONS, headers=key(owner)).json()


def test_leaving_an_entry_out_shows_where_its_wording_still_is(client):
    owner = make_owner("Maya Example")
    right, wrong, section = two_documents(owner)
    assert sections(client, owner) == []

    set_fact(client, owner, wrong, excluded=True)

    (found,) = sections(client, owner)
    assert found["left_out"]["end_date"] == "2024-07"
    assert [k["end_date"] for k in found["kept"]] == ["2024-05"]
    (shown,) = found["sections"]
    assert shown["id"] == str(section.id) and shown["content"] == OLD
    assert shown["also"] == ["Barista", "https://example.com/beans"]


def test_leaving_the_section_out_settles_it(client):
    owner = make_owner("Maya Example")
    _, wrong, section = two_documents(owner)
    set_fact(client, owner, wrong, excluded=True)

    path = f"/api/v1/documents/{wrong.document_id}/chunks/{section.id}"
    client.patch(path, json={"excluded": True}, headers=key(owner))

    assert sections(client, owner) == []


def test_a_checked_section_stays_settled_until_the_entry_changes_again(client):
    owner = make_owner("Maya Example")
    _, wrong, _ = two_documents(owner)
    body = {"fact_id": str(wrong.id)}
    # Only a left-out entry can be marked.
    assert client.post(f"{SECTIONS}/checked", json=body, headers=key(owner)).status_code == 404

    set_fact(client, owner, wrong, excluded=True)
    assert client.post(f"{SECTIONS}/checked", json=body, headers=key(owner)).status_code == 204
    assert sections(client, owner) == []

    set_fact(client, owner, wrong, excluded=False)
    set_fact(client, owner, wrong, excluded=True)
    assert len(sections(client, owner)) == 1


def test_one_owner_cannot_see_or_settle_another_owners_sections(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    _, wrong, _ = two_documents(maya)
    set_fact(client, maya, wrong, excluded=True)
    body = {"fact_id": str(wrong.id)}

    assert sections(client, sam) == []
    assert client.post(f"{SECTIONS}/checked", json=body, headers=key(sam)).status_code == 404
    assert len(sections(client, maya)) == 1
