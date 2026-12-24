"""Write rules and seeding across restarts, against real migrations."""

import threading
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_scope, write_with_retry
from app.main import app
from app.models import Prompt, PromptDefault, PromptVersion
from app.prompts import (
    PURPOSES,
    PromptError,
    PromptNotFound,
    archive_prompt,
    create_prompt,
    preview,
    save_version,
    seed_prompts,
    set_default,
)

ANSWER = PURPOSES["answer"].seed


def _variant(tag: str, purpose: str = "answer") -> dict[str, str]:
    seed = PURPOSES[purpose].seed
    return {**seed, "user": f"{seed['user']} {tag}"}


@pytest.fixture
def seeded(migrated_db):
    seed_prompts()


def _default_prompt_id(purpose: str) -> str:
    with session_scope() as s:
        return s.scalar(
            select(PromptVersion.prompt_id)
            .join(PromptDefault, PromptDefault.prompt_version_id == PromptVersion.id)
            .where(PromptDefault.purpose == purpose)
        )


def _save(prompt_id: str, template=None, **kw) -> PromptVersion:
    kw = {
        "restore_from_version_id": None,
        "parent_id": None,
        "note": None,
        "expected_latest_id": None,
    } | kw
    return write_with_retry(
        lambda s: save_version(s, prompt_id, template=template, **kw)
    )


def _versions(prompt_id: str) -> list[PromptVersion]:
    with session_scope() as s:
        return list(
            s.scalars(
                select(PromptVersion)
                .where(PromptVersion.prompt_id == prompt_id)
                .order_by(PromptVersion.revision)
            )
        )


def _error_code(fn) -> str:
    with pytest.raises(PromptError) as caught:
        fn()
    return caught.value.code


def test_seed_creates_four_defaults_at_revision_1(seeded):
    """AC1: each purpose has a seeded prompt, a revision 1 and a default pointing at it."""
    with session_scope() as s:
        prompts = list(s.scalars(select(Prompt)))
        defaults = {
            d.purpose: d.prompt_version_id for d in s.scalars(select(PromptDefault))
        }
        versions = {v.id: v for v in s.scalars(select(PromptVersion))}
    assert {p.purpose for p in prompts} == set(PURPOSES)
    assert {p.name for p in prompts} == {"Default"}
    assert set(defaults) == set(PURPOSES)
    for purpose, version_id in defaults.items():
        v = versions[version_id]
        assert (v.revision, v.parent_id, v.note) == (1, None, "Seeded default")
        assert v.template == PURPOSES[purpose].seed


def test_three_app_starts_create_no_extra_rows(migrated_db, storage_root):
    """Seeding is keyed on seed_key, so repeated lifespans add nothing."""
    for _ in range(3):
        with TestClient(app):
            pass
    with session_scope() as s:
        assert len(list(s.scalars(select(Prompt)))) == 4
        assert len(list(s.scalars(select(PromptVersion)))) == 4
        assert len(list(s.scalars(select(PromptDefault)))) == 4


def test_edits_archive_and_default_survive_restart(seeded):
    """AC3: a re-seed never touches edits, a second prompt, its default or its archive."""
    old = _default_prompt_id("answer")
    v2 = _save(old, _variant("edited"))
    other = write_with_retry(
        lambda s: create_prompt(
            s, purpose="answer", name="Other", description=None, template=None
        )
    )
    other_v1 = _versions(other.id)[0]
    write_with_retry(lambda s: set_default(s, "answer", other_v1.id))
    write_with_retry(lambda s: archive_prompt(s, old))
    seed_prompts()
    with session_scope() as s:
        assert s.get(PromptDefault, "answer").prompt_version_id == other_v1.id
        assert s.get(Prompt, old).archived_at is not None
        assert len(list(s.scalars(select(Prompt)))) == 5
    assert [v.id for v in _versions(old)][-1] == v2.id


def _with_newer_seed(monkeypatch, purpose: str = "answer") -> dict[str, str]:
    """Pretend the app now ships another seed for a purpose; returns that seed."""
    newer = _variant("newer", purpose)
    monkeypatch.setitem(PURPOSES, purpose, replace(PURPOSES[purpose], seed=newer))
    return newer


@pytest.mark.parametrize("purpose", list(PURPOSES))
def test_untouched_seed_gets_the_new_version(seeded, monkeypatch, purpose):
    """A new seed is appended to an untouched prompt once and becomes the default; revision 1 keeps its text and hash."""
    pid = _default_prompt_id(purpose)
    [r1] = _versions(pid)
    newer = _with_newer_seed(monkeypatch, purpose)
    seed_prompts()
    seed_prompts()
    old, new = _versions(pid)
    assert (old.id, old.template, old.content_hash) == (
        r1.id,
        r1.template,
        r1.content_hash,
    )
    assert (new.revision, new.parent_id, new.template) == (2, r1.id, newer)
    with session_scope() as s:
        assert s.get(PromptDefault, purpose).prompt_version_id == new.id


@pytest.mark.parametrize("choice", ["edited", "archived", "other default"])
def test_upgrade_leaves_user_choices_alone(seeded, monkeypatch, choice):
    """An edited or archived seed prompt gets no new version, and a default the user chose stays."""
    pid = _default_prompt_id("answer")
    if choice == "edited":
        _save(pid, _variant("mine"))
    else:
        other = write_with_retry(
            lambda s: create_prompt(
                s, purpose="answer", name="Other", description=None, template=None
            )
        )
        chosen = _versions(other.id)[0].id
        write_with_retry(lambda s: set_default(s, "answer", chosen))
        if choice == "archived":
            write_with_retry(lambda s: archive_prompt(s, pid))
    with session_scope() as s:
        default = s.get(PromptDefault, "answer").prompt_version_id
    count = len(_versions(pid))
    _with_newer_seed(monkeypatch)
    seed_prompts()
    assert len(_versions(pid)) == count + (choice == "other default")
    with session_scope() as s:
        assert s.get(PromptDefault, "answer").prompt_version_id == default


def test_concurrent_seed_is_safe(migrated_db, monkeypatch):
    """Two processes seeding, then upgrading, at once leave one set of rows."""

    def seed_twice_at_once():
        barrier = threading.Barrier(2)

        def run():
            barrier.wait()
            seed_prompts()

        threads = [threading.Thread(target=run) for _ in range(2)]
        [t.start() for t in threads]
        [t.join() for t in threads]

    seed_twice_at_once()
    with session_scope() as s:
        assert len(list(s.scalars(select(Prompt)))) == 4
        assert len(list(s.scalars(select(PromptVersion)))) == 4
        assert len(list(s.scalars(select(PromptDefault)))) == 4
    _with_newer_seed(monkeypatch)
    seed_twice_at_once()
    assert [v.revision for v in _versions(_default_prompt_id("answer"))] == [1, 2]


def test_save_sets_revision_parent_hash_and_leaves_r1_untouched(seeded):
    """AC4: an edit appends revision 2 whose parent is r1; r1 is unchanged."""
    pid = _default_prompt_id("answer")
    r1 = _versions(pid)[0]
    r2 = _save(pid, _variant("v2"), note="tweak")
    assert (r2.revision, r2.parent_id, r2.note) == (2, r1.id, "tweak")
    assert r2.content_hash != r1.content_hash
    again = _versions(pid)[0]
    assert (again.template, again.content_hash) == (r1.template, r1.content_hash)


def test_same_template_again_is_unchanged_template(seeded):
    """A save equal to the latest version adds no row."""
    pid = _default_prompt_id("answer")
    assert _error_code(lambda: _save(pid, ANSWER)) == "unchanged_template"
    assert len(_versions(pid)) == 1


def test_edit_from_older_base_records_parent(seeded):
    """Editing from an older base is allowed and the base is recorded."""
    pid = _default_prompt_id("answer")
    r1 = _versions(pid)[0]
    _save(pid, _variant("v2"))
    r3 = _save(pid, _variant("v3"), parent_id=r1.id)
    assert (r3.revision, r3.parent_id) == (3, r1.id)


def test_parent_must_belong_to_the_same_prompt(seeded):
    """A lineage parent from another prompt is refused and no row is written."""
    other = _versions(_default_prompt_id("query_rewrite"))[0]
    pid = _default_prompt_id("answer")
    with pytest.raises(PromptNotFound):
        _save(pid, _variant("v2"), parent_id=other.id)
    assert len(_versions(pid)) == 1


def test_preview_of_a_stored_schema_tolerates_a_variable_the_registry_dropped():
    """A stored version keeps rendering after the registry drops one of its variables."""
    schema = [{"name": "gone", "required": False, "untrusted": False}]
    out = preview("answer", {"system": "s", "user": "{{gone}}"}, None, schema)
    assert out["rendered"]["user"] == "<sample gone>"


def test_restore_creates_new_revision_with_equal_hash(seeded):
    """AC16: restoring r1 appends r3 with r1's template and hash."""
    pid = _default_prompt_id("answer")
    r1 = _versions(pid)[0]
    _save(pid, _variant("v2"))
    r3 = _save(pid, restore_from_version_id=r1.id, note="back")
    assert (r3.revision, r3.content_hash, r3.template) == (
        3,
        r1.content_hash,
        r1.template,
    )


def test_restore_rejects_other_prompts_version(seeded):
    """A restore source must belong to the same prompt."""
    other = _versions(_default_prompt_id("query_rewrite"))[0]
    pid = _default_prompt_id("answer")
    with pytest.raises(PromptNotFound):
        _save(pid, restore_from_version_id=other.id)
    assert len(_versions(pid)) == 1


def test_restore_rechecks_live_registry(seeded, monkeypatch):
    """A stored version using a variable the registry dropped fails with invalid_template."""
    pid = _default_prompt_id("answer")
    r1 = _versions(pid)[0]
    _save(pid, _variant("v2"))
    answer = PURPOSES["answer"]
    monkeypatch.setitem(
        PURPOSES,
        "answer",
        replace(answer, variables=[v for v in answer.variables if v.name != "history"]),
    )
    with pytest.raises(PromptError) as caught:
        _save(pid, restore_from_version_id=r1.id)
    assert caught.value.code == "invalid_template"
    assert "unknown_placeholder" in {i.code for i in caught.value.details}
    assert len(_versions(pid)) == 2


def test_whitespace_over_cap_and_long_note_rejected_without_row(seeded):
    """Review Focus 1: the cap counts raw characters, and an over-long note is refused."""
    pid = _default_prompt_id("answer")
    blank = {"system": " " * 20_001, "user": ANSWER["user"]}
    with pytest.raises(PromptError) as caught:
        _save(pid, blank)
    assert caught.value.code == "invalid_template"
    assert {"template_too_long", "empty_template"} <= {
        i.code for i in caught.value.details
    }
    assert (
        _error_code(lambda: _save(pid, _variant("v2"), note="x" * 501))
        == "invalid_note"
    )
    assert len(_versions(pid)) == 1


def test_expected_latest_id_race_one_winner(seeded):
    """AC13: two saves from the same base give one new revision and one revision_conflict."""
    pid = _default_prompt_id("answer")
    base = _versions(pid)[0].id
    barrier = threading.Barrier(2)
    outcomes: list[object] = []

    def run(tag: str) -> None:
        barrier.wait()
        try:
            outcomes.append(_save(pid, _variant(tag), expected_latest_id=base))
        except PromptError as exc:
            outcomes.append(exc.code)

    threads = [threading.Thread(target=run, args=(t,)) for t in ("a", "b")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(o for o in outcomes if isinstance(o, str)) == ["revision_conflict"]
    assert [v.revision for v in _versions(pid)] == [1, 2]


def test_clone_copies_template_with_cross_prompt_parent(seeded):
    """AC12: a clone starts at revision 1 with the source's template and parent."""
    src = _versions(_default_prompt_id("answer"))[0]
    clone = write_with_retry(
        lambda s: create_prompt(
            s,
            purpose="answer",
            name="Clone",
            description="d",
            template=src.template,
            source_version=s.get(PromptVersion, src.id),
        )
    )
    (v,) = _versions(clone.id)
    assert (v.revision, v.parent_id, v.template) == (1, src.id, src.template)


def test_clone_name_conflict(seeded):
    """A name differing only by case and spacing is taken."""
    code = _error_code(
        lambda: write_with_retry(
            lambda s: create_prompt(
                s, purpose="answer", name="  DEFAULT ", description=None, template=None
            )
        )
    )
    assert code == "prompt_name_taken"


def test_archive_blocked_when_default_and_idempotent_otherwise(seeded):
    """AC11: a default prompt cannot be archived; archiving twice is harmless."""
    pid = _default_prompt_id("answer")
    assert (
        _error_code(lambda: write_with_retry(lambda s: archive_prompt(s, pid)))
        == "prompt_is_default"
    )
    other = write_with_retry(
        lambda s: create_prompt(
            s, purpose="answer", name="Other", description=None, template=None
        )
    )
    first = write_with_retry(lambda s: archive_prompt(s, other.id))
    second = write_with_retry(lambda s: archive_prompt(s, other.id))
    assert first.archived_at is not None
    assert second.archived_at == first.archived_at


def test_archived_prompt_rejects_versions_and_default(seeded):
    """An archived prompt takes no new revision and cannot become the default."""
    other = write_with_retry(
        lambda s: create_prompt(
            s, purpose="answer", name="Other", description=None, template=None
        )
    )
    v1 = _versions(other.id)[0]
    write_with_retry(lambda s: archive_prompt(s, other.id))
    assert _error_code(lambda: _save(other.id, _variant("v2"))) == "prompt_archived"
    assert (
        _error_code(lambda: write_with_retry(lambda s: set_default(s, "answer", v1.id)))
        == "prompt_archived"
    )


def test_set_default_rejects_other_purpose_version(seeded):
    """A version can only be the default of its own purpose."""
    foreign = _versions(_default_prompt_id("query_rewrite"))[0]
    code = _error_code(
        lambda: write_with_retry(lambda s: set_default(s, "answer", foreign.id))
    )
    assert code == "purpose_mismatch"
