"""classify_chunk: modalities, summarization flag and triggers from plain data, no model call."""

from app.ingestion.chunk import classify_chunk


def element(
    eid, text=False, image=False, table=False, formula=False, uncertain=False, assets=()
):
    return {
        "element_id": eid,
        "modality": {
            "text": text,
            "image": image,
            "table": table,
            "formula": formula,
        },
        "uncertain": uncertain,
        "asset_ids": list(assets),
    }


def classify(elements, assets=(), skipped=False):
    by_id = {e["element_id"]: e for e in elements}
    return classify_chunk(list(by_id), list(assets), skipped, by_id)


def test_plain_text_needs_no_summary():
    """Invariant 7: a text-only chunk is ["text"] and does not require summarization."""
    mods, required, info = classify([element("e1", text=True)])
    assert (mods, required, info["triggers"], info["uncertain"]) == (
        ["text"],
        False,
        [],
        False,
    )


def test_text_chunk_containing_a_formula_element_requires_summary():
    """AC6 regression: a text chunk with a formula element is text plus formula and names the element."""
    mods, required, info = classify(
        [element("e1", text=True), element("e2", text=True, formula=True)]
    )
    assert (mods, required) == (["text", "formula"], True)
    assert info["triggers"] == [{"element_id": "e2", "modality": "formula"}]


def test_table_chunk_triggered_by_its_image_asset():
    """A table chunk is ["table"] and the table_image asset is recorded as a trigger."""
    mods, required, info = classify(
        [element("t1", table=True)], [{"artifact_id": "a1", "kind": "table_image"}]
    )
    assert (mods, required) == (["table"], True)
    assert {"artifact_id": "a1", "modality": "table"} in info["triggers"]


def test_standalone_image_and_attached_figure():
    """A standalone image is ["image"]; a figure attached to text adds image after text."""
    assert classify(
        [element("i1", image=True, assets=["a"])],
        [{"artifact_id": "a", "kind": "image"}],
    )[:2] == (["image"], True)
    assert classify(
        [element("e1", text=True)], [{"artifact_id": "a", "kind": "image"}]
    )[0] == ["text", "image"]


def test_formula_crop_asset_triggers_formula():
    """A formula_crop asset alone makes the chunk a formula chunk."""
    mods, required, info = classify(
        [element("f1", formula=True)], [{"artifact_id": "c", "kind": "formula_crop"}]
    )
    assert (mods, required) == (["formula"], True)
    assert {"artifact_id": "c", "modality": "formula"} in info["triggers"]


def test_skipped_chunk_has_no_modalities():
    """AC7: a skipped chunk gets no modalities and no summarization."""
    mods, required, info = classify([element("e1")], skipped=True)
    assert (mods, required, info["triggers"]) == ([], False, [])


def test_uncertain_from_element_and_from_image_without_asset():
    """uncertain is set by a T08-uncertain element or by an image element with no asset."""
    assert classify([element("e1", text=True, uncertain=True)])[2]["uncertain"]
    assert classify([element("i1", image=True)])[2]["uncertain"]
    assert not classify([element("i1", image=True, assets=["a"])])[2]["uncertain"]
    assert not classify([element("e1", text=True)])[2]["uncertain"]
