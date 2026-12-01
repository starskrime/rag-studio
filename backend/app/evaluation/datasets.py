"""Evaluation dataset schema, validation, hash, diff, import parsing and the version store (the write functions take a Session)."""

import csv
import io
import json
import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)
from pydantic_core import PydanticCustomError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.canonical import canonical_hash
from app.config import get_settings
from app.errors import ApiError
from app.models import (
    DIFFICULTIES,
    MODALITIES,
    DatasetVersion,
    EvaluationCase,
    EvaluationDataset,
)

SHA_RE = r"^[0-9a-f]{64}$"
Sha = Annotated[
    str,
    BeforeValidator(lambda v: v.lower() if isinstance(v, str) else v),
    Field(pattern=SHA_RE),
]
Stripped = BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)
Coordinate = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BBox(Strict):
    x0: Coordinate
    y0: Coordinate
    x1: Coordinate
    y1: Coordinate

    @model_validator(mode="after")
    def ordered(self) -> "BBox":
        if self.x0 >= self.x1 or self.y0 >= self.y1:
            raise PydanticCustomError("bbox_order", "bbox needs x0 < x1 and y0 < y1")
        return self


class Element(Strict):
    kind: Literal["figure", "table", "equation", "text"]
    label: str | None = None


class Anchor(Strict):
    document_sha256: Sha
    page: int | None = Field(None, ge=1)
    section: str | None = None
    element: Element | None = None
    bbox: BBox | None = None
    quote: str | None = Field(None, max_length=2000)


class ManifestEntry(Strict):
    document_sha256: Sha
    filename: str
    source_uri: str | None = None
    format: Literal["pdf", "docx", "html", "txt"] = "pdf"
    arxiv_id: str | None = None
    arxiv_version: str | None = None


class Rubric(Strict):
    correctness: str = ""
    faithfulness: str = ""
    abstention: str = ""


class Case(Strict):
    case_id: Annotated[
        str, Stripped, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    ]
    question: str = Field(min_length=1, max_length=2000)
    expected_answer: str = Field("", max_length=4000)
    answer_criteria: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=20
    )
    evidence_anchors: list[Anchor] = Field(default_factory=list, max_length=10)
    modality: Literal[*MODALITIES]
    category: Annotated[str, Stripped, Field(min_length=1, max_length=64)]
    difficulty: Literal[*DIFFICULTIES]
    answerable: bool
    parent_case_id: str | None = None


class Issue(BaseModel):
    """One validation problem; row and field are set only for CSV imports."""

    index: int | None = None
    case_id: str | None = None
    path: str
    code: str
    message: str
    row: int | None = None
    field: str | None = None


_METADATA_KEYS = {
    "id",
    "dataset_id",
    "revision",
    "parent_version_id",
    "content_hash",
    "note",
    "created_at",
    "case_count",
}
_CONTENT_KEYS = {"name", "description", "source_manifest", "rubric", "cases"}
_REQUIRED_COLUMNS = (
    "case_id",
    "question",
    "expected_answer",
    "answer_criteria",
    "modality",
    "category",
    "difficulty",
    "answerable",
)
_OPTIONAL_COLUMNS = (
    "parent_case_id",
    "evidence_document_sha256",
    "evidence_page",
    "evidence_section",
    "evidence_kind",
    "evidence_label",
    "evidence_bbox",
    "evidence_quote",
    "evidence_json",
)
_FLAT_EVIDENCE = {
    "document_sha256": "evidence_document_sha256",
    "page": "evidence_page",
    "section": "evidence_section",
    "element": "evidence_kind",
    "kind": "evidence_kind",
    "label": "evidence_label",
    "bbox": "evidence_bbox",
    "quote": "evidence_quote",
}


def _pydantic_issues(
    error: ValidationError, prefix: str, index: int, case_id: str | None
) -> list[Issue]:
    issues = []
    for err in error.errors():
        path = prefix + "".join(
            f"[{p}]" if isinstance(p, int) else f".{p}" for p in err["loc"]
        )
        issues.append(
            Issue(
                index=index,
                case_id=case_id,
                path=path,
                code=err["type"],
                message=err["msg"],
            )
        )
    return issues


def validate_cases(
    raw_cases: list[dict], manifest: list[dict]
) -> tuple[list[Case], list[ManifestEntry], list[Issue]]:
    """Validate every case and the cross-case rules; collects all issues, never stops at the first."""
    issues: list[Issue] = []

    def add(
        index: int | None, case_id: str | None, path: str, code: str, message: str
    ) -> None:
        issues.append(
            Issue(index=index, case_id=case_id, path=path, code=code, message=message)
        )

    entries: list[ManifestEntry] = []
    for i, raw in enumerate(manifest):
        try:
            entry = ManifestEntry.model_validate(raw)
        except ValidationError as error:
            issues += _pydantic_issues(error, f"source_manifest[{i}]", i, None)
            continue
        if any(e.document_sha256 == entry.document_sha256 for e in entries):
            add(
                i,
                None,
                f"source_manifest[{i}].document_sha256",
                "manifest_invalid",
                "Duplicate document_sha256 in the manifest.",
            )
        entries.append(entry)
    by_sha = {e.document_sha256: e for e in entries}

    if not raw_cases:
        add(None, None, "cases", "no_cases", "A dataset needs at least one case.")
    max_cases = get_settings().dataset_max_cases
    if len(raw_cases) > max_cases:
        add(
            None,
            None,
            "cases",
            "too_many_cases",
            f"At most {max_cases} cases are allowed.",
        )
        return [], entries, issues

    cases: list[Case] = []
    positions: list[int] = []
    for i, raw in enumerate(raw_cases):
        case_id = raw.get("case_id") if isinstance(raw, dict) else None
        try:
            cases.append(Case.model_validate(raw))
            positions.append(i)
        except ValidationError as error:
            issues += _pydantic_issues(
                error, f"cases[{i}]", i, case_id if isinstance(case_id, str) else None
            )

    parents: dict[str, str | None] = {}
    for i, case in zip(positions, cases, strict=True):
        cid = case.case_id
        if cid in parents:
            add(
                i,
                cid,
                f"cases[{i}].case_id",
                "duplicate_case_id",
                "case_id is used by an earlier case.",
            )
        parents.setdefault(cid, case.parent_case_id)
        if case.answerable and not case.evidence_anchors:
            add(
                i,
                cid,
                f"cases[{i}].evidence_anchors",
                "anchors_required",
                "An answerable case needs at least one evidence anchor.",
            )
        if not case.answerable and case.evidence_anchors:
            add(
                i,
                cid,
                f"cases[{i}].evidence_anchors",
                "anchors_forbidden",
                "An unanswerable case has no evidence anchors.",
            )
        for j, anchor in enumerate(case.evidence_anchors):
            where = f"cases[{i}].evidence_anchors[{j}]"
            entry = by_sha.get(anchor.document_sha256)
            if entry is None:
                add(
                    i,
                    cid,
                    f"{where}.document_sha256",
                    "unknown_document",
                    "The document is not in the source manifest.",
                )
            elif entry.format == "pdf":
                if anchor.page is None:
                    add(
                        i,
                        cid,
                        f"{where}.page",
                        "page_required",
                        "A PDF anchor needs a page.",
                    )
            elif anchor.bbox is not None:
                add(
                    i,
                    cid,
                    f"{where}.bbox",
                    "bbox_not_pdf",
                    "bbox is only valid for PDF documents.",
                )
            elif anchor.quote is None and anchor.element is None:
                add(
                    i,
                    cid,
                    f"{where}.quote",
                    "anchor_unlocated",
                    "A non-PDF anchor needs a quote or an element.",
                )

    # Parents resolve only after the whole list is parsed, so a forward reference is fine.
    for i, case in zip(positions, cases, strict=True):
        parent = case.parent_case_id
        where = f"cases[{i}].parent_case_id"
        if parent == case.case_id:
            add(
                i,
                case.case_id,
                where,
                "self_parent",
                "A case cannot be its own parent.",
            )
        elif parent is not None and parent not in parents:
            add(
                i,
                case.case_id,
                where,
                "unknown_parent",
                "parent_case_id names no case in this dataset.",
            )
        else:
            seen: set[str] = set()
            while parent is not None and parent not in seen:
                if parent == case.case_id:
                    add(
                        i,
                        case.case_id,
                        where,
                        "parent_cycle",
                        "parent_case_id forms a cycle.",
                    )
                    break
                seen.add(parent)
                parent = parents.get(parent)
    return cases, entries, issues


def content_hash(
    cases: list[Case], manifest: list[ManifestEntry], rubric: Rubric
) -> str:
    """Hash of cases (list order is position), manifest and rubric; note and timestamps are not inputs."""
    return canonical_hash(
        {
            "cases": [c.model_dump(mode="json") for c in cases],
            "source_manifest": [m.model_dump(mode="json") for m in manifest],
            "rubric": rubric.model_dump(),
        }
    )


def diff_versions(a: list[dict], b: list[dict]) -> dict:
    """Diff by case_id: `added` is in b only, `removed` in a only; position counts as a field."""
    old, new = {c["case_id"]: c for c in a}, {c["case_id"]: c for c in b}
    names = [f for f in Case.model_fields if f != "case_id"] + ["position"]
    changed = []
    for case_id, case in new.items():
        if case_id in old:
            fields = {
                n: {"before": old[case_id].get(n), "after": case.get(n)}
                for n in names
                if old[case_id].get(n) != case.get(n)
            }
            if fields:
                changed.append({"case_id": case_id, "fields": fields})
    return {
        "added": [c for c in new if c not in old],
        "removed": [c for c in old if c not in new],
        "changed": changed,
        "unchanged_count": sum(c in old for c in new) - len(changed),
    }


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ApiError("bad_encoding", "The file is not valid UTF-8.", 422) from error


def parse_json(raw: bytes) -> dict:
    """Parse an import body (the version-detail shape); metadata keys are dropped, other unknown keys are an error."""
    try:
        body = json.loads(_decode(raw))
    except json.JSONDecodeError as error:
        raise ApiError(
            "invalid_json", f"The file is not valid JSON: {error.msg}.", 422
        ) from error
    if not isinstance(body, dict) or not isinstance(body.get("cases"), list):
        raise ApiError(
            "invalid_import", "The file must be a JSON object with a cases list.", 422
        )
    for key, kind in (
        ("name", str),
        ("description", str),
        ("source_manifest", list),
        ("rubric", dict),
    ):
        if key in body and not isinstance(body[key], kind):
            raise ApiError("invalid_import", f"{key} must be a {kind.__name__}.", 422)
    unknown = sorted(set(body) - _METADATA_KEYS - _CONTENT_KEYS)
    if unknown:
        raise ApiError(
            "invalid_import", f"Unknown top-level keys: {', '.join(unknown)}.", 422
        )
    return {"source_manifest": [], "rubric": {}} | {
        k: v for k, v in body.items() if k in _CONTENT_KEYS
    }


def parse_csv(
    raw: bytes, base_manifest: list[dict] | None = None
) -> tuple[list[dict], list[Case], list[ManifestEntry], list[Issue]]:
    """Parse a CSV into raw cases, validate them against base_manifest plus the documents it names; issues carry row and CSV column."""
    reader = csv.DictReader(io.StringIO(_decode(raw), newline=""))
    names = [h.strip().lower() for h in reader.fieldnames or []]
    reader.fieldnames = names
    issues = [
        Issue(
            path="",
            code="unknown_column",
            message=f"Unknown column {n!r}.",
            row=1,
            field=n,
        )
        for n in names
        if n not in _REQUIRED_COLUMNS + _OPTIONAL_COLUMNS
    ]
    issues += [
        Issue(
            path="",
            code="missing_column",
            message=f"Missing column {n!r}.",
            row=1,
            field=n,
        )
        for n in _REQUIRED_COLUMNS
        if n not in names
    ]
    if issues:
        return [], [], [], issues

    cases: list[dict] = []
    rows: list[int] = []
    json_rows: set[int] = set()
    try:
        lines = list(reader)
    except csv.Error as error:
        raise ApiError(
            "invalid_csv", f"The file is not valid CSV: {error}.", 422
        ) from error
    for record, line in enumerate(lines):
        row = record + 2
        if None in line:
            issues.append(
                Issue(
                    path="",
                    code="extra_cells",
                    message="The row has more cells than the header.",
                    row=row,
                    field="",
                )
            )
        cells = {k: v or "" for k, v in line.items() if k is not None}
        if not any(cells.values()):
            continue
        case = {
            k: cells[k]
            for k in (
                "case_id",
                "question",
                "expected_answer",
                "modality",
                "category",
                "difficulty",
            )
        }
        case["answer_criteria"] = [c for c in cells["answer_criteria"].split("|") if c]
        answerable = cells["answerable"].strip().lower()
        if answerable in ("true", "false"):
            case["answerable"] = answerable == "true"
        else:
            issues.append(
                Issue(
                    path="",
                    code="invalid_boolean",
                    message="answerable must be true or false.",
                    row=row,
                    field="answerable",
                )
            )
        if cells.get("parent_case_id"):
            case["parent_case_id"] = cells["parent_case_id"]

        anchor = {
            k: cells.get(c, "")
            for k, c in _FLAT_EVIDENCE.items()
            if k not in ("element", "kind", "label", "bbox") and cells.get(c)
        }
        if cells.get("evidence_kind") or cells.get("evidence_label"):
            anchor["element"] = {
                k: cells[f"evidence_{k}"]
                for k in ("kind", "label")
                if cells.get(f"evidence_{k}")
            }
        if cells.get("evidence_bbox"):
            parts = [p.strip() for p in cells["evidence_bbox"].split(",")]
            anchor["bbox"] = (
                dict(zip(("x0", "y0", "x1", "y1"), parts, strict=True))
                if len(parts) == 4
                else cells["evidence_bbox"]
            )
        case["evidence_anchors"] = [anchor] if anchor else []
        if cells.get("evidence_json"):
            json_rows.add(row)
            if anchor:
                issues.append(
                    Issue(
                        path="",
                        code="evidence_conflict",
                        message="Use either the flat evidence columns or evidence_json, not both.",
                        row=row,
                        field="evidence_json",
                    )
                )
            try:
                case["evidence_anchors"] = json.loads(cells["evidence_json"])
            except json.JSONDecodeError as error:
                issues.append(
                    Issue(
                        path="",
                        code="invalid_json",
                        message=f"evidence_json is not valid JSON: {error.msg}.",
                        row=row,
                        field="evidence_json",
                    )
                )
        cases.append(case)
        rows.append(row)

    shas = dict.fromkeys(
        a["document_sha256"].lower()
        for c in cases
        if isinstance(c["evidence_anchors"], list)
        for a in c["evidence_anchors"]
        if isinstance(a, dict)
        and isinstance(a.get("document_sha256"), str)
        and re.match(SHA_RE, a["document_sha256"].lower())
    )
    base = base_manifest or []
    known = {m["document_sha256"] for m in base}
    manifest = base + [
        {
            "document_sha256": s,
            "filename": f"{s[:12]}.pdf",
            "source_uri": None,
            "format": "pdf",
        }
        for s in shas
        if s not in known
    ]

    typed, entries, found = validate_cases(cases, manifest)
    for issue in found:
        if issue.index is None:
            issues.append(issue)
            continue
        issue.row = rows[issue.index]
        parts = issue.path.split(".")
        if len(parts) < 2 or not parts[1].startswith("evidence_anchors"):
            issue.field = parts[1] if len(parts) > 1 else ""
        elif issue.row in json_rows:
            issue.field = "evidence_json"
        else:
            leaf = (
                parts[3]
                if len(parts) > 3 and parts[2] == "element"
                else parts[2]
                if len(parts) > 2
                else ""
            )
            issue.field = _FLAT_EVIDENCE.get(leaf, "evidence_document_sha256")
        issues.append(issue)
    # An invalid boolean is also a missing answerable: keep the first issue per cell.
    unique: dict[tuple, Issue] = {}
    for i in issues:
        unique.setdefault((i.row, i.field, None if i.row else i.code), i)
    return cases, typed, entries, sorted(unique.values(), key=lambda i: i.row or 0)


def get_dataset(session: Session, dataset_id: str) -> EvaluationDataset:
    dataset = session.get(EvaluationDataset, dataset_id)
    if dataset is None:
        raise ApiError("dataset_not_found", "No such evaluation dataset.", 404)
    return dataset


def latest_version(session: Session, dataset_id: str) -> DatasetVersion | None:
    return session.scalar(
        select(DatasetVersion)
        .where(DatasetVersion.dataset_id == dataset_id)
        .order_by(DatasetVersion.revision.desc())
        .limit(1)
    )


def case_counts(session: Session, version_ids: list[str]) -> dict[str, tuple[int, int]]:
    """Per version: (cases, answerable cases)."""
    rows = session.execute(
        select(
            EvaluationCase.version_id,
            func.count(),
            func.count().filter(EvaluationCase.answerable),
        )
        .where(EvaluationCase.version_id.in_(version_ids))
        .group_by(EvaluationCase.version_id)
    )
    return {v: (total, answerable) for v, total, answerable in rows}


def version_detail(session: Session, version: DatasetVersion) -> dict:
    """The importable JSON of a version: the ten case fields only, position is the array index."""
    dataset = get_dataset(session, version.dataset_id)
    rows = session.scalars(
        select(EvaluationCase)
        .where(EvaluationCase.version_id == version.id)
        .order_by(EvaluationCase.position)
    )
    return {
        "id": version.id,
        "dataset_id": version.dataset_id,
        "revision": version.revision,
        "parent_version_id": version.parent_version_id,
        "content_hash": version.content_hash,
        "note": version.note,
        "created_at": version.created_at,
        "name": dataset.name,
        "description": dataset.description,
        "source_manifest": version.source_manifest,
        "rubric": version.rubric,
        "cases": [{f: getattr(r, f) for f in Case.model_fields} for r in rows],
    }


def save_version(
    session: Session,
    dataset_id: str,
    *,
    parent_version_id: str | None,
    cases: list[Case],
    manifest: list[ManifestEntry],
    rubric: Rubric,
    note: str,
) -> tuple[DatasetVersion, bool]:
    """Append a version built from validated models; returns (version, created). Run inside write_with_retry."""
    if get_dataset(session, dataset_id).archived_at is not None:
        raise ApiError("dataset_archived", "The dataset is archived.", 409)
    latest = latest_version(session, dataset_id)
    stale = ApiError(
        "stale_parent",
        "The dataset has a newer version; reload and retry.",
        409,
        {"latest_version_id": latest.id if latest else None},
    )
    if parent_version_id != (latest.id if latest else None):
        raise stale
    digest = content_hash(cases, manifest, rubric)
    known = session.scalar(
        select(DatasetVersion).where(
            DatasetVersion.dataset_id == dataset_id,
            DatasetVersion.content_hash == digest,
        )
    )
    if known is not None:
        return known, False
    version = DatasetVersion(
        dataset_id=dataset_id,
        revision=latest.revision + 1 if latest else 1,
        parent_version_id=parent_version_id,
        content_hash=digest,
        source_manifest=[m.model_dump(mode="json") for m in manifest],
        rubric=rubric.model_dump(),
        note=note,
        created_at=datetime.now(UTC),
    )
    session.add(version)
    try:
        session.flush()
    except IntegrityError as error:
        if "dataset_versions.revision" not in str(error.orig):
            raise
        raise stale from error
    session.add_all(
        EvaluationCase(version_id=version.id, position=i, **c.model_dump(mode="json"))
        for i, c in enumerate(cases)
    )
    session.flush()
    return version, True


def create_dataset(
    session: Session, name: str, description: str, version: dict | None
) -> tuple[EvaluationDataset, DatasetVersion | None]:
    """A new dataset; `version` (cases, manifest, rubric, note) becomes its revision 1."""
    dataset = EvaluationDataset(
        name=name, description=description, created_at=datetime.now(UTC)
    )
    session.add(dataset)
    try:
        session.flush()
    except IntegrityError as error:
        raise ApiError(
            "dataset_name_taken", f"A dataset named {name} exists.", 409
        ) from error
    if version is None:
        return dataset, None
    return dataset, save_version(
        session, dataset.id, parent_version_id=None, **version
    )[0]
