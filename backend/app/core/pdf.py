"""Server-side PDF work: render the executed-copy HTML, and stamp a placed signature onto a PDF.

Two concerns, both off the event loop under a wall-clock cap:
  * `render_pdf(html)` — WeasyPrint renders the frozen agreement HTML (the eIDAS evidence page, and the
    legacy operator HTML document) to PDF bytes. One guarded entry point over a swappable backend with a
    fake-injection seam so the smoke scripts render no real PDF and run fully offline; `weasyprint` is
    imported lazily, so the app boots without it (the smoke injects a fake).
  * `stamp_signature(canonical, placements, png, annotations)` — draws the owner's placed signature image
    AND any free-text notes the signer typed (real text, a core font, in the ink colour) onto the canonical
    PDF at normalised coordinates (the AI Agreements on-document signing). `reportlab` builds a per-page
    overlay, `pypdf` merges it onto the page. Both are pure-Python + offline (no network, no system libs),
    so the smoke exercises the real stamper; they are imported lazily so boot needs neither.

The coordinate contract (see SPEC Feature: AI Agreements §5): a placement is `{page, x, y, w, h}` as
fractions of the VISIBLE page in `0..1` with a top-left origin (what the browser PDF viewer shows). The
stamper bakes any `/Rotate` into the page content (`transfer_rotation_to_content`) so the page coordinate
system equals the visible one, then maps the box to PDF user space with the y-axis flip and the MediaBox
origin, so the mark lands exactly where the owner placed it on any page size, offset, or rotation.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import sys
from typing import Any

logger = logging.getLogger(__name__)

_RENDER_TIMEOUT = 30.0  # wall-clock cap per PDF render
_STAMP_TIMEOUT = 20.0   # wall-clock cap for the signature overlay + merge (CPU-bound, off the loop)

# Free-text annotation rendering (a shared contract with the browser preview, see SPEC §5/§7): the note's
# font em-size is a fixed fraction of its placement box height, so what the signer places equals what the
# server stamps. Drawn in warm-black ink (#1C1813), never pure black. The font is a bundled Unicode TTF
# (DejaVu Sans: Latin + Cyrillic + Greek) so a note in any of those scripts renders; the core base-14 fonts
# (Helvetica) cover only Latin-1, which made a Cyrillic note box into empty squares.
_INK_RGB = (0x1C / 255.0, 0x18 / 255.0, 0x13 / 255.0)
_ANNOTATION_FONT_FILL = 0.82  # text em-size as a fraction of the placement box height
_ANNOTATION_FONT_MIN = 4.0
_ANNOTATION_FONT_MAX = 96.0

_UNICODE_FONT_NAME = "DejaVuSans"
_UNICODE_FONT_PATH = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts", "DejaVuSans.ttf")
_FALLBACK_FONT = "Helvetica"  # only if the bundled TTF cannot load; Latin still renders, non-Latin would box
_unicode_font_ready: bool | None = None


def _annotation_font() -> str:
    """Register the bundled Unicode TTF once and return its name, so stamped notes render Cyrillic and Greek
    as well as Latin. Falls back to a core font only if the TTF cannot be loaded (so a missing asset never
    breaks signing; Latin notes still stamp). reportlab registers fonts process-globally, so this is cached."""
    global _unicode_font_ready
    if _unicode_font_ready is None:
        try:
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont

            pdfmetrics.registerFont(TTFont(_UNICODE_FONT_NAME, _UNICODE_FONT_PATH))
            _unicode_font_ready = True
        except Exception:  # noqa: BLE001 — fall back to a core font; signing must never fail on a font
            logger.warning("Unicode stamp font unavailable (%s); falling back to %s", _UNICODE_FONT_PATH, _FALLBACK_FONT)
            _unicode_font_ready = False
    return _UNICODE_FONT_NAME if _unicode_font_ready else _FALLBACK_FONT


def _ensure_macos_lib_path() -> None:
    """macOS: WeasyPrint's native libs (pango/cairo, via Homebrew) are not on dyld's default search
    path, so point DYLD_FALLBACK_LIBRARY_PATH at the Homebrew lib dir before the first import. dyld
    honours a value set before the first dlopen in the process. No-op off macOS / when already set."""
    if sys.platform != "darwin":
        return
    parts = [p for p in os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "").split(":") if p]
    for lib_dir in ("/opt/homebrew/lib", "/usr/local/lib"):  # Apple Silicon, then Intel
        if os.path.isdir(lib_dir) and lib_dir not in parts:
            parts.append(lib_dir)
    if parts:
        os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = ":".join(parts)


# ───────────────────────────────────────────────────────────────────
# Backend — WeasyPrint (HTML -> PDF)
# ───────────────────────────────────────────────────────────────────
class _WeasyPrintBackend:
    mode = "weasyprint"

    def render(self, html: str) -> bytes:
        _ensure_macos_lib_path()
        try:
            from weasyprint import HTML  # lazy: boot needs no cairo/pango
        except ImportError as exc:
            raise RuntimeError(
                "PDF rendering requires the `weasyprint` package (and system pango/cairo). "
                "Install it (`pip install weasyprint`) + the system libs (`brew install pango` on macOS)."
            ) from exc
        return HTML(string=html).write_pdf()


# ───────────────────────────────────────────────────────────────────
# Backend factory + injection seam (smoke injects a fake here)
# ───────────────────────────────────────────────────────────────────
_backend: Any | None = None


def get_pdf_backend() -> Any:
    """Return the per-process PDF backend (built lazily so boot needs no weasyprint/system libs)."""
    global _backend
    if _backend is None:
        logger.info("PDF client: WeasyPrint backend")
        _backend = _WeasyPrintBackend()
    return _backend


def set_pdf_backend(backend: Any) -> None:
    """Override the backend (smoke scripts inject a deterministic offline FakePdfBackend)."""
    global _backend
    _backend = backend


def reset_pdf_client() -> None:
    global _backend
    _backend = None


# ───────────────────────────────────────────────────────────────────
# Guarded entry point
# ───────────────────────────────────────────────────────────────────
async def render_pdf(html: str, *, timeout: float = _RENDER_TIMEOUT) -> bytes:
    """Render an HTML document to PDF bytes off the event loop, under a wall-clock cap."""
    backend = get_pdf_backend()
    return await asyncio.wait_for(asyncio.to_thread(backend.render, html), timeout=timeout)


# ───────────────────────────────────────────────────────────────────
# Signature stamping (reportlab overlay + pypdf merge) — the placed signature
# ───────────────────────────────────────────────────────────────────
def _placement_box(placement: dict, x0: float, y0: float, width: float, height: float) -> tuple[float, float, float, float]:
    """Map a normalised placement (top-left origin, fractions of the page) to a PDF box in user space.

    Returns (left, bottom, box_width, box_height) in points. The y-axis flip turns the top-left `y` into a
    bottom-left origin; `x0`/`y0` carry a non-zero MediaBox origin so the mark lands correctly there too.
    """
    box_w = float(placement["w"]) * width
    box_h = float(placement["h"]) * height
    left = x0 + float(placement["x"]) * width
    bottom = y0 + (1.0 - float(placement["y"]) - float(placement["h"])) * height
    return left, bottom, box_w, box_h


def _draw_annotation(overlay: Any, annotation: dict, x0: float, y0: float, width: float, height: float) -> None:
    """Draw one free-text note as real text inside its placement box (the signer's own typed words).

    The font em-size is `_ANNOTATION_FONT_FILL` of the box height (the browser preview uses the same
    contract), clamped, then reduced to fit the box width if the string would overrun it; the baseline is
    centred vertically within the box. Drawn in the warm-black ink colour in a standard core font.
    """
    from reportlab.pdfbase.pdfmetrics import stringWidth

    text = str(annotation.get("text", ""))
    if not text:
        return
    font = _annotation_font()
    left, bottom, box_w, box_h = _placement_box(annotation, x0, y0, width, height)
    size = max(_ANNOTATION_FONT_MIN, min(_ANNOTATION_FONT_MAX, box_h * _ANNOTATION_FONT_FILL))
    text_w = stringWidth(text, font, size)
    if box_w > 0 and text_w > box_w:
        size = max(_ANNOTATION_FONT_MIN, size * box_w / text_w)
    baseline = bottom + (box_h - size) / 2.0 + size * 0.21  # rough vertical centring within the box
    overlay.setFont(font, size)
    overlay.setFillColorRGB(*_INK_RGB)
    overlay.drawString(left, baseline, text)


def _stamp_signature_sync(
    canonical_pdf: bytes, placements: list[dict], signature_png: bytes | None, annotations: list[dict]
) -> bytes:
    """Draw the signature image at each placement, and each free-text note as real text, on the canonical
    PDF (sync; run in a worker thread). One overlay per touched page, merged via pypdf."""
    from pypdf import PdfReader, PdfWriter
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas as rl_canvas

    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(canonical_pdf)))

    sig_by_page: dict[int, list[dict]] = {}
    if signature_png:
        for placement in placements:
            sig_by_page.setdefault(int(placement["page"]), []).append(placement)
    ann_by_page: dict[int, list[dict]] = {}
    for annotation in annotations:
        ann_by_page.setdefault(int(annotation["page"]), []).append(annotation)

    image = ImageReader(io.BytesIO(signature_png)) if signature_png else None
    page_count = len(writer.pages)

    for page_index in sorted(set(sig_by_page) | set(ann_by_page)):
        if page_index < 0 or page_index >= page_count:
            continue  # validated upstream; defensive
        page = writer.pages[page_index]
        # Bake any /Rotate into the content so the page coordinate system equals the visible page the
        # owner placed the signature on (no manual rotation math afterwards).
        try:
            page.transfer_rotation_to_content()
        except Exception:  # noqa: BLE001 — odd page / older pypdf: fall back to the raw MediaBox
            logger.debug("transfer_rotation_to_content failed on page %d; using raw MediaBox", page_index)
        box = page.mediabox
        x0, y0 = float(box.left), float(box.bottom)
        width, height = float(box.width), float(box.height)

        overlay_buf = io.BytesIO()
        overlay = rl_canvas.Canvas(overlay_buf, pagesize=(x0 + width, y0 + height))
        if image is not None:
            for placement in sig_by_page.get(page_index, []):
                left, bottom, box_w, box_h = _placement_box(placement, x0, y0, width, height)
                overlay.drawImage(
                    image, left, bottom, width=box_w, height=box_h,
                    preserveAspectRatio=True, anchor="c", mask="auto",
                )
        for annotation in ann_by_page.get(page_index, []):
            _draw_annotation(overlay, annotation, x0, y0, width, height)
        overlay.save()
        overlay_buf.seek(0)
        page.merge_page(PdfReader(overlay_buf).pages[0])

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


async def stamp_signature(
    canonical_pdf: bytes,
    placements: list[dict],
    signature_png: bytes | None,
    annotations: list[dict] | None = None,
    *,
    timeout: float = _STAMP_TIMEOUT,
) -> bytes:
    """Stamp the placed signature and the signer's free-text notes onto the canonical PDF off the event
    loop, under a wall-clock cap.

    The canonical bytes are never mutated in place; a fresh PDF is returned. If there is neither a placed
    signature (`placements` + `signature_png`) nor any annotation, the canonical bytes are returned
    unchanged.
    """
    annotations = annotations or []
    has_signature = bool(placements and signature_png)
    if not has_signature and not annotations:
        return canonical_pdf
    return await asyncio.wait_for(
        asyncio.to_thread(_stamp_signature_sync, canonical_pdf, placements or [], signature_png, annotations),
        timeout=timeout,
    )
