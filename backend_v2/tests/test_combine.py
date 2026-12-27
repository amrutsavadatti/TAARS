"""Combining entries about one job. Everything here is made up."""

from sqlalchemy import select

from app.storage.db import owner_session
from app.storage.models import Fact, Link
from tests.conftest import make_owner, key
from tests.test_lookups import add, chunk, fact, link, run
from tests.test_similar import URL, client  # noqa: F401  (client is a fixture)

WORK = "https://example.com/work"


def two_documents(owner):
    """One job in two documents, which describe different work."""
    ads = fact("role", "Web Developer", "Acme", start="2021-08", end="2024-05", summary="Built ads.")
    add(owner, ads, chunk(0, "Built ads, until May 2024."))
    search = fact(
        "role", "Web Developer", "Acme", start="2021-08", end="2024-07", summary="Built search."
    )
    add(owner, search, chunk(0, "Built search, until July 2024."), link(WORK, "Work", fact_id=search.id))
    return ads, search


def body(*facts, **changes):
    return {
        "fact_ids": [str(f.id) for f in facts],
        "title": "Web Developer",
        "organization": "Acme",
        "start_date": "2021-08",
        "end_date": "2024-05",
        "is_current": False,
        "skills": ["Kafka"],
        "summary": "Built ads.\nBuilt search.",
        **changes,
    }


def combine(client, owner, *facts, **changes):
    return client.post(f"{URL}/combine", json=body(*facts, **changes), headers=key(owner))


def facts_of(client, owner, item):
    """The facts and links of the document an item is in, as stored."""

    async def read(sessions):
        async with owner_session(sessions, owner.owner_id) as session:
            facts = await session.scalars(select(Fact).where(Fact.document_id == item.document_id))
            links = await session.scalars(select(Link).where(Link.document_id == item.document_id))
            return (
                {str(f.id): {"summary": f.summary, "skills": f.skills, "excluded": f.excluded} for f in facts},
                [{"url": x.url, "fact_id": str(x.fact_id)} for x in links],
            )

    return run(read)


def test_combining_keeps_one_entry_with_everything_and_can_be_undone(client):
    owner = make_owner("Maya Example")
    ads, search = two_documents(owner)

    response = combine(client, owner, ads, search)

    assert response.status_code == 201 and response.json() == {"fact_id": str(ads.id)}
    kept = facts_of(client, owner, ads)[0][str(ads.id)]
    assert kept["summary"] == "Built ads.\nBuilt search." and kept["skills"] == ["Kafka"]
    assert facts_of(client, owner, search)[0][str(search.id)]["excluded"]
    assert client.get(URL, headers=key(owner)).json() == []

    assert client.post(f"{URL}/{ads.id}/separate", headers=key(owner)).status_code == 204
    assert facts_of(client, owner, ads)[0][str(ads.id)]["summary"] == "Built ads."
    facts, links = facts_of(client, owner, search)
    assert not facts[str(search.id)]["excluded"]
    assert [l["fact_id"] for l in links] == [str(search.id)]
    assert client.post(f"{URL}/{ads.id}/separate", headers=key(owner)).status_code == 404


def test_links_move_to_the_combined_entry(client):
    owner = make_owner("Maya Example")
    ads, search = two_documents(owner)

    combine(client, owner, ads, search)

    assert [l["fact_id"] for l in facts_of(client, owner, search)[1]] == [str(ads.id)]


def test_only_text_whose_dates_changed_is_asked_about(client):
    owner = make_owner("Maya Example")
    ads, search = two_documents(owner)

    combine(client, owner, ads, search)

    (found,) = client.get(f"{URL}/sections", headers=key(owner)).json()
    assert found["left_out"]["end_date"] == "2024-07"
    assert [k["end_date"] for k in found["kept"]] == ["2024-05"]


def test_choosing_the_other_dates_asks_about_the_kept_entrys_text(client):
    owner = make_owner("Maya Example")
    ads, search = two_documents(owner)

    combine(client, owner, ads, search, end_date="2024-07")

    (found,) = client.get(f"{URL}/sections", headers=key(owner)).json()
    assert found["fact_id"] == str(ads.id) and found["left_out"]["end_date"] == "2024-05"
    done = client.post(f"{URL}/sections/checked", json={"fact_id": str(ads.id)}, headers=key(owner))
    assert done.status_code == 204
    assert client.get(f"{URL}/sections", headers=key(owner)).json() == []


def test_deleting_the_file_that_holds_it_brings_the_others_back(client):
    owner = make_owner("Maya Example")
    ads, search = two_documents(owner)
    combine(client, owner, ads, search)

    deleted = client.delete(f"/api/v1/documents/{ads.document_id}", headers=key(owner))

    assert deleted.status_code == 204
    facts, links = facts_of(client, owner, search)
    assert not facts[str(search.id)]["excluded"]
    assert [(l["url"], l["fact_id"]) for l in links] == [(WORK, str(search.id))]


def test_switching_a_combined_entry_back_on_returns_its_links(client):
    owner = make_owner("Maya Example")
    ads, search = two_documents(owner)
    combine(client, owner, ads, search)

    path = f"/api/v1/documents/{search.document_id}/facts/{search.id}"
    client.patch(path, json={"excluded": False}, headers=key(owner))

    assert [l["fact_id"] for l in facts_of(client, owner, search)[1]] == [str(search.id)]


def test_an_owner_can_only_combine_their_own_entries_of_one_kind(client):
    maya, sam = make_owner("Maya Example"), make_owner("Sam Example")
    ads, search = two_documents(maya)
    project = fact("project", "Parcel Tracker")
    add(maya, project)

    assert combine(client, sam, ads, search).status_code == 404
    assert client.post(f"{URL}/{ads.id}/separate", headers=key(sam)).status_code == 404
    assert combine(client, maya, ads, project).status_code == 422
    assert len(client.get(URL, headers=key(maya)).json()) == 1
