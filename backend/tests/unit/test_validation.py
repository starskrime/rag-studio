import codecs
import zipfile
from pathlib import Path

import pytest

from app import validation
from app.errors import ApiError

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 64


def check(tmp_path: Path, data: bytes, fmt: str) -> int | None:
    path = tmp_path / "upload.bin"
    path.write_bytes(data)
    return validation.validate(path, fmt)


def rejected(tmp_path: Path, data: bytes, fmt: str) -> ApiError:
    with pytest.raises(ApiError) as exc:
        check(tmp_path, data, fmt)
    return exc.value


@pytest.mark.parametrize(
    ("mime", "name", "fmt"),
    [
        ("application/pdf", "a.PDF", "pdf"),
        ("application/x-pdf", "a.pdf", "pdf"),
        (DOCX_MIME, "a.docx", "docx"),
        ("text/html; charset=utf-8", "a.html", "html"),
        ("text/html", "a.htm", "html"),
        ("text/plain", "a.txt", "txt"),
    ],
)
def test_resolve_format_by_mime(mime, name, fmt):
    """A declared MIME with a matching extension selects the format."""
    assert validation.resolve_format(mime, name) == fmt


@pytest.mark.parametrize("mime", [None, "", "application/octet-stream"])
@pytest.mark.parametrize(
    ("name", "fmt"), [("a.docx", "docx"), ("a.htm", "html"), ("a.pdf", "pdf")]
)
def test_resolve_format_octet_stream_uses_extension(mime, name, fmt):
    """An empty or octet-stream MIME falls back to the extension."""
    assert validation.resolve_format(mime, name) == fmt


@pytest.mark.parametrize(
    ("mime", "name"),
    [
        ("text/plain", "fake.pdf"),
        ("application/pdf", "a.txt"),
        ("image/png", "a.png"),
        ("image/png", "a.pdf"),
    ],
)
def test_resolve_format_extension_mismatch_is_415(mime, name):
    """MIME and extension that disagree, or an unknown MIME, give 415."""
    with pytest.raises(ApiError) as exc:
        validation.resolve_format(mime, name)
    assert (exc.value.status_code, exc.value.code) == (415, "unsupported_media_type")


@pytest.mark.parametrize("mime", ["application/pdf", "application/octet-stream", None])
@pytest.mark.parametrize("name", ["README", "a.exe"])
def test_resolve_format_missing_extension_is_415(mime, name):
    """No usable extension is 415, whatever the MIME says."""
    with pytest.raises(ApiError) as exc:
        validation.resolve_format(mime, name)
    assert exc.value.status_code == 415


def test_pdf_valid_returns_page_count(tmp_path, make_pdf):
    """A real PDF validates and reports its page count."""
    assert check(tmp_path, make_pdf(pages=3), "pdf") == 3


def test_pdf_rejections(tmp_path, make_pdf, monkeypatch):
    """Bad PDF bytes map to invalid_pdf, encrypted_pdf and too_many_pages."""
    good = make_pdf(pages=2)
    for data in (b"just text, not a pdf", good[: len(good) // 3], b"%PDF-1.4\n"):
        err = rejected(tmp_path, data, "pdf")
        assert (err.status_code, err.code) == (422, "invalid_pdf")
    err = rejected(tmp_path, make_pdf(password="secret"), "pdf")
    assert (err.status_code, err.code) == (422, "encrypted_pdf")
    monkeypatch.setenv("MAX_PDF_PAGES", "2")
    assert check(tmp_path, good, "pdf") == 2
    err = rejected(tmp_path, make_pdf(pages=3), "pdf")
    assert (err.status_code, err.code) == (422, "too_many_pages")
    assert err.details == {"page_count": 3, "max": 2}


def _sized_pdf(*sizes: tuple[int, int]) -> bytes:
    import pymupdf

    with pymupdf.open() as doc:
        for width, height in sizes:
            doc.new_page(width=width, height=height)
        return doc.tobytes()


def test_pdf_pixel_bomb_is_page_too_large(tmp_path):
    """A page whose render at max dpi exceeds the pixel ceiling is refused, naming the page."""
    err = rejected(tmp_path, _sized_pdf((595, 842), (14400, 14400)), "pdf")
    assert (err.status_code, err.code) == (422, "page_too_large")
    assert err.details["page"] == 2


@pytest.mark.parametrize("size", [(595, 842), (612, 792)])
def test_pdf_a4_and_letter_pass(tmp_path, size):
    """Normal page sizes stay under the pixel ceiling."""
    assert check(tmp_path, _sized_pdf(size), "pdf") == 1


def test_pdf_200_small_pages_pass(tmp_path, make_pdf):
    """The per-page loop does not reject a normal document at the page cap."""
    assert check(tmp_path, make_pdf(pages=200), "pdf") == 200


def test_pdf_zero_pages_is_invalid(tmp_path, monkeypatch):
    """A PDF that opens but has no pages is invalid_pdf."""
    import pymupdf

    monkeypatch.setattr(pymupdf.Document, "page_count", 0)
    with pytest.raises(ApiError) as exc:
        check(tmp_path, b"%PDF-1.4\n", "pdf")
    assert exc.value.code == "invalid_pdf"


def test_docx_valid(tmp_path, make_docx):
    """A zip with the required members validates and has no page count."""
    assert check(tmp_path, make_docx(), "docx") is None


def test_docx_rejections(tmp_path, make_docx, monkeypatch):
    """Non-zip, missing members, OLE header and zip bombs are rejected."""
    for data in (b"not a zip at all", b"PK\x03\x04junk"):
        assert rejected(tmp_path, data, "docx").code == "invalid_docx"
    no_main = tmp_path / "x.zip"
    with zipfile.ZipFile(no_main, "w") as z:
        z.writestr("[Content_Types].xml", b"<Types/>")
    assert rejected(tmp_path, no_main.read_bytes(), "docx").code == "invalid_docx"
    err = rejected(tmp_path, OLE, "docx")
    assert (err.status_code, err.code) == (422, "encrypted_docx")
    monkeypatch.setattr(validation, "MAX_ZIP_MEMBERS", 3)
    many = make_docx({f"f{i}": b"" for i in range(5)})
    assert rejected(tmp_path, many, "docx").code == "invalid_docx"
    monkeypatch.setattr(validation, "MAX_ZIP_MEMBERS", 2000)
    monkeypatch.setattr(validation, "MAX_ZIP_UNCOMPRESSED", 100)
    big = make_docx({"word/big.bin": b"0" * 1000})
    assert rejected(tmp_path, big, "docx").code == "invalid_docx"


def test_html_valid_and_rejections(tmp_path):
    """HTML needs markup and a decodable, NUL-free head."""
    assert (
        check(tmp_path, b"<!DOCTYPE html><html><body>hi</body></html>", "html") is None
    )
    bom = codecs.BOM_UTF8 + "<html>é</html>".encode()
    assert check(tmp_path, bom, "html") is None
    latin = b'<head><meta charset="iso-8859-1"></head>\xe9'
    assert check(tmp_path, latin, "html") is None
    assert check(tmp_path, "<HTML>é".encode("utf-16"), "html") is None
    for data in (b"just words", b"<html>\0</html>", b"<html>\xff\xfe\xfa</html>"):
        err = rejected(tmp_path, data, "html")
        assert (err.status_code, err.code) == (422, "invalid_html")
    unknown = b'<meta charset="nope"><html>'
    assert rejected(tmp_path, unknown, "html").code == "invalid_html"


def test_txt_valid_and_rejections(tmp_path):
    """TXT must be NUL-free UTF-8 and not another format's container."""
    assert check(tmp_path, "plain text, café\n".encode(), "txt") is None
    assert check(tmp_path, ("x" * 3_000_000 + "é").encode(), "txt") is None
    for data in (b"\xff\xfe bad", b"a\0b", b"x" * 2_000_000 + b"\xff"):
        err = rejected(tmp_path, data, "txt")
        assert (err.status_code, err.code) == (422, "invalid_txt")
    for data in (b"%PDF-1.7 text", b"PK\x03\x04 text", OLE):
        err = rejected(tmp_path, data, "txt")
        assert (err.status_code, err.code) == (415, "unsupported_media_type")


@pytest.mark.parametrize("fmt", ["pdf", "docx", "html", "txt"])
def test_empty_file_is_422_for_every_format(tmp_path, fmt):
    """Zero bytes is empty_file before any format check."""
    err = rejected(tmp_path, b"", fmt)
    assert (err.status_code, err.code) == (422, "empty_file")


def test_page_cap_never_applies_to_non_pdf(tmp_path, make_docx, monkeypatch):
    """A 1-page cap does not affect DOCX, HTML or TXT."""
    monkeypatch.setenv("MAX_PDF_PAGES", "1")
    assert check(tmp_path, make_docx(), "docx") is None
    assert check(tmp_path, b"<html>", "html") is None
    assert check(tmp_path, b"text", "txt") is None
