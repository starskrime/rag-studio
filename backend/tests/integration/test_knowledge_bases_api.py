import re
import threading
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.db import dispose_engine
from app.main import app

URL = "/api/v1/knowledge-bases"


def _create(client, name, **extra):
    return client.post(URL, json={"name": name, **extra})


def _total(client):
    return client.get(URL).json()["total"]


def test_create_trims_and_returns_uuid_and_equal_timestamps(kb_client):
    """AC4: name is trimmed, id is a UUID, timestamps are equal and UTC."""
    r = _create(kb_client, "  Papers  ")
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "Papers"
    assert str(uuid.UUID(body["id"])) == body["id"]
    assert body["created_at"] == body["updated_at"]
    assert body["created_at"].endswith("Z")
    assert kb_client.get(f"{URL}/{body['id']}").json() == body


def test_data_survives_a_new_app_on_the_same_file(kb_client):
    """A fresh client and engine on the same file still read the row."""
    created = _create(kb_client, "Papers").json()
    dispose_engine()
    r = TestClient(app).get(f"{URL}/{created['id']}")
    assert r.status_code == 200
    assert r.json() == created


def test_duplicate_name_is_409_case_insensitive_with_envelope(kb_client):
    """AC5: papers/PAPERS collide with Papers and answer with the error envelope."""
    _create(kb_client, "Papers")
    for dup in ("papers", "PAPERS"):
        r = _create(kb_client, dup)
        assert r.status_code == 409
        error = r.json()["error"]
        assert error["code"] == "knowledge_base_name_taken"
        assert error["correlation_id"] == r.headers["X-Correlation-ID"]
    assert _total(kb_client) == 1


def test_eszett_collides_with_ss(kb_client):
    """casefold makes a sharp s collide with ss."""
    _create(kb_client, "Straße")
    assert _create(kb_client, "STRASSE").status_code == 409


def test_name_boundaries(kb_client):
    """AC6: 80 chars pass, invalid names and descriptions are 422 and create nothing."""
    assert _create(kb_client, f"  {'a' * 80}  ").status_code == 201
    too_long = _create(kb_client, "b" * 81)
    assert too_long.status_code == 422
    assert too_long.json()["error"]["details"][0]["path"] == "body.name"
    assert _create(kb_client, "   ").status_code == 422
    assert kb_client.post(URL, json={"name": 123}).status_code == 422
    raw = kb_client.post(
        URL, content="{nope", headers={"Content-Type": "application/json"}
    )
    assert raw.status_code == 422
    assert _create(kb_client, "c", description="d" * 501).status_code == 422
    assert _total(kb_client) == 1


def test_pagination_has_no_repeats_and_stable_total(kb_client):
    """AC7: two pages of 2+1 items, same total, no repeats; bad limits are 422."""
    for name in ("one", "two", "three"):
        _create(kb_client, name)
    first = kb_client.get(URL, params={"limit": 2, "offset": 0}).json()
    second = kb_client.get(URL, params={"limit": 2, "offset": 2}).json()
    assert (len(first["items"]), len(second["items"])) == (2, 1)
    assert first["total"] == second["total"] == 3
    ids = [i["id"] for i in first["items"] + second["items"]]
    assert len(set(ids)) == 3
    for params in ({"limit": 0}, {"limit": 201}, {"offset": -1}):
        assert kb_client.get(URL, params=params).status_code == 422


def test_offset_beyond_total_returns_empty_page_with_total(kb_client):
    """An offset past the end is an empty page that still reports the total."""
    _create(kb_client, "one")
    body = kb_client.get(URL, params={"offset": 10}).json()
    assert body == {"items": [], "total": 1, "limit": 50, "offset": 10}


def test_q_is_a_case_insensitive_substring_and_wildcards_are_literal(kb_client):
    """AC7: q=pap finds Papers; % and _ in q match literally."""
    for name in ("Papers", "100%", "a_b", "axb"):
        _create(kb_client, name)

    def names(q):
        return {i["name"] for i in kb_client.get(URL, params={"q": q}).json()["items"]}

    assert names("pap") == {"Papers"}
    assert names("%") == {"100%"}
    assert names("a_b") == {"a_b"}


def test_patch_rename_conflict_leaves_original(kb_client):
    """AC8: renaming onto another KB is 409 and changes nothing."""
    _create(kb_client, "Papers")
    other = _create(kb_client, "Notes").json()
    r = kb_client.patch(f"{URL}/{other['id']}", json={"name": "PAPERS"})
    assert r.status_code == 409
    assert kb_client.get(f"{URL}/{other['id']}").json() == other


def test_patch_case_only_rename_and_same_name_ok_and_updates_updated_at(kb_client):
    """AC8: own-name renames succeed and updated_at moves forward."""
    kb = _create(kb_client, "Papers").json()
    renamed = kb_client.patch(f"{URL}/{kb['id']}", json={"name": "PAPERS"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "PAPERS"
    same = kb_client.patch(f"{URL}/{kb['id']}", json={"name": "PAPERS"})
    assert same.status_code == 200
    assert datetime.fromisoformat(same.json()["updated_at"]) > datetime.fromisoformat(
        kb["updated_at"]
    )
    assert same.json()["created_at"] == kb["created_at"]


def test_patch_empty_body_is_422(kb_client):
    """AC8: PATCH {} and a null name are rejected."""
    kb = _create(kb_client, "Papers").json()
    assert kb_client.patch(f"{URL}/{kb['id']}", json={}).status_code == 422
    assert kb_client.patch(f"{URL}/{kb['id']}", json={"name": None}).status_code == 422


def test_patch_null_description_clears(kb_client):
    """AC8: description null clears the description and keeps the name."""
    kb = _create(kb_client, "Papers", description="x").json()
    r = kb_client.patch(f"{URL}/{kb['id']}", json={"description": None})
    assert r.status_code == 200
    assert r.json()["description"] is None
    assert r.json()["name"] == "Papers"


def test_delete_then_get_and_second_delete_are_404(kb_client):
    """AC9: delete is 204, then GET and DELETE are 404 knowledge_base_not_found."""
    kb = _create(kb_client, "Papers").json()
    assert kb_client.delete(f"{URL}/{kb['id']}").status_code == 204
    for r in (
        kb_client.get(f"{URL}/{kb['id']}"),
        kb_client.delete(f"{URL}/{kb['id']}"),
    ):
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "knowledge_base_not_found"


def test_unknown_id_message_does_not_name_other_kbs(kb_client):
    """The 404 message never reveals other knowledge bases."""
    _create(kb_client, "Secret project")
    r = kb_client.get(f"{URL}/{uuid.uuid4()}")
    assert r.status_code == 404
    assert not re.search("secret", r.text, re.IGNORECASE)


def test_two_threads_creating_same_name_yield_one_201_one_409(kb_client):
    """Concurrent creates of one name cannot both succeed."""
    barrier = threading.Barrier(2)
    statuses: list[int] = []

    def post():
        client = TestClient(app)
        barrier.wait()
        statuses.append(_create(client, "Papers").status_code)

    threads = [threading.Thread(target=post) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(statuses) == [201, 409]
    assert _total(kb_client) == 1


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_routes_use_the_error_envelope_for_unknown_ids(kb_client, method):
    """Every id route answers 404 with the envelope for an unknown id."""
    kwargs = {"json": {"name": "x"}} if method == "patch" else {}
    r = getattr(kb_client, method)(f"{URL}/missing", **kwargs)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "knowledge_base_not_found"
