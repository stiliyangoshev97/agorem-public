"""Hardened document upload: verify the true type by content, cap size + pages, extract text server-side.

Two upload surfaces, both hardened the same way (the server never trusts the declared content type):
- AI Agreements: PDF only (`verify_pdf` + `extract_pdf_text`).
- Knowledge Assistant: PDF or Word `.docx` (`extract_uploaded_document`), both prose.

The bytes are read in bounded chunks (aborting before a full read once the size cap is passed), the true
type is checked by content (`%PDF-` magic + `python-magic` MIME for PDF; the DOCX zip/OOXML MIME for
`.docx`), and only the text layer is extracted. SVG, HTML, executables, images, spreadsheets, and legacy
`.doc` never pass. A file is stored as text (the bytes are not rendered); the parse + extract run off the
event loop under a tight wall-clock cap with an overall char cap, so a zip/CPU-bomb or a huge document
cannot hang the worker. See SPEC Security §2c + Feature: Knowledge Assistant §3.
"""

from __future__ import annotations

import asyncio
import base64
import concurrent.futures
import functools
import io
import logging
import re

from fastapi import UploadFile

logger = logging.getLogger(__name__)

_PARSE_TIMEOUT = 15.0          # wall-clock cap for a pypdf parse / extract (CPU-bound, off the loop)
_READ_CHUNK = 64 * 1024
_MAGIC_HEAD = 4096            # bytes handed to libmagic for sniffing


class UploadError(Exception):
    """An upload failed verification. The controller maps this to a 422 with a calm message."""


def detect_mime(data: bytes) -> str:
    """True content type from the bytes (libmagic). A seam the smoke can replace with a fake detector."""
    try:
        import magic  # lazy: the app boots without libmagic; only an actual upload needs it
    except ImportError as exc:  # pragma: no cover - environment/config error
        raise RuntimeError(
            "PDF upload verification requires `python-magic` + system libmagic "
            "(`brew install libmagic` on macOS, `apt-get install libmagic1` on Debian)."
        ) from exc
    return magic.from_buffer(data, mime=True)


def safe_filename(name: str | None) -> str:
    """Strip path components, traversal, null bytes, and control chars; never used as a storage path."""
    base = (name or "").replace("\x00", "").split("/")[-1].split("\\")[-1].strip()
    base = re.sub(r"[\x00-\x1f]", "", base)
    base = re.sub(r"\s+", " ", base)[:120]
    return base or "document.pdf"


async def read_capped(upload: UploadFile, *, max_bytes: int) -> bytes:
    """Read the upload in bounded chunks, aborting BEFORE a full read once the size cap is exceeded."""
    buf = bytearray()
    while True:
        chunk = await upload.read(_READ_CHUNK)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise UploadError("file_too_large")
    if not buf:
        raise UploadError("empty_file")
    return bytes(buf)


def _verify_and_count(data: bytes, *, max_pages: int) -> int:
    """Sync (run in a thread): magic + pypdf parse, reject encrypted, return the page count."""
    if len(data) < 5 or not data.startswith(b"%PDF-"):
        raise UploadError("not_a_pdf")
    mime = detect_mime(data[:_MAGIC_HEAD])
    if mime != "application/pdf":
        raise UploadError("not_a_pdf")  # SVG/HTML/exe/DOCX/images never pass

    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
    except (PdfReadError, Exception) as exc:  # noqa: BLE001 — any parse failure is a bad/hostile file
        raise UploadError("corrupt_pdf") from exc
    if reader.is_encrypted:
        raise UploadError("encrypted_pdf")  # no empty-password decrypt attempt
    page_count = len(reader.pages)
    if page_count < 1:
        raise UploadError("empty_pdf")
    if page_count > max_pages:
        raise UploadError("too_many_pages")
    return page_count


def _extract(data: bytes, *, max_pages: int, max_chars: int, reject_over_cap: bool) -> str:
    """Sync (run in a thread): pypdf text extract with an incremental per-page + overall char cap. When
    `reject_over_cap` is True an over-cap document is refused (UploadError 'source_too_long'); both the
    Knowledge Assistant AND Understand and Sign refuse an over-cap document (accept-or-reject, never a
    partial read). When False it is truncated to max_chars (used only by the dev eval harness)."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
    except (PdfReadError, Exception) as exc:  # noqa: BLE001
        raise UploadError("corrupt_pdf") from exc
    parts: list[str] = []
    total = 0
    for page in reader.pages[:max_pages]:
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001 — a single bad page never aborts the whole extract
            text = ""
        if not text:
            continue
        parts.append(text)
        total += len(text)
        if total > max_chars:
            if reject_over_cap:
                raise UploadError("source_too_long")  # over the cap: refuse, ask the owner to split it
            break  # truncate: read no further, return the first max_chars
    joined = "\n\n".join(parts).strip()
    if not joined:
        raise UploadError("no_text_layer")  # a scanned image PDF: refuse, never guess a review
    return joined if reject_over_cap else joined[:max_chars]


async def verify_pdf(data: bytes, *, max_pages: int) -> int:
    """Verify the bytes are a real, non-encrypted PDF within the page cap; return the page count."""
    return await asyncio.wait_for(
        asyncio.to_thread(_verify_and_count, data, max_pages=max_pages), timeout=_PARSE_TIMEOUT
    )


async def extract_pdf_text(data: bytes, *, max_pages: int, max_chars: int) -> str:
    """Extract the PDF text layer off the event loop. A contract whose text exceeds `max_chars` is REFUSED
    (UploadError 'source_too_long'), never silently truncated: Understand and Sign accepts or rejects a file,
    so it never reviews only part of a contract and presents it as the whole (changed 2026-06-20). The cap is
    `aiagreements_doc_max_chars`, which also bounds the per-scan AI cost. Raises UploadError if there is no
    text layer."""
    return await asyncio.wait_for(
        asyncio.to_thread(_extract, data, max_pages=max_pages, max_chars=max_chars, reject_over_cap=True),
        timeout=_PARSE_TIMEOUT,
    )


# ── DOCX + unified document extraction (the Knowledge Assistant accepts PDF or Word .docx) ──
# A .docx is detected by its ZIP magic bytes in _extract_document_sync (libmagic can't sniff a zip from the
# head), and validated by python-docx. This constant is the declared content-type the frontend sends.
_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _extract_docx_sync(data: bytes, *, max_chars: int, reject_over_cap: bool) -> str:
    """Sync (run in a thread): pull the prose out of a .docx (paragraphs + table cells), capped. Over the
    cap: refuse ('source_too_long') when reject_over_cap, else truncate to max_chars."""
    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError

    try:
        document = Document(io.BytesIO(data))
    except (PackageNotFoundError, Exception) as exc:  # noqa: BLE001 — any parse failure is a bad/hostile file
        raise UploadError("corrupt_docx") from exc

    parts: list[str] = []
    total = 0
    over = False
    for paragraph in document.paragraphs:
        text = (paragraph.text or "").strip()
        if not text:
            continue
        parts.append(text)
        total += len(text)
        if total > max_chars:
            over = True
            break
    if not over:
        for table in document.tables:
            for row in table.rows:
                cells = [(c.text or "").strip() for c in row.cells]
                line = " | ".join(c for c in cells if c)
                if not line:
                    continue
                parts.append(line)
                total += len(line)
                if total > max_chars:
                    over = True
                    break
            if over:
                break
    if over and reject_over_cap:
        raise UploadError("source_too_long")  # over the cap: refuse, ask the owner to split it
    joined = "\n\n".join(parts).strip()
    if not joined:
        raise UploadError("no_text_layer")  # an empty / image-only doc: refuse, never guess
    return joined if reject_over_cap else joined[:max_chars]


def _extract_document_sync(
    data: bytes, *, max_pages: int, max_chars: int, reject_over_cap: bool
) -> tuple[str, str]:
    """Sync (run in a thread): detect the true type (PDF or DOCX), extract text. Returns (kind, text).

    Only PDF and DOCX pass. Anything else (SVG, HTML, executables, images, spreadsheets, legacy `.doc`,
    plain zips that are not a .docx) raises UploadError('unsupported_type'). The declared name is ignored.
    `reject_over_cap` refuses an over-cap document instead of truncating it (see _extract).
    """
    if len(data) >= 5 and data.startswith(b"%PDF-"):
        mime = detect_mime(data[:_MAGIC_HEAD])
        if mime != "application/pdf":
            raise UploadError("unsupported_type")
        _verify_and_count(data, max_pages=max_pages)  # reject encrypted / over-page / corrupt
        return "pdf", _extract(data, max_pages=max_pages, max_chars=max_chars, reject_over_cap=reject_over_cap)

    # A .docx is a ZIP container: it starts with the ZIP local-file-header magic ("PK\x03\x04"). libmagic
    # cannot identify a zip from only the head bytes (the zip central directory sits at the END of the file,
    # past _MAGIC_HEAD), so detect_mime(head) returns octet-stream for a real .docx. The reliable signal is
    # the magic bytes, and python-docx is the real validator: a non-Word zip (e.g. an .xlsx) fails to open
    # and is refused as corrupt_docx, so only a genuine Word document passes.
    if data.startswith(b"PK\x03\x04"):
        return "docx", _extract_docx_sync(data, max_chars=max_chars, reject_over_cap=reject_over_cap)

    raise UploadError("unsupported_type")  # SVG/HTML/executables/images/legacy .doc/anything not a PDF or .docx


async def extract_uploaded_document(
    data: bytes, *, max_pages: int, max_chars: int
) -> tuple[str, str]:
    """Detect + extract a PDF or DOCX off the event loop, capped. Returns (kind, text); raises UploadError
    for an unsupported type, a document with no readable text, or one over the char cap (source_too_long:
    the Knowledge Assistant refuses an over-cap source so the owner splits it, never a silent half-read).
    The wall-clock cap bounds CPU/zip bombs."""
    return await asyncio.wait_for(
        asyncio.to_thread(
            _extract_document_sync, data, max_pages=max_pages, max_chars=max_chars, reject_over_cap=True
        ),
        timeout=_PARSE_TIMEOUT,
    )


# ── Vision documents (Invoices to Spreadsheet): PDF + photos, read by Claude's own vision ──
# This surface reads documents, not prose: a PDF (read as a multimodal document block, page images + text)
# or a photo/scan (JPEG/PNG/WebP/HEIC). The true type is checked by content; spreadsheets, SVG, HTML,
# executables, .docx, and plain text are refused. A photo is downscaled server-side before the read so a
# normal phone photo never bounces and the image-token cost stays bounded. The bytes are never rendered as
# active content; they only build the vision content block.
#
# Decode memory is bounded three ways (a 512 MB instance died to ONE 48 MP photo before this):
# a per-format pixel cap is checked on the header BEFORE any pixel is allocated (the byte-size cap cannot
# do this: a 1.3 MB smooth JPEG decodes to 250+ MB), JPEGs decode pre-shrunk via draft(), and decodes run
# on a dedicated single-thread pool so two large photos can never stack their peaks.
#
# The cap is per format because decode cost per pixel differs by ~8x (peaks measured on the real
# function): a JPEG decodes pre-shrunk via draft (48 MP -> ~97 MB), a PNG decodes in full at ~5 B/px
# (48 MP -> ~270 MB), libheif decodes HEIC at ~12 B/px with NO reduced-scale mode (48 MP -> ~578 MB, the
# exact photo class that OOM-killed production), and libwebp is the worst at ~19 B/px (Pillow routes
# every WebP through WebPAnimDecoder, which fills TWO full RGBA canvases; a 15.6 MP WebP measured
# +304 MB, a 48 MP one +559-693 MB, and a solid lossless 48 MP WebP is under 2 KB on disk, so the byte
# cap never sees it coming). Every default phone photo passes its format's cap (a 48 MP iPhone JPEG,
# the 24 MP iPhone default HEIF; cameras do not shoot WebP, so real WebP uploads are screenshots and
# web images far under 12 MP); only oversized ORIGINALS (a 48 MP HEIF Max, an unrealistically large
# WebP) are refused, calmly and pre-charge, because no cap that admits them can fit in 512 MB.
_IMAGE_MAX_PIXELS: dict[str, int] = {
    "JPEG": 60_000_000,
    "MPO": 60_000_000,  # multi-picture JPEG (Samsung/iPhone motion or depth shots); draft applies too
    "PNG": 50_000_000,
    "WEBP": 12_000_000,
    "HEIF": 26_000_000,
}
_IMAGE_MAX_PIXELS_FALLBACK = 12_000_000  # an exotic format Pillow names differently: assume the worst rate

# All decodes run on this pool: at most ONE ever executes, so peaks cannot stack. A pool of one, not a
# semaphore around wait_for: a timed-out decode thread cannot be cancelled and keeps holding hundreds of
# MB, and a semaphore releases at the timeout, admitting the next decode BESIDE the zombie; in the pool
# the next decode QUEUES BEHIND it instead, and a task still queued when its cap fires cancels cleanly.
_DECODE_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="img-decode")

_IMAGE_BRANDS_HEIF = (
    b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"heim", b"heis", b"hevm", b"hevs", b"heif",
)


def _detect_image_type(data: bytes) -> str | None:
    """The true image type by magic bytes (JPEG/PNG/WebP/HEIC), or None. SVG/HTML/executables never match."""
    if len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[4:8] == b"ftyp" and data[8:12] in _IMAGE_BRANDS_HEIF:
        return "heic"
    return None


def detect_vision_kind(data: bytes) -> str:
    """Classify an Invoices to Spreadsheet upload as 'pdf' or 'image' by content, or refuse it.

    A PDF is the `%PDF-` magic confirmed by libmagic; an image is one of the four photo/scan formats by
    magic bytes. Anything else (a spreadsheet, SVG, HTML, executable, .docx, or plain text) raises
    UploadError('unsupported_type'). The declared filename is never trusted.
    """
    if len(data) >= 5 and data.startswith(b"%PDF-"):
        if detect_mime(data[:_MAGIC_HEAD]) != "application/pdf":
            raise UploadError("unsupported_type")
        return "pdf"
    if _detect_image_type(data) is not None:
        return "image"
    raise UploadError("unsupported_type")


def _downscale_image_sync(data: bytes, *, max_px: int) -> bytes:
    """Sync (run in a thread): decode the photo, shrink the longest edge to `max_px`, honor its EXIF
    orientation, and re-encode as a clean RGB JPEG. Registers the HEIC opener so an iPhone photo decodes.
    A decode failure (a truncated/hostile image) raises UploadError('bad_image'); never rendered.

    The order is memory-critical and must stay downscale-first: `Image.open` reads only the header (true
    dimensions for free, HEIC included), the pixel cap rejects an oversized photo before ANY pixel is
    allocated, `draft` makes a JPEG decode already reduced, and only THEN does the full decode happen
    inside `thumbnail`. Transpose + convert run on the small image. The old transpose/convert-first order
    materialised two full-resolution copies (a 48 MP photo cost ~760 MB and OOM-killed a 512 MB instance).
    """
    try:
        import pillow_heif  # optional: registers the HEIC/HEIF opener with Pillow

        pillow_heif.register_heif_opener()
    except Exception:  # noqa: BLE001 — HEIC support is best-effort; JPEG/PNG/WebP still decode without it
        pass
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(data)) as img:
            max_pixels = _IMAGE_MAX_PIXELS.get(img.format or "", _IMAGE_MAX_PIXELS_FALLBACK)
            if img.width * img.height > max_pixels:
                raise UploadError("image_too_large")  # header-only check; nothing decoded yet
            img.draft("RGB", (max_px, max_px))  # JPEG: decode at 1/2, 1/4, or 1/8 scale; no-op elsewhere
            if img.mode in ("P", "1"):
                img = img.convert("RGB")  # palette/bilevel resize is forced to NEAREST; convert first
            img.thumbnail((max_px, max_px))     # in place, keeps aspect ratio, only ever shrinks
            img = ImageOps.exif_transpose(img)  # a sideways phone photo reads upright (EXIF survives)
            img = img.convert("RGB")            # drop alpha/grayscale; the read needs none of it
            out = io.BytesIO()
            img.save(out, format="JPEG", quality=85, optimize=True)
            return out.getvalue()
    except UploadError:
        raise
    except Image.DecompressionBombError as exc:  # Pillow's own ceiling (~178 MP) fires inside open()
        raise UploadError("image_too_large") from exc
    except Exception as exc:  # noqa: BLE001 — any decode/encode failure is a bad/hostile image
        raise UploadError("bad_image") from exc


async def downscale_image(data: bytes, *, max_px: int) -> bytes:
    """Downscale + normalise a photo to a bounded RGB JPEG off the event loop, under a wall-clock cap.
    Decodes are serialised process-wide on _DECODE_POOL (see its comment): concurrent uploads queue for a
    second or two instead of stacking decode peaks, and the serialisation holds even when this timeout
    fires mid-decode (the caller gets a per-file 'upload_timeout' rejection; later decodes queue behind
    the still-running thread rather than beside it)."""
    loop = asyncio.get_running_loop()
    return await asyncio.wait_for(
        loop.run_in_executor(_DECODE_POOL, functools.partial(_downscale_image_sync, data, max_px=max_px)),
        timeout=_PARSE_TIMEOUT,
    )


def prepare_vision_document(data: bytes, *, kind: str) -> dict:
    """Build the Anthropic content block for a prepared document: a PDF as a base64 document block, a
    (already downscaled) photo as a base64 image block (image/jpeg). Raises for an unknown kind."""
    b64 = base64.b64encode(data).decode("ascii")
    if kind == "pdf":
        return {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}}
    if kind == "image":
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}
    raise UploadError("unsupported_type")
