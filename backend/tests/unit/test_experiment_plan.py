"""Matrix expansion: explicit, one-factor and Cartesian order, the variant cap, and the 422 codes."""

import pytest
from pydantic import TypeAdapter, ValidationError

from app.errors import ApiError
from app.experiments.plan import FIELDS, Explicit, Generated, Matrix, expand

BASE = {
    "index_variant_id": "iv",
    "retrieval_config_version_id": "rc",
    "query_rewrite_prompt_version_id": None,
    "answer_prompt_version_id": "a0",
    "generation_config_version_id": "gc",
}


def matrix(mode: str, **extra) -> Explicit | Generated:
    return TypeAdapter(Matrix).validate_python({"mode": mode, **extra})


def code(mode: str, **extra) -> str:
    with pytest.raises(ApiError) as caught:
        expand(matrix(mode, **extra))
    return caught.value.code


def test_one_factor_is_base_first_and_only_the_factor_differs():
    """One-factor yields the base then one variant per value, all other fields equal to the base."""
    out = expand(
        matrix(
            "one_factor", base=BASE, factors={"answer_prompt_version_id": ["a1", "a2"]}
        )
    )
    assert [v["answer_prompt_version_id"] for v in out] == ["a0", "a1", "a2"]
    assert [v["label"] for v in out] == ["v1", "v2", "v3"]
    assert out[0]["factors"] == {} and out[2]["factors"] == {
        "answer_prompt_version_id": "a2"
    }
    assert all(
        {f: v[f] for f in FIELDS if f != "answer_prompt_version_id"}
        == {f: BASE[f] for f in FIELDS if f != "answer_prompt_version_id"}
        for v in out
    )


def test_one_factor_value_equal_to_base_is_a_duplicate():
    """Listing the base's own value again is refused, not silently dropped."""
    assert (
        code("one_factor", base=BASE, factors={"answer_prompt_version_id": ["a0"]})
        == "duplicate_variant"
    )


def test_cartesian_3x3_is_nine_in_a_deterministic_sorted_factor_order():
    """3 x 3 gives 9 variants; factors are walked in sorted field order, values as listed; two runs agree."""
    body = {
        "base": BASE,
        "factors": {
            "retrieval_config_version_id": ["r1", "r2", "r3"],
            "answer_prompt_version_id": ["a1", "a2", "a3"],
        },
    }
    first, second = (
        expand(matrix("cartesian", **body)),
        expand(matrix("cartesian", **body)),
    )
    assert first == second and len(first) == 9
    assert [
        (v["answer_prompt_version_id"], v["retrieval_config_version_id"])
        for v in first[:4]
    ] == [("a1", "r1"), ("a1", "r2"), ("a1", "r3"), ("a2", "r1")]


def test_caps_and_empties():
    """More than EXPERIMENT_MAX_VARIANTS is too_many_variants, an empty factor list is empty_matrix."""
    many = [f"a{i}" for i in range(13)]
    assert (
        code("one_factor", base=BASE, factors={"answer_prompt_version_id": many})
        == "too_many_variants"
    )
    assert (
        code(
            "cartesian",
            base=BASE,
            factors={
                "answer_prompt_version_id": many[:4],
                "generation_config_version_id": many[:4],
            },
        )
        == "too_many_variants"
    )
    assert (
        code("cartesian", base=BASE, factors={"answer_prompt_version_id": []})
        == "empty_matrix"
    )
    assert code("explicit", variants=[]) == "empty_matrix"


def test_explicit_keeps_order_and_rejects_duplicate_fields_or_labels():
    """Explicit variants keep the user's labels and order; the same fields or the same label twice is refused."""
    one, two = (
        {**BASE, "label": "x"},
        {**BASE, "answer_prompt_version_id": "a1", "label": "y"},
    )
    assert [v["label"] for v in expand(matrix("explicit", variants=[two, one]))] == [
        "y",
        "x",
    ]
    assert (
        code("explicit", variants=[one, {**BASE, "label": "z"}]) == "duplicate_variant"
    )
    assert (
        code("explicit", variants=[one, {**two, "label": "x"}]) == "duplicate_variant"
    )


@pytest.mark.parametrize(
    "factors",
    [
        {},
        {"answer_prompt_version_id": ["a1"], "generation_config_version_id": ["g1"]},
        {"label": ["x"]},
    ],
)
def test_one_factor_shape_is_validated(factors):
    """one_factor needs exactly one known factor; unknown fields are a validation error."""
    with pytest.raises(ValidationError):
        matrix("one_factor", base=BASE, factors=factors)
