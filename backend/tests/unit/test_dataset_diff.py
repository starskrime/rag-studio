from app.evaluation.datasets import diff_versions


def row(case_id: str, position: int, **fields) -> dict:
    return {
        "case_id": case_id,
        "position": position,
        "question": f"q {case_id}",
        "answerable": True,
    } | fields


def test_diff_matches_hand_made_expectation() -> None:
    """Added, removed, changed field names and unchanged count are keyed by case_id."""
    a = [row("c1", 0), row("c2", 1), row("c3", 2), row("c4", 3)]
    b = [
        row("c1", 0),
        row("c2", 1, question="edited", answerable=False),
        row("c4", 2),
        row("c5", 3),
    ]
    assert diff_versions(a, b) == {
        "added": ["c5"],
        "removed": ["c3"],
        "changed": [
            {
                "case_id": "c2",
                "fields": {
                    "question": {"before": "q c2", "after": "edited"},
                    "answerable": {"before": True, "after": False},
                },
            },
            {"case_id": "c4", "fields": {"position": {"before": 3, "after": 2}}},
        ],
        "unchanged_count": 1,
    }


def test_added_and_removed_are_ordered_by_position() -> None:
    """Added and removed ids follow the position order of their own version."""
    a = [row("z", 0), row("y", 1)]
    b = [row("n", 0), row("m", 1)]
    diff = diff_versions(a, b)
    assert diff["added"] == ["n", "m"] and diff["removed"] == ["z", "y"]
