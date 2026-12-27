"""The single hardened upload surface: the true type is verified by content, never the declared name.

The security guarantee is that SVG, HTML, executables, spreadsheets, and legacy formats NEVER pass, the
size cap aborts before a full read, and a filename can carry no path/traversal/control bytes. `detect_mime`
(libmagic) is the one external seam; tests that exercise the PDF MIME branch monkeypatch it, so the suite
needs no system libmagic, and the non-PDF rejection paths reach a verdict before libmagic is ever consulted.
A genuine `.docx` is authored in-test to prove the success path and the over-cap refusal.
"""

from __future__ import annotations

import base64
import io
import zipfile

import pytest
from fastapi import UploadFile

from app.core.uploads import (
    UploadError,
    _detect_image_type,
    _extract,
    _extract_document_sync,
    _verify_and_count,
    detect_vision_kind,
    downscale_image,
    extract_uploaded_document,
    prepare_vision_document,
    read_capped,
    safe_filename,
)

_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
_WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 8
_HEIC = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 8
_SVG = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
_HTML = b"<!doctype html><html><body><script>x()</script></body></html>"
_EXE = b"MZ\x90\x00" + b"\x00" * 60  # DOS/PE executable header
_PDF_HEAD = b"%PDF-1.4\n%garbage that pypdf cannot parse\n"


def _docx_bytes(*paragraphs: str) -> bytes:
    from docx import Document

    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _docx_with_table_bytes(paragraph: str, cell_text: str) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph(paragraph)
    table = doc.add_table(rows=1, cols=1)
    table.rows[0].cells[0].text = cell_text
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _pdf_bytes(*, pages: int = 1, encrypt: str | None = None) -> bytes:
    """A real PDF (valid `%PDF-` magic, parseable by pypdf) with the given page count, optionally encrypted."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if encrypt:
        writer.encrypt(encrypt)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class TestSafeFilename:
    def test_strips_path_and_traversal(self):
        assert safe_filename("../../../etc/passwd") == "passwd"
        assert safe_filename("..\\..\\windows\\system32\\x.pdf") == "x.pdf"

    def test_strips_null_and_control_bytes(self):
        assert safe_filename("a\x00b\x07c.pdf") == "abc.pdf"

    def test_collapses_whitespace_and_caps_length(self):
        out = safe_filename("a   b   c.pdf")
        assert out == "a b c.pdf"
        assert len(safe_filename("x" * 500)) <= 120

    def test_empty_and_none_default(self):
        assert safe_filename("") == "document.pdf"
        assert safe_filename(None) == "document.pdf"


class TestImageMagic:
    def test_detects_real_image_formats(self):
        assert _detect_image_type(_JPEG) == "jpeg"
        assert _detect_image_type(_PNG) == "png"
        assert _detect_image_type(_WEBP) == "webp"
        assert _detect_image_type(_HEIC) == "heic"

    def test_rejects_svg_html_and_short_input(self):
        assert _detect_image_type(_SVG) is None
        assert _detect_image_type(_HTML) is None
        assert _detect_image_type(b"\xff\xd8") is None  # too short


class TestDetectVisionKind:
    def test_image_passes_as_image(self):
        assert detect_vision_kind(_PNG) == "image"
        assert detect_vision_kind(_JPEG) == "image"

    def test_svg_html_text_executable_are_refused(self):
        for blob in (_SVG, _HTML, _EXE, b"just some plain text, not a document"):
            with pytest.raises(UploadError):
                detect_vision_kind(blob)

    def test_pdf_magic_with_real_pdf_mime_passes(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "application/pdf")
        assert detect_vision_kind(_PDF_HEAD) == "pdf"

    def test_pdf_magic_with_spoofed_mime_is_refused(self, monkeypatch):
        # A file that opens with %PDF- but is NOT really a PDF by content is refused.
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "image/svg+xml")
        with pytest.raises(UploadError):
            detect_vision_kind(_PDF_HEAD)


class TestDocumentTypeGating:
    def test_non_pdf_non_docx_blobs_are_refused_before_any_parse(self):
        for blob in (_SVG, _HTML, _EXE, b"plain text"):
            with pytest.raises(UploadError) as exc:
                _extract_document_sync(blob, max_pages=10, max_chars=10_000, reject_over_cap=True)
            assert "unsupported_type" in str(exc.value)

    def test_pdf_magic_but_spoofed_mime_is_unsupported(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "text/html")
        with pytest.raises(UploadError) as exc:
            _extract_document_sync(_PDF_HEAD, max_pages=10, max_chars=10_000, reject_over_cap=True)
        assert "unsupported_type" in str(exc.value)

    def test_non_word_zip_is_refused_as_corrupt_docx(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("hello.txt", "not a word document")
        with pytest.raises(UploadError) as exc:
            _extract_document_sync(buf.getvalue(), max_pages=10, max_chars=10_000, reject_over_cap=True)
        assert "corrupt_docx" in str(exc.value)


class TestPdfVerification:
    def test_non_pdf_bytes_rejected_before_libmagic(self):
        # No %PDF- prefix: rejected without ever calling detect_mime (libmagic not required).
        with pytest.raises(UploadError) as exc:
            _verify_and_count(_SVG, max_pages=10)
        assert "not_a_pdf" in str(exc.value)

    def test_pdf_magic_with_spoofed_mime_rejected(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "image/svg+xml")
        with pytest.raises(UploadError) as exc:
            _verify_and_count(_PDF_HEAD, max_pages=10)
        assert "not_a_pdf" in str(exc.value)

    def test_pdf_magic_real_mime_but_corrupt_body(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "application/pdf")
        with pytest.raises(UploadError) as exc:
            _verify_and_count(_PDF_HEAD, max_pages=10)
        assert "corrupt_pdf" in str(exc.value)

    def test_encrypted_pdf_rejected(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "application/pdf")
        with pytest.raises(UploadError) as exc:
            _verify_and_count(_pdf_bytes(pages=1, encrypt="secret"), max_pages=10)
        assert "encrypted_pdf" in str(exc.value)  # no empty-password decrypt attempt

    def test_too_many_pages_rejected(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "application/pdf")
        with pytest.raises(UploadError) as exc:
            _verify_and_count(_pdf_bytes(pages=2), max_pages=1)  # the cost/abuse page cap
        assert "too_many_pages" in str(exc.value)

    def test_valid_pdf_within_cap_returns_page_count(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "application/pdf")
        assert _verify_and_count(_pdf_bytes(pages=3), max_pages=10) == 3

    def test_empty_pdf_rejected(self, monkeypatch):
        monkeypatch.setattr("app.core.uploads.detect_mime", lambda data: "application/pdf")
        with pytest.raises(UploadError) as exc:
            _verify_and_count(_pdf_bytes(pages=0), max_pages=10)
        assert "empty_pdf" in str(exc.value)


class TestReadCapped:
    async def test_aborts_over_size_cap(self):
        upload = UploadFile(file=io.BytesIO(b"x" * 5000), filename="big.pdf")
        with pytest.raises(UploadError) as exc:
            await read_capped(upload, max_bytes=1000)
        assert "file_too_large" in str(exc.value)

    async def test_empty_file_rejected(self):
        upload = UploadFile(file=io.BytesIO(b""), filename="empty.pdf")
        with pytest.raises(UploadError) as exc:
            await read_capped(upload, max_bytes=1000)
        assert "empty_file" in str(exc.value)

    async def test_reads_within_cap(self):
        upload = UploadFile(file=io.BytesIO(b"hello world"), filename="ok.pdf")
        assert await read_capped(upload, max_bytes=1000) == b"hello world"


class TestDocxRoundTrip:
    def test_extracts_paragraph_text(self):
        data = _docx_bytes("This is a real Word paragraph with plenty of readable prose in it.")
        kind, text = _extract_document_sync(data, max_pages=50, max_chars=100_000, reject_over_cap=True)
        assert kind == "docx"
        assert "real Word paragraph" in text

    def test_over_cap_document_is_refused_not_truncated(self):
        data = _docx_bytes("x" * 500)
        with pytest.raises(UploadError) as exc:
            _extract_document_sync(data, max_pages=50, max_chars=50, reject_over_cap=True)
        assert "source_too_long" in str(exc.value)

    def test_empty_docx_has_no_text_layer(self):
        data = _docx_bytes()  # a valid .docx with no prose
        with pytest.raises(UploadError) as exc:
            _extract_document_sync(data, max_pages=50, max_chars=100_000, reject_over_cap=True)
        assert "no_text_layer" in str(exc.value)

    def test_over_cap_in_table_cells_is_refused(self):
        # the cap can be breached by table cells after a small paragraph (the table branch, not the paragraph one)
        data = _docx_with_table_bytes("short intro", "x" * 500)
        with pytest.raises(UploadError) as exc:
            _extract_document_sync(data, max_pages=50, max_chars=50, reject_over_cap=True)
        assert "source_too_long" in str(exc.value)

    async def test_async_wrapper_extracts_docx(self):
        data = _docx_bytes("Async extraction reads the same prose off the event loop.")
        kind, text = await extract_uploaded_document(data, max_pages=50, max_chars=100_000)
        assert kind == "docx"
        assert "Async extraction" in text


class TestPdfExtractResilience:
    def test_one_bad_page_does_not_abort_the_whole_extract(self, monkeypatch):
        # a single page whose extract_text() raises is skipped; the good pages still come through
        class _Page:
            def __init__(self, text=None, raises=False):
                self._text, self._raises = text, raises

            def extract_text(self):
                if self._raises:
                    raise RuntimeError("hostile page")
                return self._text

        class _FakeReader:
            def __init__(self, *_a, **_k):
                self.is_encrypted = False
                self.pages = [_Page(raises=True), _Page(text="good page text")]

        monkeypatch.setattr("pypdf.PdfReader", _FakeReader)
        out = _extract(b"%PDF-ignored", max_pages=10, max_chars=10_000, reject_over_cap=True)
        assert out == "good page text"


class TestImageHandling:
    async def test_malformed_image_is_rejected(self):
        # JPEG magic but a truncated/garbage body: the decode fails and the file is refused, never rendered
        with pytest.raises(UploadError) as exc:
            await downscale_image(b"\xff\xd8\xff" + b"\x00" * 64, max_px=512)
        assert "bad_image" in str(exc.value)

    async def test_large_image_is_downscaled_within_bound(self):
        from PIL import Image

        src = io.BytesIO()
        Image.new("RGB", (3000, 2000)).save(src, format="JPEG")
        out = await downscale_image(src.getvalue(), max_px=512)
        with Image.open(io.BytesIO(out)) as img:
            assert max(img.size) <= 512  # longest edge bounded (keeps the vision token cost down)
            assert img.format == "JPEG"


class TestVisionContentBlock:
    def test_pdf_builds_a_document_block_roundtrippable(self):
        block = prepare_vision_document(b"%PDF-data", kind="pdf")
        assert block["type"] == "document"
        assert block["source"]["media_type"] == "application/pdf"
        assert base64.b64decode(block["source"]["data"]) == b"%PDF-data"

    def test_image_builds_a_jpeg_image_block(self):
        block = prepare_vision_document(b"\xff\xd8\xffimg", kind="image")
        assert block["type"] == "image"
        assert block["source"]["media_type"] == "image/jpeg"
        assert base64.b64decode(block["source"]["data"]) == b"\xff\xd8\xffimg"

    def test_unknown_kind_is_refused(self):
        with pytest.raises(UploadError):
            prepare_vision_document(b"data", kind="spreadsheet")
