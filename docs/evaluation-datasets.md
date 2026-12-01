# Evaluation datasets

An evaluation dataset is a named list of questions with expected answers and the evidence that answers them. Every save is an immutable version, so an experiment can name the exact questions it ran. The API is `app/api/evaluation_datasets.py`, the logic `app/evaluation/datasets.py`, the screens `/evaluations` and `/evaluations/[datasetId]`. No LLM is involved anywhere.

## Case schema

| Field | Rule |
|---|---|
| `case_id` | `^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$`, unique in the version, stable across versions |
| `question` | 1 to 2000 characters |
| `expected_answer` | up to 4000 characters; for an unanswerable case, the abstention reason |
| `answer_criteria` | up to 20 strings of 1 to 500 characters |
| `modality` | `text`, `diagram`, `formula`, `table`, `cross_section`, `mixed`, `none` |
| `category` | 1 to 64 characters, free text |
| `difficulty` | `easy`, `medium`, `hard` |
| `answerable` | an answerable case needs at least one anchor, an unanswerable one none |
| `parent_case_id` | a follow-up of another case in the same version; no self reference or cycle |
| `evidence_anchors` | up to 10 anchors, see below |

A version also holds a `source_manifest` (one entry per PDF: `document_sha256`, `filename`, `source_uri`, `format`, `arxiv_id`, `arxiv_version`) and a `rubric` (`correctness`, `faithfulness`, `abstention` text). Case order is part of the content.

## Anchors

An anchor says where in a source document the answer is. It never contains a chunk, element or Chroma id, so it survives any re-chunking.

- `document_sha256` names the document (it must be in the manifest); `page` is 1-based and required for PDFs.
- `section` is the section title as printed. `element` is `{kind: figure|table|equation|text, label}`.
- `quote` is verbatim text from the page (at most 2000 characters).
- `bbox` is `{x0, y0, x1, y1}` in PDF points, in the unrotated page space with the origin at the top left, and it boxes the `quote`. For a table or figure the quote is the caption or a row label, so the box covers that text, not the drawing.

## CSV columns

```
case_id,question,expected_answer,answer_criteria,modality,category,difficulty,answerable,parent_case_id,evidence_document_sha256,evidence_page,evidence_section,evidence_kind,evidence_label,evidence_bbox,evidence_quote,evidence_json
```

The first eight are required, the rest optional; header names are case-insensitive, the file is UTF-8 (BOM allowed). `answer_criteria` is split on `|`. `answerable` is `true` or `false`. `evidence_bbox` is `x0,y0,x1,y1` (quote the cell). A row has one anchor in the flat `evidence_*` columns, or any number in `evidence_json` (a JSON list of anchors), not both. Example row:

```
tf-003,What is the scaled dot-product attention equation?,"Attention(Q,K,V) = softmax(QK^T / sqrt(dk)) V",mentions softmax|mentions sqrt(dk),formula,mathematics,easy,true,,bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697,4,3.2.1 Scaled Dot-Product Attention,equation,(1),"107.8,380.7,504.0,412.5",We compute the dot products of the query with all keys,
```

A CSV has no manifest columns: the manifest is derived from the distinct anchor hashes (`filename` is the first 12 hex characters plus `.pdf`). Imported into an existing dataset, the latest manifest and rubric are kept and only new documents are added. Errors are reported per row and column (`Row`, `Field`, `Message`); the row is the CSV record number, a quoted newline does not shift it. Cells starting with `=`, `+`, `-` or `@` are stored as given and only ever rendered as text; there is no export, so nothing is written back to a spreadsheet.

## JSON shape

```json
{
  "name": "My dataset",
  "description": "",
  "source_manifest": [{"document_sha256": "<64 hex>", "filename": "paper.pdf", "format": "pdf"}],
  "rubric": {},
  "cases": [{"case_id": "c1", "question": "...", "expected_answer": "...", "answer_criteria": [],
             "evidence_anchors": [{"document_sha256": "<64 hex>", "page": 1, "quote": "..."}],
             "modality": "text", "category": "facts", "difficulty": "easy", "answerable": true}]
}
```

This is also what `GET /evaluation-datasets/{id}/versions/{version_id}` returns (its metadata keys are ignored on import), so a version can be copied out and imported back.

## Hash rule

`content_hash` is the SHA-256 of the canonical JSON of `{cases, source_manifest, rubric}` after validation, with defaults always written out, anchors and cases in their order. The note, the name and timestamps are not part of it. Saving content whose hash already exists in the dataset creates nothing and returns that version (an identical save, or a revert to old content, is a no-op). Two cases that differ only in order hash differently.

## Seed dataset: Attention Is All You Need

`backend/app/evaluation/transformer-v1.json` holds 24 cases (`tf-001` to `tf-024`) covering text, diagram, formula, table, cross-section and unanswerable questions, including the ten questions of spec section 10. `POST /evaluation-datasets/import` with `seed=transformer-v1` creates it once and is a no-op afterwards.

How it was verified (2026-12-01, against the real file, no model involved):

- The PDF is the arXiv edition whose page 1 carries the stamp `arXiv:1706.03762v7  [cs.CL]  2 Aug 2023`, sha256 `bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697`.
- `python3 examples/download_transformer_paper.py` fetches it into `examples/data/` (git-ignored, sha256-checked).
- Re-run the check: `cd backend && uv run python scripts/verify_dataset.py app/evaluation/transformer-v1.json ../examples/data/attention-is-all-you-need.pdf` (exit 0 only when the sha matches, the schema validates, and every anchor's page exists, its quote is found on that page and its box lies on the page and covers the quote). The same check runs as `uv run pytest -m slow -k verify_dataset` when the PDF is present.
- Every quote was copied from the extracted page text and every box computed from the located text, nothing from memory. The answers were written and reviewed by the implementer of the seed while reading the page text, on 2026-12-01.
- Unanswerable questions were searched across all pages before being marked, and none of these terms occurs:
  - tf-010 (GPT-5): `GPT`, `GPT-5`, `OpenAI`, `ChatGPT`, `large language model`, `LLM`.
  - tf-023 (licence of the code): `licen`, `Apache`, `BSD`, `GPL`, `open source`, `open-source`, `copyright`. `MIT` appears only inside words such as "commit" and "limit", and `permission` only in the page 1 reproduction notice.
  - tf-024 (electricity use): `energy`, `kWh`, `watt`, `carbon`, `CO2`, `electric`, `emission`, `joule`, `power consumption`.
- Quirks of the paper that the answers account for: section 6.1 prose says 41.0 BLEU while the table and abstract say 41.8 (tf-008); section 5.4 announces three kinds of regularization and describes two (tf-022); the FLOPs arithmetic of tf-019 is labelled as derived, since the paper does not state it. Table and figure anchors box the caption or a row label.
