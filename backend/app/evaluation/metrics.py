from decimal import Decimal
from math import ceil
from statistics import mean, stdev

METRICS_VERSION = "1"
KS = (1, 3, 5)
LOW_N = 20


def percentile(values: list[int], q: float) -> int | None:
    """Nearest-rank percentile; None for no values (SQLite has no percentile)."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[ceil(q * len(ordered)) - 1]


def anchor_cover(anchor: dict, chunk: dict, min_overlap: float) -> str | None:
    """The match basis (bbox, section, element, page) by which the chunk covers the anchor, else None.

    The first applicable rule decides: a bbox that overlaps too little is not rescued by the page.
    """
    page = anchor.get("page")
    if anchor["document_sha256"] != chunk["document_sha256"] or (
        page is not None and page not in chunk["pages"]
    ):
        return None
    if b := anchor.get("bbox"):
        area = (b["x1"] - b["x0"]) * (b["y1"] - b["y0"])
        for box in chunk["bboxes"]:
            x0, y0, x1, y1 = box["bbox_pts"]
            inter = max(0, min(b["x1"], x1) - max(b["x0"], x0)) * max(
                0, min(b["y1"], y1) - max(b["y0"], y0)
            )
            if box["page"] == page and inter > 0 and inter / area >= min_overlap:
                return "bbox"
        return None
    if section := anchor.get("section"):
        want = " ".join(section.casefold().split())
        have = " > ".join(" ".join(p.casefold().split()) for p in chunk["section_path"])
        return "section" if have == want or have.startswith(want + " > ") else None
    if element := anchor.get("element"):
        return "element" if element["kind"] in (chunk["modalities"] or []) else None
    return "page"


def result_metrics(
    row: dict,
    case: dict,
    chunks: dict[str, dict | None],
    min_overlap: float,
    ks: tuple[int, ...],
) -> dict:
    """Deterministic per-result fields (spec section 3); `chunks` maps chunk id to the chunk or None when gone."""
    anchors = case["anchors"]
    valid = row["citations"]["valid"]
    out = {
        "anchors_total": len(anchors),
        "covered_at": {},
        "reciprocal_rank": None,
        "anchor_hits": [],
        "candidate_hits": [],
        "citations_total": len(valid) + len(row["citations"]["invalid"]),
        "citations_valid": len(valid),
        "citations_on_anchor": 0,
        "abstained": not row["selected_sources"]
        or row["citations"].get("refused", False),
        "unavailable_reason": None,
    }
    candidates = sorted(row["candidates"], key=lambda c: c["rank"])
    if any(chunks.get(c["chunk_id"]) is None for c in candidates):
        return out | {"unavailable_reason": "chunk_unavailable"}
    bases = [
        [anchor_cover(a, chunks[c["chunk_id"]], min_overlap) for a in anchors]
        for c in candidates
    ]
    out["candidate_hits"] = [
        {
            "rank": c["rank"],
            "chunk_id": c["chunk_id"],
            "covers": [i for i, b in enumerate(row_) if b],
        }
        for c, row_ in zip(candidates, bases, strict=True)
    ]
    first: dict[
        int, dict
    ] = {}  # anchor index -> the highest-ranked candidate covering it
    for c, hits in zip(candidates, bases, strict=True):
        for i, basis in enumerate(hits):
            if basis and i not in first:
                first[i] = {
                    "anchor_index": i,
                    "rank": c["rank"],
                    "chunk_id": c["chunk_id"],
                    "match_basis": basis,
                }
    out["anchor_hits"] = [first[i] for i in sorted(first)]
    out["covered_at"] = {
        str(k): sum(h["rank"] <= k for h in first.values()) for k in ks
    }
    if anchors:
        out["reciprocal_rank"] = (
            1 / min(h["rank"] for h in first.values()) if first else 0.0
        )
    covering = {h["chunk_id"] for h in out["candidate_hits"] if h["covers"]}
    out["citations_on_anchor"] = sum(
        s["source_id"] in valid and s["chunk_id"] in covering
        for s in row["selected_sources"]
    )
    return out


def metric(
    value, n: int, denominator: int, kind: str, reason: str | None = None, **flags
) -> dict:
    """The one metric object (spec 5.1); a missing value is null with a reason, never zero."""
    if value is None:
        reason = reason or "no_applicable_cases"
    return {
        "value": value,
        "n": n,
        "denominator": denominator,
        "kind": kind,
        "unavailable_reason": reason,
    } | {k: v for k, v in flags.items() if v is not None and v is not False}


def over_reps(
    parts: list[tuple], kind: str = "deterministic", reason: str | None = None, **flags
) -> dict:
    """Mean over the repetitions that have a value, with spread; `parts` is (value, n, denominator) each."""
    values = [v for v, _, _ in parts if v is not None]
    n, denominator = sum(p[1] for p in parts), sum(p[2] for p in parts)
    if not values:
        return metric(None, n, denominator, kind, reason, **flags)
    spread = (
        {"min": min(values), "max": max(values), "std": stdev(values)}
        if len(values) > 1
        else {"variability": "unavailable"}
    )
    return metric(mean(values), n, denominator, kind, **spread, **flags)


def total_cost(
    costs: list[str | None], kind: str, empty_reason: str | None = None
) -> dict:
    """Sum of cost_usd; unavailable when any is missing (never a partial sum presented as total). `empty_reason` names why there are no costs at all."""
    missing = sum(c is None for c in costs)
    if not costs or missing:
        return metric(
            None,
            len(costs),
            len(costs),
            kind,
            (empty_reason if not costs else None) or "rows_missing_cost",
            rows_missing_cost=missing,
        )
    return metric(float(sum(Decimal(c) for c in costs)), len(costs), len(costs), kind)


def aggregate_variant(rows: list[dict], ks: tuple[int, ...]) -> dict:
    """Spec 5.3 to 5.7 for one variant. Row: repetition, status, answerable, total_ms, usage, cost_usd, metrics, judge.

    Rows in, numbers out. `metrics` is a result_metrics dict (None unless succeeded); `judge` is None or
    {correctness, faithfulness: {score 0..2, source judge|human}, abstained, cost_usd}.
    """
    reps = [
        [r for r in rows if r["repetition"] == k]
        for k in sorted({r["repetition"] for r in rows})
    ]
    done = lambda rs: [r for r in rs if r["status"] == "succeeded"]
    counts = {
        "planned": len(rows),
        "succeeded": len(done(rows)),
        "failed": sum(r["status"] == "failed" for r in rows),
    }
    counts["not_run"] = counts["planned"] - counts["succeeded"] - counts["failed"]

    def answerable(
        rs,
    ):  # rows whose coverage is known, split from those whose chunks are gone
        rs = [r for r in done(rs) if r["answerable"] and r["metrics"]["anchors_total"]]
        return [
            r["metrics"] for r in rs if not r["metrics"]["unavailable_reason"]
        ], len(rs)

    gone = sum(answerable(rs)[1] - len(answerable(rs)[0]) for rs in reps)
    reason = "chunk_unavailable" if gone else None

    def coverage(value):
        parts = []
        for rs in reps:
            ms, _ = answerable(rs)
            parts.append((mean(value(m) for m in ms) if ms else None, len(ms), len(ms)))
        return over_reps(parts, reason=reason, n_unavailable=gone or None)

    def pooled(num, den, pick=done):
        parts = []
        for rs in reps:
            n, d = sum(map(num, pick(rs))), sum(map(den, pick(rs)))
            parts.append((n / d if d else None, len(pick(rs)), d))
        return over_reps(parts)

    def abstention(is_answerable, abstained, kind="deterministic", pick=done):
        parts = []
        for rs in reps:
            pop = [r for r in pick(rs) if r["answerable"] == is_answerable]
            parts.append(
                (
                    sum(map(abstained, pop)) / len(pop) if pop else None,
                    len(pop),
                    len(pop),
                )
            )
        return over_reps(parts, kind)

    answered = [r["total_ms"] for r in done(rows) if r["total_ms"] is not None]

    def latency(q):
        parts = [
            (percentile(t, q), len(t), len(t))
            for t in (
                [r["total_ms"] for r in done(rs) if r["total_ms"] is not None]
                for rs in reps
            )
        ]
        return over_reps(parts, low_n=len(answered) < LOW_N)

    ok = done(rows)
    used = [
        [u for u in (r["usage"].get("answer"), r["usage"].get("rewrite")) if u]
        for r in ok
    ]
    if any(r["usage"]["llm_calls"] > len(u) for r, u in zip(ok, used, strict=True)):
        tokens = {
            k: metric(None, len(ok), len(ok), "deterministic", "usage_missing")
            for k in ("prompt", "completion")
        }
    else:
        tokens = {
            name: metric(
                sum(u[key] for us in used for u in us) if ok else None,
                len(ok),
                len(ok),
                "deterministic",
                mean_per_row=sum(u[key] for us in used for u in us) / len(ok)
                if ok
                else None,
            )
            for name, key in (
                ("prompt", "input_tokens"),
                ("completion", "output_tokens"),
            )
        }

    def judged(field, share=False):
        pop = [
            r for rs in reps for r in done(rs) if r["judge"] and r["judge"].get(field)
        ]
        if not pop:
            return metric(None, 0, len(ok), "judge", "judge_not_run" if ok else None)
        parts = []
        for rs in reps:
            scores = [
                r["judge"][field]["score"]
                for r in done(rs)
                if r["judge"] and r["judge"].get(field)
            ]
            parts.append(
                (
                    mean(s == 2 if share else s / 2 for s in scores)
                    if scores
                    else None,
                    len(scores),
                    len(scores),
                )
            )
        human = sum(r["judge"][field]["source"] == "human" for r in pop)
        return over_reps(
            parts,
            "human" if human == len(pop) else "judge",
            human_overridden=human or None,
            partial=len(pop) < len(ok),
        )

    judge = {}
    for field in ("correctness", "faithfulness"):
        judge[field] = judged(field)
        judge[f"{field}_full"] = judged(field, share=True)
    for name, flag in (("correct_abstention", False), ("false_abstention", True)):
        judge[name] = abstention(
            flag,
            lambda r: r["judge"]["abstained"],
            "judge",
            lambda rs: [r for r in done(rs) if r["judge"]],
        )
        if not any(r["judge"] for r in ok):
            judge[name] = metric(None, 0, 0, "judge", "judge_not_run" if ok else None)

    return {
        "counts": counts,
        "recall_at_k": {
            str(k): coverage(
                lambda m, k=k: m["covered_at"][str(k)] / m["anchors_total"]
            )
            for k in ks
        },
        "mrr": coverage(lambda m: m["reciprocal_rank"]),
        "citation_validity": pooled(
            lambda r: r["metrics"]["citations_valid"],
            lambda r: r["metrics"]["citations_total"],
        ),
        "evidence_accuracy": over_reps(
            [
                (
                    sum(m["citations_on_anchor"] for m in ms) / v
                    if (v := sum(m["citations_valid"] for m in ms))
                    else None,
                    len(ms),
                    v,
                )
                for ms in (answerable(rs)[0] for rs in reps)
            ],
            reason=reason,
            n_unavailable=gone or None,
        ),
        "correct_abstention": abstention(False, lambda r: r["metrics"]["abstained"]),
        "false_abstention": abstention(True, lambda r: r["metrics"]["abstained"]),
        "latency_p50": latency(0.5),
        "latency_p95": latency(0.95),
        "tokens": tokens,
        "cost": {
            "query": total_cost(
                [r["cost_usd"] for r in ok],
                "deterministic",
                "no_applicable_cases" if not ok else None,
            ),
            "judge": total_cost(
                [r["judge"]["cost_usd"] for r in ok if r["judge"]],
                "judge",
                "judge_not_run" if ok else None,
            ),
        },
        "failure_rate": over_reps(
            [
                (f / (f + s) if f + s else None, f + s, f + s)
                for rs in reps
                for f, s in [(sum(r["status"] == "failed" for r in rs), len(done(rs)))]
            ],
            not_run=counts["not_run"] or None,
        ),
        "judge": judge,
    }
