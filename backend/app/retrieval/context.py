"""Pure evidence logic: history bounding, candidate selection under budgets, wrapper and content blocks."""

import html
import re

from pydantic import BaseModel, Field

from app.ai import image_block
from app.prompts import ENCODING_NAME, encoding_for
from app.storage import safe_path


class AssetRef(BaseModel):
    asset_id: str
    kind: str
    page: int | None = None
    bbox_pts: list[float] | None = None
    url: str
    path: str = Field(exclude=True)
    mime: str = Field(exclude=True)
    available: bool = True


class EvidenceItem(BaseModel):
    """One source: also the API source descriptor."""

    source_id: str
    chunk_id: str
    rank: int
    distance: float
    document: dict  # {id, filename, version_id}
    section_path: list[str]
    pages: list[int]
    text: str
    table_html: str | None
    content_hash: str
    text_tokens_estimated: int
    assets: list[AssetRef]
    images_dropped: list[dict] = []  # {asset_id, reason}
    shared_asset_refs: list[dict] = []  # {asset_id, source_id}
    sent_text: str = ""


class Selection(BaseModel):
    candidates: list[dict]  # every Chroma candidate with selected and dropped_reason
    items: list[EvidenceItem]
    budgets: dict
    counts: dict


def bound_history(history: list[dict], turns: int, max_tokens: int) -> list[dict]:
    """Keep the last `turns` turns (2 messages each), then drop the oldest until the estimate fits."""
    kept = history[max(len(history) - 2 * turns, 0) :]
    encoding = encoding_for(ENCODING_NAME)
    sizes = [len(encoding.encode(m["content"])) for m in kept]
    while kept and sum(sizes) > max_tokens:
        kept, sizes = kept[1:], sizes[1:]
    return kept


def neutralize_wrapper_tags(text: str) -> str:
    """Turn `<evidence` / `</evidence` (and the judge's `<candidate_answer`) in content into `&lt;...` so it cannot close or forge a wrapper; all else is verbatim."""
    return re.sub(
        r"<(/?(?:evidence|candidate_answer))", r"&lt;\1", text, flags=re.IGNORECASE
    )


def wrap_evidence(item: EvidenceItem) -> str:
    """The code-enforced wrapper; attribute values are HTML-escaped, content only has wrapper tags neutralized."""
    attrs = {
        "id": item.source_id,
        "document": item.document["filename"],
        "pages": ",".join(map(str, item.pages)),
        "section": " > ".join(item.section_path),
    }
    head = " ".join(f'{k}="{html.escape(v, quote=True)}"' for k, v in attrs.items())
    body = [neutralize_wrapper_tags(item.text)]
    if item.table_html:
        body.append(neutralize_wrapper_tags(item.table_html))
    if item.images_dropped:
        reasons = ", ".join(sorted({d["reason"] for d in item.images_dropped}))
        body.append(f"[{len(item.images_dropped)} image(s) omitted: {reasons}]")
    return "\n".join([f"<evidence {head}>", *body, "</evidence>"])


def select_evidence(
    candidates: list[dict],
    chunks: dict[str, dict],
    *,
    token_budget: int,
    max_images: int,
) -> Selection:
    """Walk candidates in rank order (never reordering) and keep what fits the budgets.

    A candidate is `{rank, chunk_id, distance, dropped_reason}`; `chunks` maps chunk_id to
    `{original_text, table_html, content_hash, document, section_path, pages, assets}`.
    Rules: already-dropped candidates are skipped; a repeated content_hash is dropped as
    `duplicate_content` (the better rank wins); a chunk that would pass the token budget is
    dropped as `token_budget` while later chunks may still fit; an asset already shown by a
    better source is referenced, not repeated; images beyond the budget are dropped, the text stays.
    """
    encoding = encoding_for(ENCODING_NAME)
    out = [{**c, "selected": False} for c in candidates]
    items: list[EvidenceItem] = []
    hashes: set[str] = set()
    shown: dict[str, str] = {}  # asset_id -> source_id that carries it
    tokens_used = images_used = after_dedupe = 0
    for cand in out:
        if cand.get("dropped_reason"):
            continue
        chunk = chunks[cand["chunk_id"]]
        if chunk["content_hash"] in hashes:
            cand["dropped_reason"] = "duplicate_content"
            continue
        after_dedupe += 1
        tokens = len(
            encoding.encode(
                neutralize_wrapper_tags(
                    chunk["original_text"] + (chunk["table_html"] or "")
                )
            )
        )
        if tokens_used + tokens > token_budget:
            cand["dropped_reason"] = "token_budget"
            continue
        source_id = f"S{len(items) + 1}"
        kept, dropped, shared = [], [], []
        for raw in chunk["assets"]:
            asset = AssetRef(**raw)
            if asset.asset_id in shown:
                shared.append(
                    {"asset_id": asset.asset_id, "source_id": shown[asset.asset_id]}
                )
            elif not asset.available:
                dropped.append(
                    {"asset_id": asset.asset_id, "reason": "asset_unavailable"}
                )
            elif images_used >= max_images:
                dropped.append({"asset_id": asset.asset_id, "reason": "image_budget"})
            else:
                images_used += 1
                shown[asset.asset_id] = source_id
                kept.append(asset)
        item = EvidenceItem(
            source_id=source_id,
            chunk_id=cand["chunk_id"],
            rank=cand["rank"],
            distance=cand["distance"],
            document=chunk["document"],
            section_path=chunk["section_path"],
            pages=chunk["pages"],
            text=chunk["original_text"],
            table_html=chunk["table_html"],
            content_hash=chunk["content_hash"],
            text_tokens_estimated=tokens,
            assets=kept,
            images_dropped=dropped,
            shared_asset_refs=shared,
        )
        item.sent_text = wrap_evidence(item)
        items.append(item)
        hashes.add(item.content_hash)
        tokens_used += tokens
        cand["selected"] = True
    return Selection(
        candidates=out,
        items=items,
        budgets={
            "tokens": {"used": tokens_used, "limit": token_budget, "estimated": True},
            "images": {"used": images_used, "limit": max_images},
        },
        counts={
            "candidates": len(out),
            "after_threshold": sum(
                c.get("dropped_reason") != "above_distance_threshold" for c in out
            ),
            "after_dedupe": after_dedupe,
            "selected": len(items),
        },
    )


def build_evidence_content(items: list[EvidenceItem], detail: str) -> list[dict]:
    """Chat content blocks for the selected sources, in rank order.

    Per source: one text block holding `item.sent_text` (the `<evidence id="S1" ...>` wrapper),
    then for each kept asset a small text label `Image for S1 (page 3, figure)` followed by an
    OpenAI `image_url` block (data URL, given `detail`). Source ids are S1..Sn in rank order and
    are the only ids a model may cite (T15 maps `[S1]` markers back to `items`). Only original
    text and files are sent, never search text. Reads files synchronously (use
    `asyncio.to_thread` from async code); a file that vanished raises FileNotFoundError.
    """
    blocks: list[dict] = []
    for item in items:
        blocks.append({"type": "text", "text": item.sent_text})
        for asset in item.assets:
            blocks.append(
                {
                    "type": "text",
                    "text": f"Image for {item.source_id} (page {asset.page}, {asset.kind})",
                }
            )
            blocks.append(
                image_block(asset.mime, safe_path(asset.path).read_bytes(), detail)
            )
    return blocks
