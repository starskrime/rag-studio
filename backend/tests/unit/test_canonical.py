"""The one canonical-JSON hasher shared by prompt versions, config versions and snapshots."""

from app.canonical import canonical_hash, canonical_json
from app.prompts import content_hash


def test_key_order_does_not_change_json_or_hash() -> None:
    """Dict key order, at any depth, never changes the canonical form."""
    a = {"x": 1, "y": {"b": [1, 2], "a": None}}
    b = {"y": {"a": None, "b": [1, 2]}, "x": 1}
    assert canonical_json(a) == canonical_json(b) == '{"x":1,"y":{"a":null,"b":[1,2]}}'
    assert canonical_hash(a) == canonical_hash(b)


def test_non_ascii_is_kept_and_hash_is_64_hex() -> None:
    """Non-ASCII text is not escaped and the digest is a sha256 hex string."""
    assert canonical_json({"k": "é"}) == '{"k":"é"}'
    assert len(canonical_hash({"k": "é"})) == 64


def test_prompt_content_hash_is_unchanged_by_the_delegation() -> None:
    """Stored prompt hashes stay valid: the digest equals the value pinned before the refactor."""
    template = {"system": "é", "user": "u"}
    assert (
        content_hash(template, [])
        == "a673215e071e00901d8e0e7281d7ad756f53af87314dc5b89b103dd60ac220fe"
    )
