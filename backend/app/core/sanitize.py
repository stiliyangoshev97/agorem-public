"""Text/HTML sanitisation. User text is stored/rendered as plain text; agreement HTML uses a narrow allowlist."""

from __future__ import annotations

import unicodedata

import nh3

# Tags permitted in operator-authored agreement bodies (no script/iframe/style/event handlers).
_AGREEMENT_TAGS = {
    "p", "br", "hr", "h1", "h2", "h3", "h4", "strong", "em", "u",
    "ul", "ol", "li", "blockquote", "table", "thead", "tbody", "tr", "th", "td", "a",
}
_AGREEMENT_ATTRS = {"a": {"href", "title"}}


def _strip_control_chars(text: str) -> str:
    """Drop control characters except newline and tab."""
    return "".join(c for c in text if c in ("\n", "\t") or unicodedata.category(c)[0] != "C")


def sanitize_text(text: str | None) -> str:
    """For ANY user-supplied text: strip all HTML, drop control chars, NFC-normalise, trim.

    The result is safe to store and to render as plain text (links are inert, never clickable).
    """
    if not text:
        return ""
    cleaned = nh3.clean(text, tags=set(), attributes={})  # strip every tag
    cleaned = _strip_control_chars(cleaned)
    return unicodedata.normalize("NFC", cleaned).strip()


def sanitize_agreement_html(html: str) -> str:
    """For operator-authored agreement bodies: keep a narrow structural allowlist, drop everything else."""
    return nh3.clean(html, tags=_AGREEMENT_TAGS, attributes=_AGREEMENT_ATTRS, link_rel="noopener noreferrer")
