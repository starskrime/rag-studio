from app.evaluation.metrics import metric
from app.evaluation.reports import flat_metrics, metric_text, safe_cell


def test_safe_cell_prefixes_formula_starts():
    """A cell that starts like a spreadsheet formula is neutralised; plain text and None are not."""
    for bad in ("=1+1", "+1", "-1", "@x", "\tx", "\rx"):
        assert safe_cell(bad) == "'" + bad
    assert safe_cell("ok") == "ok" and safe_cell(None) == "" and safe_cell(0.5) == 0.5


def test_unavailable_metric_renders_reason_never_zero():
    """An unavailable metric reads `unavailable (reason)`; a value prints as is."""
    assert metric_text(metric(None, 0, 0, "judge", "judge_not_run")) == (
        "unavailable (judge_not_run)"
    )
    assert metric_text(metric(0.5, 2, 4, "deterministic")) == "0.5"


def test_flat_metrics_finds_nested_metric_objects():
    """Metric objects are found under dotted paths however deep they sit."""
    m = metric(1.0, 1, 1, "deterministic")
    assert flat_metrics({"a": {"1": m}, "b": m, "counts": {"x": 1}}) == {
        "a.1": m,
        "b": m,
    }
