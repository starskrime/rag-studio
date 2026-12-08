"""Validation, profiles and immutable versions against real migrations."""

import threading

import pytest
from sqlalchemy import func, select

from app.db import session_scope, write_with_retry
from app.errors import ApiError
from app.models import ConfigProfile, ConfigVersion, Prompt, PromptVersion
from app.pipeline_config import (
    check_config,
    clone_profile,
    create_profile,
    default_config,
    reset_profile,
    save_version,
    seed_default_profile,
)
from app.prompts import (
    archive_prompt,
    create_prompt,
    resolve_prompt_version,
    seed_prompts,
)


@pytest.fixture
def seeded(migrated_db):
    seed_prompts()
    seed_default_profile()


def _default() -> dict:
    with session_scope() as s:
        return default_config(s)


def _check(data: dict):
    with session_scope() as s:
        return check_config(s, data)


def _paths(check) -> set[str]:
    return {e["path"] for e in check.errors}


def _default_profile_id() -> str:
    with session_scope() as s:
        return s.scalar(select(ConfigProfile.id).where(ConfigProfile.name == "default"))


def _save(profile_id, effective, parent_revision, note=None):
    return write_with_retry(
        lambda s: save_version(
            s,
            profile_id,
            effective=effective,
            note=note,
            parent_revision=parent_revision,
        )
    )


def _count(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_seed_makes_one_default_profile_at_revision_1(seeded):
    """AC1: the default profile holds the T05 seeded prompt ids and survives restarts."""
    seed_default_profile()
    seed_default_profile()
    with session_scope() as s:
        v = s.scalars(select(ConfigVersion)).one()
        assert s.scalars(select(ConfigProfile)).one().name == "default"
        assert v.revision == 1
        assert v.effective == default_config(s)
        assert v.effective["generation"]["prompt_version_id"] == s.scalar(
            select(PromptVersion.id).join(Prompt).where(Prompt.purpose == "answer")
        )


def test_default_config_is_valid(seeded):
    """The default document passes the one validator with no errors."""
    check = _check(_default())
    assert check.valid and check.resolved == _default()


def test_temperature_on_a_model_without_support_is_an_error(seeded, monkeypatch):
    """AC6: a set temperature on a no-temperature model fails; null only marks it disabled."""
    from app import pipeline_config as pc

    catalog = {k: dict(v) for k, v in pc.static_catalog().items()}
    model = _default()["generation"]["model"]
    catalog[model]["supports_temperature"] = False
    monkeypatch.setattr(pc, "load_catalog", lambda session: catalog)
    cfg = _default()
    ok = _check(cfg)
    assert ok.valid
    assert {d["path"] for d in ok.disabled_fields} == {
        "summarization.temperature",
        "generation.temperature",
        "retrieval.rewrite_temperature",
    }
    cfg["generation"]["temperature"] = 0.2
    bad = _check(cfg)
    assert _paths(bad) == {"generation.temperature"}


def test_model_rules_name_the_catalog_and_capability(seeded):
    """An unknown model, a wrong kind and a missing capability are each rejected."""
    cfg = _default()
    cfg["generation"]["model"] = "nope-1"
    cfg["embedding"]["model"] = "gpt-6.2-astra"
    cfg["embedding"]["dimensions"] = 256
    bad = _check(cfg)
    assert _paths(bad) == {
        "generation.model",
        "embedding.model",
        "embedding.dimensions",
    }
    assert (
        "catalog"
        in next(e for e in bad.errors if e["path"] == "generation.model")["message"]
    )


def test_ceilings_name_the_env_var(seeded):
    """Concurrency and render dpi above the deployment ceilings are rejected by name."""
    cfg = _default()
    cfg["summarization"]["concurrency"] = 1000
    cfg["partition"]["render_dpi"] = 1000
    bad = _check(cfg)
    messages = {e["path"]: e["message"] for e in bad.errors}
    assert "MAX_CONCURRENCY" in messages["summarization.concurrency"]
    assert "MAX_RENDER_DPI" in messages["partition.render_dpi"]


def test_selector_unknown_and_wrong_purpose(seeded):
    """AC7: an unknown version id and a wrong-purpose id are rejected, naming the purpose."""
    cfg = _default()
    cfg["summarization"]["prompt_version_id"] = "missing"
    cfg["evaluation"]["prompt_version_id"] = cfg["generation"]["prompt_version_id"]
    bad = _check(cfg)
    assert _paths(bad) == {
        "summarization.prompt_version_id",
        "evaluation.prompt_version_id",
    }
    assert (
        "eval_judge"
        in next(e for e in bad.errors if e["path"].startswith("eval"))["message"]
    )


def test_archived_prompt_rejected_for_new_saves_but_still_resolves(seeded):
    """Review focus 4: selecting an archived prompt fails, a stored version still resolves."""
    cfg = _default()
    with session_scope(write=True) as s:
        prompt = create_prompt(
            s, purpose="answer", name="Old", description=None, template=None
        )
        old_id = s.scalar(
            select(PromptVersion.id).where(PromptVersion.prompt_id == prompt.id)
        )
        cfg["generation"]["prompt_version_id"] = old_id
        archive_prompt(s, prompt.id)
    assert _paths(_check(cfg)) == {"generation.prompt_version_id"}
    with session_scope() as s:
        assert resolve_prompt_version(s, old_id, purpose="answer").id == old_id


def test_error_messages_cap_echoed_input(seeded):
    """A huge bad value is not echoed back in full."""
    cfg = _default()
    cfg["generation"]["model"] = "x" * 5000
    cfg["partition"]["strategy"] = "y" * 5000
    assert all(len(e["message"]) <= 300 for e in _check(cfg).errors)


def test_save_appends_revision_and_identical_content_is_a_noop(seeded):
    """AC3: a changed save adds revision 2; the same content adds no row."""
    pid, cfg = _default_profile_id(), _default()
    cfg["retrieval"]["top_k"] = 3
    v2, created = _save(pid, cfg, 1, note="top 3")
    assert (v2.revision, created, v2.note) == (2, True, "top 3")
    again, created = _save(pid, cfg, 2)
    assert (again.id, created) == (v2.id, False)
    assert _count(ConfigVersion) == 2


def test_invalid_save_stores_nothing(seeded):
    """AC4: a rejected save leaves the version table unchanged."""
    cfg = _default()
    cfg["retrieval"]["top_k"] = 0
    with pytest.raises(ApiError) as e:
        _save(_default_profile_id(), cfg, 1)
    assert (e.value.status_code, e.value.code) == (422, "validation_error")
    assert _count(ConfigVersion) == 1


def test_stale_parent_revision_conflicts(seeded):
    """A save from an old revision raises 409 revision_conflict."""
    pid, cfg = _default_profile_id(), _default()
    cfg["retrieval"]["top_k"] = 3
    _save(pid, cfg, 1)
    cfg["retrieval"]["top_k"] = 4
    with pytest.raises(ApiError) as e:
        _save(pid, cfg, 1)
    assert (e.value.status_code, e.value.code) == (409, "revision_conflict")


def test_two_concurrent_saves_from_one_parent_give_one_success(seeded):
    """Review focus 3: two editors from the same parent get one version and one 409."""
    pid = _default_profile_id()
    barrier, results = threading.Barrier(2), []

    def run(top_k):
        cfg = _default()
        cfg["retrieval"]["top_k"] = top_k
        barrier.wait()
        try:
            results.append(_save(pid, cfg, 1)[0].revision)
        except ApiError as exc:
            results.append(exc.code)

    threads = [threading.Thread(target=run, args=(k,)) for k in (3, 4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(map(str, results)) == ["2", "revision_conflict"]
    assert _count(ConfigVersion) == 2


def test_switching_chunk_strategy_leaves_no_old_keys(seeded):
    """Review focus 2: a profile created with a recursive chunker has only its keys."""
    effective = {"chunking": {"strategy": "recursive", "chunk_size": 800}}
    v = write_with_retry(lambda s: create_profile(s, "rec", effective))
    assert v.effective["chunking"]["strategy"] == "recursive"
    assert "max_characters" not in v.effective["chunking"]


def test_reset_appends_default_and_keeps_history(seeded):
    """Reset at revision 3 appends revision 4 equal to the default; a second reset is a no-op."""
    pid, cfg = _default_profile_id(), _default()
    for rev, k in ((1, 3), (2, 4)):
        cfg["retrieval"]["top_k"] = k
        _save(pid, cfg, rev)
    v4, created = write_with_retry(lambda s: reset_profile(s, pid))
    assert (v4.revision, created, v4.effective) == (4, True, _default())
    again, created = write_with_retry(lambda s: reset_profile(s, pid))
    assert (again.id, created) == (v4.id, False)
    assert _count(ConfigVersion) == 4


def test_clone_and_duplicate_name(seeded):
    """AC9: clone copies the chosen revision as revision 1; a taken name is a 409."""
    pid = _default_profile_id()
    v = write_with_retry(lambda s: clone_profile(s, pid, "copy"))
    assert v.revision == 1 and v.effective == _default()
    with session_scope() as s:
        copy = s.get(ConfigProfile, v.profile_id)
        assert copy.parent_profile_id == pid
    with pytest.raises(ApiError) as e:
        write_with_retry(lambda s: clone_profile(s, pid, "copy"))
    assert (e.value.status_code, e.value.code) == (409, "profile_name_taken")


def test_failed_create_leaves_no_profile(seeded):
    """A create with an invalid body leaves no partial profile or version."""
    with pytest.raises(ApiError):
        write_with_retry(
            lambda s: create_profile(s, "bad", {"retrieval": {"top_k": 0}})
        )
    assert _count(ConfigProfile) == 1 and _count(ConfigVersion) == 1


def test_unknown_profile_is_404(seeded):
    """Saving to a missing profile is 404 not_found."""
    with pytest.raises(ApiError) as e:
        _save("missing", _default(), 1)
    assert e.value.status_code == 404


def test_custom_prompt_selectable(seeded):
    """A newly created answer prompt version can be selected in a save."""
    with session_scope(write=True) as s:
        p = create_prompt(
            s,
            purpose="answer",
            name="Mine",
            description="",
            template=None,
        )
        vid = s.scalar(select(PromptVersion.id).where(PromptVersion.prompt_id == p.id))
    cfg = _default()
    cfg["generation"]["prompt_version_id"] = vid
    assert _save(_default_profile_id(), cfg, 1)[1] is True
