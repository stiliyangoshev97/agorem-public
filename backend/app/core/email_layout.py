"""Branded transactional email layout: a cream card with the agorem wordmark and a warm-black footer strip.

One shared shell + small builders (heading, paragraph, code box, button, muted note) so every email
(login code, diagnostic code, the assessment, agreements, operator notices) carries the brand: cream
surface, warm-black ink, the wordmark, serif display, and the site's cream/black rhythm. Email-safe:
tables + inline styles, system-font fallbacks (web fonts do not load in most mail clients), so a
serif stack stands in for Cormorant and a sans stack for Inter.

Dark mode: the email declares `color-scheme: light dark` and ships an intentional DARK VARIANT (the
brand's own dark half: ink surface, cream type) via a `<head>` `<style>` media query that overrides by
class with `!important`. The inline styles remain the light default; a dark-mode client renders a clean,
on-brand dark email instead of a muddy auto-invert (the bug this fixes on the Gmail mobile app).
"""

from __future__ import annotations

import html as _html

CREAM = "#F4EEE0"
SAND = "#EAE2D0"
INK = "#1C1813"
MUTED = "#8A8275"
_SANS = "Inter,-apple-system,'Helvetica Neue',Arial,sans-serif"
_SERIF = "'Cormorant Garamond',Georgia,'Times New Roman',serif"

# Dark variant (the cream/black rhythm, inverted; never pure black). Layered by class over the light
# inline defaults, so a colour-scheme-aware client shows an intentional dark email rather than inverting.
_HEAD_STYLE = (
    "<style>"
    ":root{color-scheme:light dark;supported-color-schemes:light dark;}"
    "@media (prefers-color-scheme:dark){"
    ".em-ground{background:#100D0A!important;}"
    ".em-card{background:#1C1813!important;border-color:rgba(244,238,224,0.12)!important;}"
    ".em-wordmark,.em-h,.em-p,.em-body{color:#F4EEE0!important;}"
    ".em-rule{background:rgba(244,238,224,0.14)!important;}"
    ".em-muted{color:rgba(244,238,224,0.55)!important;}"
    ".em-panel{background:#F4EEE0!important;}"
    ".em-panel-text{color:#1C1813!important;}"
    ".em-footer{background:#26211B!important;color:rgba(244,238,224,0.7)!important;}"
    ".em-footer-link{color:rgba(244,238,224,0.85)!important;}"
    "}"
    "</style>"
)

_FOOTER = "Agorem. Ready-made tools for the work you keep repeating."


def heading(text: str) -> str:
    return (
        f'<h1 class="em-h" style="font-family:{_SERIF};font-size:27px;font-weight:600;line-height:1.2;'
        f'color:{INK};margin:0 0 14px;">{_html.escape(text)}</h1>'
    )


def serif_line(text: str) -> str:
    return (
        f'<p class="em-h" style="font-family:{_SERIF};font-size:21px;line-height:1.25;color:{INK};'
        f'margin:6px 0 14px;">{_html.escape(text)}</p>'
    )


def paragraph(text: str) -> str:
    return f'<p class="em-p" style="margin:0 0 14px;color:{INK};">{_html.escape(text)}</p>'


def muted(text: str) -> str:
    return f'<p class="em-muted" style="margin:18px 0 0;color:{MUTED};font-size:13px;line-height:1.6;">{_html.escape(text)}</p>'


def code_box(code: str) -> str:
    """The 6-digit code in an ink panel, cream type (the cream/black rhythm), and unmissable."""
    return (
        f'<div class="em-panel" style="margin:24px 0;padding:18px 24px;background:{INK};border-radius:10px;text-align:center;">'
        f'<span class="em-panel-text" style="font-family:{_SANS};font-size:30px;font-weight:600;letter-spacing:10px;'
        f'color:{CREAM};">{_html.escape(code)}</span></div>'
    )


def button(href: str, label: str) -> str:
    return (
        f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:26px 0;"><tr>'
        f'<td class="em-panel" style="background:{INK};border-radius:8px;">'
        f'<a class="em-panel-text" href="{_html.escape(href, quote=True)}" style="display:inline-block;padding:13px 26px;'
        f'font-family:{_SANS};font-size:15px;font-weight:500;color:{CREAM};text-decoration:none;">'
        f"{_html.escape(label)}</a></td></tr></table>"
    )


def shell(body_html: str, *, preheader: str = "") -> str:
    """Wrap inner content in the branded card: sand ground, cream card, wordmark header, ink footer.

    Ships both a light default (inline styles) and an intentional dark variant (the `<head>` style media
    query), so dark-mode clients render an on-brand dark email instead of force-inverting the palette.
    """
    pre = (
        f'<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{_html.escape(preheader)}</div>'
        if preheader
        else ""
    )
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light dark">'
        '<meta name="supported-color-schemes" content="light dark">'
        f"{_HEAD_STYLE}</head>"
        f'<body class="em-ground" style="margin:0;padding:0;background:{SAND};">{pre}'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="em-ground" style="background:{SAND};">'
        '<tr><td align="center" style="padding:32px 16px;">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="em-card" '
        f'style="max-width:560px;background:{CREAM};border:1px solid rgba(28,24,19,0.10);border-radius:16px;overflow:hidden;">'
        '<tr><td style="padding:28px 32px 0 32px;">'
        f'<span class="em-wordmark" style="font-family:{_SERIF};font-size:26px;font-weight:600;color:{INK};">agorem</span>'
        '<div class="em-rule" style="height:1px;background:rgba(28,24,19,0.10);margin:18px 0 0 0;"></div></td></tr>'
        f'<tr><td class="em-body" style="padding:24px 32px 30px 32px;font-family:{_SANS};font-size:15px;line-height:1.62;color:{INK};">'
        f"{body_html}</td></tr>"
        f'<tr><td class="em-footer" style="background:{INK};padding:20px 32px;font-family:{_SANS};font-size:12px;line-height:1.6;'
        'color:rgba(244,238,224,0.65);">'
        f"{_html.escape(_FOOTER)}<br>"
        '<a class="em-footer-link" href="https://agorem.app" style="color:rgba(244,238,224,0.85);text-decoration:none;">agorem.app</a>'
        "</td></tr></table></td></tr></table></body></html>"
    )
