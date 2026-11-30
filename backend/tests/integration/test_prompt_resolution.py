"""History is retained for later runs: a version id always resolves to what it was."""

import pytest
from sqlalchemy import select

from app.db import session_scope, write_with_retry
from app.models import PromptVersion
from app.prompts import (
    PromptError,
    PromptNotFound,
    archive_prompt,
    create_prompt,
    get_default_version_id,
    resolve_prompt_version,
    save_version,
    seed_prompts,
)


@pytest.fixture
def answer_version_id(migrated_db) -> str:
    seed_prompts()
    with session_scope() as s:
        return get_default_version_id(s, "answer")


def _edit(prompt_id: str, version_id: str):
    with session_scope() as s:
        old = resolve_prompt_version(s, version_id, purpose="answer")
    template = {**old.template, "user": old.template["user"] + " edited"}
    return write_with_retry(
        lambda s: save_version(
            s,
            prompt_id,
            template=template,
            restore_from_version_id=None,
            parent_id=None,
            note=None,
            expected_latest_id=None,
        )
    )


def test_resolved_revision_1_unchanged_after_revision_2_saved(answer_version_id):
    """AC10: a run holding r1's id still gets r1's template and hash after an edit."""
    with session_scope() as s:
        before = resolve_prompt_version(s, answer_version_id, purpose="answer")
        prompt_id = s.get(PromptVersion, answer_version_id).prompt_id
    r2 = _edit(prompt_id, answer_version_id)
    with session_scope() as s:
        after = resolve_prompt_version(s, answer_version_id, purpose="answer")
    assert r2.id != answer_version_id
    assert (after.template, after.content_hash) == (
        before.template,
        before.content_hash,
    )


def test_resolve_wrong_purpose_raises_purpose_mismatch(answer_version_id):
    """AC9: a version of another purpose is refused."""
    with session_scope() as s, pytest.raises(PromptError) as caught:
        resolve_prompt_version(s, answer_version_id, purpose="query_rewrite")
    assert caught.value.code == "purpose_mismatch"


def test_resolve_unknown_id_raises_not_found(migrated_db):
    """An id that was never stored is not found."""
    with session_scope() as s, pytest.raises(PromptNotFound):
        resolve_prompt_version(s, "missing", purpose="answer")


def test_archived_prompt_versions_still_resolve(answer_version_id):
    """Archiving hides a prompt but never breaks runs that hold its versions."""
    other = write_with_retry(
        lambda s: create_prompt(
            s, purpose="answer", name="Other", description=None, template=None
        )
    )
    with session_scope() as s:
        v1 = s.scalar(select(PromptVersion).where(PromptVersion.prompt_id == other.id))
    write_with_retry(lambda s: archive_prompt(s, other.id))
    with session_scope() as s:
        assert resolve_prompt_version(s, v1.id, purpose="answer").id == v1.id
