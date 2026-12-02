"""Experiment plan, create and read routes over a migrated file DB: validation, freeze, idempotency, lists."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DatabaseError

from app.canonical import canonical_hash
from app.config import get_settings
from app.db import session_scope, write_with_retry
from app.main import app
from app.models import (
    ConfigVersion,
    EvaluationResult,
    EvaluationRun,
    Experiment,
    ExperimentVariant,
    IndexVariant,
    PromptVersion,
    RunSnapshot,
)
from app.pipeline_config import save_version
from app.prompts import create_prompt, get_default_version_id
from app.snapshots import create_snapshot

URL = "/api/v1/experiments"
DATASETS = "/api/v1/evaluation-datasets"
SHA = "a" * 64
TEMPLATE = (Path(__file__).parents[1] / "fixtures" / "experiment_body.json").read_text()


def case(case_id: str, **fields) -> dict:
    return {
        "case_id": case_id,
        "question": f"Question {case_id}?",
        "expected_answer": "An answer.",
        "answer_criteria": [],
        "evidence_anchors": [{"document_sha256": SHA, "page": 1}],
        "modality": "text",
        "category": "facts",
        "difficulty": "easy",
        "answerable": True,
        **fields,
    }


@pytest.fixture
def api(env, sent):
    return TestClient(app)


@pytest.fixture
def dataset(api) -> dict:
    """A dataset of two root cases and one follow-up; returns its id and first version id."""
    r = api.post(
        DATASETS,
        json={
            "name": "Paper",
            "source_manifest": [{"document_sha256": SHA, "filename": "paper.pdf"}],
            "rubric": {},
            "cases": [case("c1"), case("c2"), case("c3", parent_case_id="c1")],
        },
    )
    assert r.status_code == 201, r.text
    return {"id": r.json()["dataset"]["id"], "version": r.json()["version"]["id"]}


def add_variant(env, variant_id="iv1", checksums=(SHA,)) -> str:
    """A ready index variant over a real ingestion snapshot, holding the given document checksums."""

    def insert(s):
        snapshot = create_snapshot(
            s, kind="ingestion", config_version_id=env, document_version_id="v0"
        )
        s.add(
            IndexVariant(
                id=variant_id,
                knowledge_base_id="kb",
                index_variant_key=variant_id,
                revision=int(variant_id[2:]),
                ingestion_snapshot_id=snapshot.id,
                source_manifest=[
                    {
                        "document_id": c,
                        "document_version_id": c,
                        "checksum": c,
                        "filename": f"{c[:3]}.pdf",
                        "run_id": "r",
                    }
                    for c in checksums
                ],
                source_manifest_hash=canonical_hash(sorted(checksums)),
                collection_name=f"idx_{variant_id}",
                status="ready",
                embedding_model="m",
                embedding_dimensions=8,
                distance_metric="cosine",
                embedding_params={},
                created_at=datetime.now(UTC),
            )
        )
        return variant_id

    return write_with_retry(insert)


@pytest.fixture
def ids(env, dataset) -> dict:
    """Everything the body template needs: one ready variant, default prompts, a second answer prompt."""
    add_variant(env)

    def lookup(s):
        other = create_prompt(
            s, purpose="answer", name="Other", description=None, template=None
        )
        return {
            "DATASET_VERSION_ID": dataset["version"],
            "INDEX_VARIANT_ID": "iv1",
            "CONFIG_VERSION_ID": env,
            "QUERY_REWRITE_PROMPT_VERSION_ID": get_default_version_id(
                s, "query_rewrite"
            ),
            "ANSWER_PROMPT_VERSION_ID": get_default_version_id(s, "answer"),
            "JUDGE_PROMPT_VERSION_ID": get_default_version_id(s, "eval_judge"),
            "OTHER_ANSWER_PROMPT_VERSION_ID": s.scalar(
                select(PromptVersion.id).where(PromptVersion.prompt_id == other.id)
            ),
        }

    return write_with_retry(lookup)


def body(ids: dict, **changes) -> dict:
    """The fixture template with its markers filled, then top-level or matrix fields replaced."""
    text_ = TEMPLATE
    for key, value in ids.items():
        text_ = text_.replace("{{" + key + "}}", value)
    return {**json.loads(text_), **changes}


def error(r) -> tuple[int, str]:
    return r.status_code, r.json()["error"]["code"]


def count(model) -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(model))


def priced(env: str) -> str:
    """A config version that prices the chat models and turns query rewriting on."""

    def save(s):
        v = s.get(ConfigVersion, env)
        e = v.effective
        models = {
            m: {"input_per_1m": 2.0, "output_per_1m": 8.0}
            for m in (
                e["generation"]["model"],
                e["retrieval"]["rewrite_model"],
                e["evaluation"]["judge_model"],
            )
        }
        return save_version(
            s, v.profile_id, effective={**e, "retrieval": {**e["retrieval"], "rewrite_enabled": True},
                       "pricing": {**e["pricing"], "models": models}},
            note=None, parent_revision=v.revision,
        )[0].id  # fmt: skip

    return write_with_retry(save)


def test_preview_has_denominators_and_no_rows(api, ids):
    """Dry run: planned_results = V x R x C, LLM calls count the rewrites, cost is null without prices, and nothing is stored."""
    r = api.post(f"{URL}?dry_run=true", json=body(ids))
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["planned_results"], out["cases"], len(out["variants"])) == (
        12,
        3,
        3 - 1,
    )
    assert out["judge_calls_planned"] == 12 and out["errors"] == []
    assert out["planned_llm_calls"] == 12  # rewriting is off by default
    assert (
        out["estimated_cost_usd"] is None
        and out["cost_unavailable_reason"] == "pricing_unavailable"
    )
    assert [count(m) for m in (Experiment, ExperimentVariant)] == [0, 0]


def test_preview_cost_is_an_estimate_when_prices_exist(api, ids, env):
    """With prices the estimate is a number and the plan is unchanged."""
    ids = {**ids, "CONFIG_VERSION_ID": priced(env)}
    out = api.post(f"{URL}?dry_run=true", json=body(ids)).json()
    assert out["estimated_cost_usd"] > 0 and out["cost_unavailable_reason"] is None
    assert (
        out["planned_llm_calls"] == 12 + 2 * 2 * 1
    )  # 2 variants x 2 repetitions x 1 follow-up


def test_experiment_create_validation(api, ids, env, dataset):
    """Every 422 code of the plan: mismatch, foreign document, not ready, purpose, caps, duplicate, pricing, empty."""
    base = body(ids)["matrix"]["base"]

    def post(**changes):
        return error(api.post(URL, json=body(ids, **changes)))

    add_variant(env, "iv2", checksums=("b" * 64,))
    explicit = lambda *variants: {"mode": "explicit", "variants": list(variants)}
    assert post(matrix=explicit(base, {**base, "index_variant_id": "iv2"})) == (
        422,
        "source_manifest_mismatch",
    )
    add_variant(env, "iv3", checksums=("c" * 64,))
    assert post(matrix=explicit({**base, "index_variant_id": "iv3"})) == (
        422,
        "dataset_document_not_in_manifest",
    )
    with session_scope(write=True) as s:
        s.get(IndexVariant, "iv2").status = "purged"
    assert post(matrix=explicit({**base, "index_variant_id": "iv2"})) == (
        422,
        "variant_not_ready",
    )
    assert post(
        judge={
            "prompt_version_id": ids["ANSWER_PROMPT_VERSION_ID"],
            "config_version_id": env,
        }
    ) == (422, "prompt_purpose_mismatch")
    assert post(matrix=explicit()) == (422, "empty_matrix")
    assert post(matrix=explicit(base, base)) == (422, "duplicate_variant")
    wide = {
        "mode": "one_factor",
        "base": base,
        "factors": {"answer_prompt_version_id": [f"p{i}" for i in range(13)]},
    }
    assert post(matrix=wide) == (422, "too_many_variants")
    assert post(cost_ceiling_usd=1.0) == (422, "pricing_unavailable")
    assert post(repetitions=6)[0] == 422
    assert post(case_concurrency=get_settings().experiment_max_concurrency + 1) == (
        422,
        "validation_error",
    )
    assert post(dataset_version_id="nope") == (404, "not_found")
    assert count(Experiment) == 0


def test_too_many_results(api, ids, monkeypatch):
    """V x R x C above EXPERIMENT_MAX_RESULT_ROWS is refused before any variant lookup."""
    monkeypatch.setenv("EXPERIMENT_MAX_RESULT_ROWS", "5")
    get_settings.cache_clear()
    assert error(api.post(URL, json=body(ids))) == (422, "too_many_results")


def test_create_idempotent(api, ids):
    """The same key twice is one experiment (201 then 200, same id); the same key with another body is 409."""
    first = api.post(URL, json=body(ids), headers={"Idempotency-Key": "k1"})
    second = api.post(URL, json=body(ids), headers={"Idempotency-Key": "k1"})
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json()["id"] == second.json()["id"] and count(Experiment) == 1
    other = api.post(
        URL, json=body(ids, name="Another"), headers={"Idempotency-Key": "k1"}
    )
    assert error(other) == (409, "idempotency_key_conflict")
    api.post(URL, json=body(ids))
    api.post(URL, json=body(ids))
    assert count(Experiment) == 3  # no key: no dedupe


def test_idempotent_replay_survives_a_purged_variant(api, ids):
    """A replay of a seen key returns the stored experiment even when its variant is no longer ready."""
    first = api.post(URL, json=body(ids), headers={"Idempotency-Key": "k2"})
    write_with_retry(
        lambda s: s.get(IndexVariant, "iv1").__setattr__("status", "purged")
    )
    again = api.post(URL, json=body(ids), headers={"Idempotency-Key": "k2"})
    assert (again.status_code, again.json()["id"]) == (200, first.json()["id"])


def test_created_detail_shape(api, ids):
    """Create returns the draft with its manifest, variants with zero counts, planned total and budget block."""
    r = api.post(URL, json=body(ids))
    assert r.status_code == 201
    got = r.json()
    assert (got["status"], got["planned"], got["cost_so_far"]) == ("draft", 12, 0.0)
    assert got["counts"] == dict.fromkeys(
        ("pending", "running", "succeeded", "failed", "cancelled"), 0
    )
    assert [v["label"] for v in got["variants"]] == ["v1", "v2"] and got[
        "failed_results"
    ] == []
    assert got["budget"] == {
        "max_llm_calls": 500,
        "llm_calls": 0,
        "cost_ceiling_usd": None,
    }
    assert got["manifest_hash"] == canonical_hash(got["manifest"])
    assert got["manifest"]["variants"][1]["factors"] == {
        "answer_prompt_version_id": ids["OTHER_ANSWER_PROMPT_VERSION_ID"]
    }
    assert api.get(f"{URL}/{got['id']}").json()["manifest_hash"] == got["manifest_hash"]
    assert api.get(f"{URL}/nope").status_code == 404


def test_prompt_edit_after_create(api, ids, env, dataset):
    """Cloning a prompt, a new config revision and a new dataset version change neither the manifest hash nor the variant snapshots, and the manifest prompt hashes equal the stored snapshots'."""
    got = api.post(URL, json=body(ids)).json()

    def edit(s):
        create_prompt(s, purpose="answer", name="Clone", description=None, template=None,
                      source_version=s.get(PromptVersion, ids["ANSWER_PROMPT_VERSION_ID"]))  # fmt: skip
        v = s.get(ConfigVersion, env)
        e = v.effective
        save_version(s, v.profile_id, effective={**e, "generation": {**e["generation"], "max_output_tokens": 77}},
                     note=None, parent_revision=v.revision)  # fmt: skip

    write_with_retry(edit)
    again = api.get(f"{URL}/{got['id']}").json()
    assert (
        again["manifest_hash"] == got["manifest_hash"]
        and again["manifest"] == got["manifest"]
    )
    assert [v["generation_snapshot_id"] for v in again["variants"]] == [
        v["generation_snapshot_id"] for v in got["variants"]
    ]
    with session_scope() as s:
        for v in got["manifest"]["variants"]:
            stored = s.get(
                RunSnapshot,
                v["generation"]["snapshot_id"],
            )
            assert (
                stored.canonical["prompts"]["answer"]["hash"]
                == v["generation"]["answer_prompt"]["hash"]
            )
            assert stored.hash == v["generation"]["hash"]
    with (
        pytest.raises(DatabaseError, match="immutable"),
        session_scope(write=True) as s,
    ):
        s.execute(
            text("UPDATE experiments SET manifest = '{}' WHERE id = :i"),
            {"i": got["id"]},
        )


def test_new_dataset_version_does_not_change_experiment(api, ids, dataset):
    """Saving version 2 of the dataset leaves the experiment on version 1 with its case list."""
    got = api.post(URL, json=body(ids)).json()
    r = api.post(
        f"{DATASETS}/{dataset['id']}/versions",
        json={
            "source_manifest": [{"document_sha256": SHA, "filename": "paper.pdf"}],
            "rubric": {},
            "note": "",
            "parent_version_id": dataset["version"],
            "cases": [case("c9")],
        },
    )
    assert r.status_code == 201, r.text
    again = api.get(f"{URL}/{got['id']}").json()
    assert again["dataset_version_id"] == dataset["version"]
    assert [c["case_id"] for c in again["manifest"]["dataset"]["cases"]] == [
        "c1",
        "c2",
        "c3",
    ]


def test_manifest_has_no_secret(api, ids, monkeypatch):
    """A planted API key appears neither in the manifest nor in any stored snapshot."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-planted-secret-123")
    get_settings.cache_clear()
    got = api.post(URL, json=body(ids)).json()
    assert "planted-secret" not in json.dumps(got["manifest"])
    with session_scope() as s:
        assert "planted-secret" not in "".join(
            s.scalars(text("SELECT canonical FROM run_snapshots"))
        )


def test_one_variant_experiment_allowed(api, ids):
    """A single explicit variant is a valid experiment."""
    base = body(ids)["matrix"]["base"]
    r = api.post(
        URL,
        json=body(
            ids, matrix={"mode": "explicit", "variants": [{**base, "label": "only"}]}
        ),
    )
    assert r.status_code == 201 and [v["label"] for v in r.json()["variants"]] == [
        "only"
    ]


def test_include_followups_false_lists_omitted_cases_in_manifest(api, ids):
    """Dropping follow-ups lists them in the manifest and shrinks the denominator."""
    got = api.post(URL, json=body(ids, include_followups=False)).json()
    assert (
        got["manifest"]["dataset"]["omitted_followups"] == ["c3"]
        and got["planned"] == 8
    )


def test_list_filters_and_results_route(api, ids, dataset):
    """The list pages and filters by status and dataset version; the results route filters, pages and returns full rows in plan order."""
    a = api.post(URL, json=body(ids)).json()
    b = api.post(URL, json=body(ids, name="Second")).json()
    with session_scope(write=True) as s:
        s.get(Experiment, b["id"]).status = "cancelled"
    listed = api.get(URL, params={"limit": 1}).json()
    assert (listed["total"], len(listed["items"]), listed["items"][0]["planned"]) == (
        2,
        1,
        12,
    )
    assert [
        e["id"] for e in api.get(URL, params={"status": "cancelled"}).json()["items"]
    ] == [b["id"]]
    assert api.get(URL, params={"dataset_version_id": "x"}).json()["total"] == 0
    assert api.get(URL, params={"status": "bogus"}).status_code == 422

    def seed(s):
        variants = s.scalars(
            select(ExperimentVariant)
            .where(ExperimentVariant.experiment_id == a["id"])
            .order_by(ExperimentVariant.position)
        ).all()
        run = EvaluationRun(
            experiment_id=a["id"], experiment_variant_id=variants[0].id, repetition=1
        )
        s.add(run)
        s.flush()
        for case_id, status in (("c3", "failed"), ("c1", "succeeded")):
            s.add(EvaluationResult(evaluation_run_id=run.id, experiment_id=a["id"], experiment_variant_id=variants[0].id,
                                   repetition=1, case_id=case_id, status=status, error_code="x" if status == "failed" else None,
                                   cost_usd=None, attempt=1))  # fmt: skip
        return variants[0].id

    first = write_with_retry(seed)
    rows = api.get(f"{URL}/{a['id']}/results").json()
    assert (
        [r["case_id"] for r in rows["items"]] == ["c1", "c3"]
        and rows["total"] == 2
        and "answer" in rows["items"][0]
    )
    assert (
        api.get(f"{URL}/{a['id']}/results", params={"status": "failed"}).json()["total"]
        == 1
    )
    assert (
        api.get(
            f"{URL}/{a['id']}/results", params={"variant_id": first, "case_id": "c1"}
        ).json()["total"]
        == 1
    )
    assert (
        len(
            api.get(
                f"{URL}/{a['id']}/results", params={"limit": 1, "offset": 1}
            ).json()["items"]
        )
        == 1
    )
    detail = api.get(f"{URL}/{a['id']}").json()
    assert (
        detail["counts"]["succeeded"] == 1
        and detail["variants"][0]["counts"]["failed"] == 1
    )
    assert detail["cost_so_far"] is None  # a succeeded row without a cost
    assert [(f["case_id"], f["error_code"]) for f in detail["failed_results"]] == [
        ("c3", "x")
    ]
    assert api.get(f"{URL}/nope/results").status_code == 404
