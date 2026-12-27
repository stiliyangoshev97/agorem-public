"""Input hygiene: user text is stored/rendered as inert plain text; agreement HTML is a narrow allowlist.

The first line of prompt-injection + XSS defence. These are pure functions, so the behaviour is asserted
exactly (no LLM, no DB).
"""

from __future__ import annotations

from app.core.sanitize import sanitize_agreement_html, sanitize_text


class TestSanitizeText:
    def test_none_and_empty_become_empty_string(self):
        assert sanitize_text(None) == ""
        assert sanitize_text("") == ""

    def test_strips_html_tags_keeps_text(self):
        assert sanitize_text("<b>hello</b> world") == "hello world"

    def test_script_tag_and_content_removed_word_after_survives(self):
        out = sanitize_text("<script>alert('x')</script>safe")
        assert "<" not in out and ">" not in out
        assert "alert" not in out  # nh3 drops script element CONTENT, not only the tag
        assert "safe" in out

    def test_no_angle_brackets_survive(self):
        out = sanitize_text("<img src=x onerror=alert(1)>caption")
        assert "<" not in out and ">" not in out
        assert "onerror" not in out

    def test_drops_control_chars_keeps_newline_and_tab(self):
        out = sanitize_text("a\x00b\x07c\nline\tcol")
        assert "\x00" not in out and "\x07" not in out
        assert out == "abc\nline\tcol"

    def test_nfc_normalises_decomposed_sequence(self):
        # "e" + combining acute accent collapses to the single precomposed "é".
        assert sanitize_text("é") == "é"

    def test_trims_surrounding_whitespace(self):
        assert sanitize_text("   padded   ") == "padded"

    def test_plain_text_passes_through_unchanged(self):
        assert sanitize_text("We read your document and explain it in plain English.") == (
            "We read your document and explain it in plain English."
        )


class TestSanitizeAgreementHtml:
    def test_keeps_allowlisted_structural_tags(self):
        out = sanitize_agreement_html("<p>A clause.</p><strong>bold</strong>")
        assert "<p>" in out and "<strong>" in out

    def test_drops_script_tag_keeps_safe_body(self):
        out = sanitize_agreement_html("<script>steal()</script><p>ok</p>")
        assert "<script" not in out.lower()
        assert "<p>ok</p>" in out

    def test_strips_event_handlers_keeps_href_adds_rel(self):
        out = sanitize_agreement_html('<a href="https://x.test" onclick="evil()">link</a>')
        assert "onclick" not in out
        assert 'href="https://x.test"' in out
        assert "noopener noreferrer" in out  # the FULL link_rel policy (both values), not just one

    def test_drops_non_allowlisted_tag_keeps_inner_text(self):
        out = sanitize_agreement_html("<div><p>inside</p></div>")
        assert "<div" not in out
        assert "<p>inside</p>" in out

    def test_drops_iframe_and_style(self):
        out = sanitize_agreement_html('<iframe src="x"></iframe><style>*{}</style><p>body</p>')
        assert "<iframe" not in out.lower() and "<style" not in out.lower()
        assert "<p>body</p>" in out
