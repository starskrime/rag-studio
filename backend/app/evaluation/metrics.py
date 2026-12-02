from math import ceil


def percentile(values: list[int], q: float) -> int | None:
    """Nearest-rank percentile; None for no values (SQLite has no percentile)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[ceil(q * len(ordered)) - 1]
