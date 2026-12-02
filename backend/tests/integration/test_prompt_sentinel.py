# ruff: noqa: F811
"""A saved default prompt version, not the seed text, is what the chat and judge models receive."""

from sqlalchemy import select

from app.db import write_with_retry
from app.models import Prompt
from app.prompts import PURPOSES, latest_version, save_version, set_default
from tests.integration.test_chat_flow import ask, conv  # noqa: F401
from tests.integration.test_evaluation_results import aligned
from tests.integration.test_experiment_run import api, calls, embedder, variant  # noqa: F401
from tests.integration.test_judge import judge
from tests.integration.test_retrieval_evidence import with_retrieval


def sentinel_defaults(*purposes: str) -> dict[str, str]:
    """Save and default a new version per purpose (text: the sentinel plus the required placeholders); returns purpose -> version id."""

    def save(s):
        ids = {}
        for purpose in purposes:
            prompt_id = s.scalar(
                select(Prompt.id).where(Prompt.seed_key == PURPOSES[purpose].seed_key)
            )
            latest = latest_version(s, prompt_id)
            required = " ".join(
                f"{{{{{v.name}}}}}" for v in PURPOSES[purpose].variables if v.required
            )
            marker = f"SENTINEL-{purpose}"
            new = save_version(
                s, prompt_id, template={"system": marker, "user": f"{marker} {required}"},
                restore_from_version_id=None, parent_id=latest.id, note=None,
                expected_latest_id=latest.id,
            )  # fmt: skip
            set_default(s, purpose, new.id)
            ids[purpose] = new.id
        return ids

    return write_with_retry(save)


def seed_phrases(purpose: str) -> list[str]:
    return [PURPOSES[purpose].seed["system"][:40], PURPOSES[purpose].seed["user"][:20]]


def test_chat_rewrite_and_answer_use_the_saved_default_versions(env, conv, model_calls):
    """After new defaults are saved, a follow-up turn sends only their text to the rewrite and answer models."""
    ids = sentinel_defaults("query_rewrite", "answer")
    pinned = {
        "answer_prompt_version_id": ids["answer"],
        "query_rewrite_prompt_version_id": ids["query_rewrite"],
        "config_version_id": with_retrieval(env, rewrite_enabled=True),
    }  # a config version pins its prompts, so a chat turn names the saved versions
    ask(conv, "what is chunk 7?", **pinned)
    ask(conv, "and what about chunk 8?", **pinned)
    systems = {c["system"] for c in model_calls}
    assert any("SENTINEL-query_rewrite" in s for s in systems)
    assert any("SENTINEL-answer" in s for s in systems)
    for c in model_calls:
        assert "SENTINEL-" in c["system"] and "SENTINEL-" in c["user"]
        for purpose in ("query_rewrite", "answer"):
            assert not any(p in c["system"] + c["user"] for p in seed_phrases(purpose))


def test_judge_uses_the_saved_default_version(api, env, variant, calls, model_calls):
    """A judge call made after a new default is saved sends the sentinel text and no seed text."""
    sentinel_defaults("eval_judge")
    experiment_id = aligned(api, env, variant)
    model_calls.clear()
    judge(api, experiment_id)
    judged = [c for c in model_calls if "tools" in c["kwargs"]]
    assert judged
    for c in judged:
        assert (
            "SENTINEL-eval_judge" in c["system"] and "SENTINEL-eval_judge" in c["user"]
        )
        assert not any(p in c["system"] + c["user"] for p in seed_phrases("eval_judge"))
