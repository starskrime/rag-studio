from app.evaluation.metrics import percentile


def test_percentile_nearest_rank():
    """Nearest-rank over 1..100 gives p50 = 50 and p95 = 95."""
    values = list(range(100, 0, -1))
    assert percentile(values, 0.5) == 50 and percentile(values, 0.95) == 95


def test_percentile_of_no_values_is_none_not_zero():
    """A stage with no samples reports null, never 0."""
    assert percentile([], 0.5) is None
