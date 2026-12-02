"""derive_status: how an experiment's end status follows from its row counts."""

import pytest

from app.experiments.run import derive_status

ZERO = {"pending": 0, "running": 0, "succeeded": 0, "failed": 0, "cancelled": 0}


@pytest.mark.parametrize(
    ("counts", "cancelled", "budget", "expected"),
    [
        ({"succeeded": 6}, False, False, "completed"),
        ({"succeeded": 5, "failed": 1}, False, False, "completed_with_failures"),
        ({"succeeded": 4, "failed": 1, "cancelled": 1}, True, False, "cancelled"),
        ({"succeeded": 2, "pending": 4}, False, True, "budget_stopped"),
        ({"succeeded": 2, "failed": 1, "pending": 3}, True, True, "cancelled"),
        ({"succeeded": 2, "pending": 4}, False, False, "failed"),
        (
            {"succeeded": 2, "failed": 1, "running": 1},
            False,
            False,
            "completed_with_failures",
        ),
    ],
)
def test_derive_status(counts, cancelled, budget, expected):
    """Cancel wins over budget and failures; a failure outranks open rows; open rows without cancel or budget mean failed."""
    assert derive_status({**ZERO, **counts}, cancelled, budget) == expected
