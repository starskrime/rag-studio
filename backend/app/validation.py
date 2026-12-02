import codecs
import re
import zipfile
from pathlib import Path
from typing import Literal, NamedTuple

import pymupdf

from app.config import get_settings
from app.errors import ApiError

MAX_ZIP_MEMBERS = 2000
MAX_ZIP_UNCOMPRESSED = 200 * 1024 * 1024


class Format(NamedTuple):
    """One supported format: how it is recognised and how its original is served."""

    media_type: str
    disposition: Literal["inline", "attachment"]  # html and docx never render inline
    extensions: tuple[str, ...]
    aliases: tuple[str, ...] = ()


FORMATS = {
    "pdf": Format("application/pdf", "inline", (".pdf",), ("application/x-pdf",)),
    "docx": Format(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "attachment",
        (".docx",),
    ),
    "html": Format("text/html", "attachment", (".html", ".htm")),
    "txt": Format("text/plain", "inline", (".txt",)),
}
_NO_MIME = {"", "application/octet-stream"}

_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"
_OLE_MAGIC = b"\xd0\xcf\x11\xe0"
_DOCX_MEMBERS = {"[Content_Types].xml", "word/document.xml"}
_HTML_MARKUP = re.compile(r"<!doctype html|<html|<head|<body", re.IGNORECASE)
_META_CHARSET = re.compile(rb"<meta[^>]+charset=[\"']?([\w.:-]+)", re.IGNORECASE)
_HTML_HEAD_BYTES = 4096
_CHUNK = 1024 * 1024
_BOMS = {
    codecs.BOM_UTF8: "utf-8-sig",
    codecs.BOM_UTF16_LE: "utf-16",
    codecs.BOM_UTF16_BE: "utf-16",
}


def _unsupported(message: str) -> ApiError:
    return ApiError("unsupported_media_type", message, 415)


def resolve_format(content_type: str | None, filename: str) -> str:
    """Pick the format from the declared MIME (or the extension when none is
    declared); the extension must agree with the MIME."""
    mime = (content_type or "").split(";")[0].strip().lower()
    ext = Path(filename).suffix.lower()
    by_ext = next((k for k, f in FORMATS.items() if ext in f.extensions), None)
    if mime in _NO_MIME:
        fmt = by_ext
    else:
        fmt = next(
            (k for k, f in FORMATS.items() if mime in (f.media_type, *f.aliases)), None
        )
        if fmt != by_ext:
            fmt = None
    if fmt is None:
        raise _unsupported(
            "Unsupported file type: upload a PDF, DOCX, HTML or TXT file whose "
            "name matches its type"
        )
    return fmt


def validate(path: Path, fmt: str) -> int | None:
    """Check the stored bytes really are `fmt`; return the page count for PDF."""
    code = f"invalid_{fmt}"
    invalid = ApiError(code, f"The file is not a valid {fmt.upper()} document", 422)
    if path.stat().st_size == 0:
        raise ApiError("empty_file", "The file is empty", 422)
    with path.open("rb") as f:
        head = f.read(_HTML_HEAD_BYTES)
        if fmt == "pdf":
            return _pdf_pages(path, head, invalid)
        if fmt == "docx":
            _check_docx(path, head, invalid)
            return None
        if fmt == "txt" and head.startswith((_PDF_MAGIC, _ZIP_MAGIC, _OLE_MAGIC)):
            raise _unsupported("The file content does not match a plain text file")
        # html decodes only its head; txt decodes the whole file.
        is_html = fmt == "html"
        try:
            decoder = codecs.getincrementaldecoder(
                _html_encoding(head, invalid) if is_html else "utf-8"
            )()
            head_text = decoder.decode(head)
            has_nul = "\0" in head_text
            if not is_html:
                has_nul = has_nul or any(
                    "\0" in decoder.decode(chunk)
                    for chunk in iter(lambda: f.read(_CHUNK), b"")
                )
                decoder.decode(b"", final=True)
        except UnicodeDecodeError as exc:
            raise invalid from exc
    if has_nul or (is_html and not _HTML_MARKUP.search(head_text)):
        raise invalid
    return None


def _html_encoding(head: bytes, invalid: ApiError) -> str:
    for bom, encoding in _BOMS.items():
        if head.startswith(bom):
            return encoding
    match = _META_CHARSET.search(head)
    try:
        return codecs.lookup(match.group(1).decode("ascii") if match else "utf-8").name
    except LookupError as exc:
        raise invalid from exc


def _pdf_pages(path: Path, head: bytes, invalid: ApiError) -> int:
    if not head.startswith(_PDF_MAGIC):
        raise invalid
    try:
        with pymupdf.open(path) as doc:
            if doc.is_encrypted or doc.needs_pass:
                raise ApiError(
                    "encrypted_pdf",
                    "The PDF is password protected: remove the password and upload again",
                    422,
                )
            pages = doc.page_count
            settings = get_settings()
            if pages <= settings.max_pdf_pages:
                # A pixel bomb is a small file with a huge page: partition would render it at max dpi.
                for number, page in enumerate(doc, start=1):
                    pixels = (
                        page.rect.width
                        / 72
                        * page.rect.height
                        / 72
                        * settings.max_render_dpi**2
                    )
                    if pixels > settings.max_crop_pixels:
                        raise ApiError(
                            "page_too_large",
                            f"Page {number} is too large to render safely",
                            422,
                            {
                                "page": number,
                                "max_pixels": settings.max_crop_pixels,
                                "dpi": settings.max_render_dpi,
                            },
                        )
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise invalid from exc
    maximum = settings.max_pdf_pages
    if pages == 0:
        raise invalid
    if pages > maximum:
        raise ApiError(
            "too_many_pages",
            f"The PDF has {pages} pages; the limit is {maximum}",
            422,
            {"page_count": pages, "max": maximum},
        )
    return pages


def _check_docx(path: Path, head: bytes, invalid: ApiError) -> None:
    if head.startswith(_OLE_MAGIC):
        raise ApiError(
            "encrypted_docx",
            "The DOCX is encrypted: remove the password and upload again",
            422,
        )
    if not head.startswith(_ZIP_MAGIC):
        raise invalid
    try:
        with zipfile.ZipFile(path) as z:
            members = z.infolist()
    except zipfile.BadZipFile as exc:
        raise invalid from exc
    if (
        not _DOCX_MEMBERS <= {m.filename for m in members}
        or len(members) > MAX_ZIP_MEMBERS
        or sum(m.file_size for m in members) > MAX_ZIP_UNCOMPRESSED
    ):
        raise invalid
