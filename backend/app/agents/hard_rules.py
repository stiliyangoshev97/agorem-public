"""Voice verification gate for client-facing agent text: the agents are verified, not just generated.

Two halves:
  1. `check_client_output` — detects violations (price, guarantee, hype/AI-tells, exclamation marks,
     em/en/double dashes, build-up openers). A violation triggers ONE corrective re-prompt upstream;
     if it persists, the caller falls back to a safe on-voice template.
  2. `sanitize_voice` — a DETERMINISTIC last pass that guarantees the banned characters can never reach
     the client even if the model slips: em/en/bar dashes and double hyphens become natural punctuation,
     number ranges become "X to Y", exclamation marks become periods. Single intra-word hyphens
     ("purpose-built") are preserved because they read human.

The em dash `—` is the single loudest "an AI wrote this" tell; Agorem must never read like a bot.
"""

from __future__ import annotations

import re

# A number adjacent to a currency symbol/word, a per-hour/project rate, or a bare 3+ digit number
# next to a cost word ("costs around 5000") — never allowed. The 3+ digit floor avoids flagging
# legitimate small counts ("7 questions", "10 hours", "5 steps").
_PRICE_RE = re.compile(
    r"(?:[€$£]\s?\d|\d+\s?(?:€|\beur(?:os?)?\b|\busd\b|\bdollars?\b|\bpounds?\b))"
    r"|\bper\s+(?:hour|project|month)\b|\b\d+\s?/\s?(?:hr|hour|month)\b"
    r"|\b(?:cost|costs|price[ds]?|pricing|charge[ds]?|fee|fees|budget|quote[ds]?)\b[^.\n]{0,30}\d{3,}"
    r"|\d{3,}[^.\n]{0,30}\b(?:cost|costs|price|pricing|charge|fee|budget)\b",
    re.IGNORECASE,
)

# Certainty / guarantee language Agorem never uses. "100%" is its own alternative (not inside the word-
# boundary group): a trailing \b after "%" needs a following word char, so "100% certain" would have slipped.
_GUARANTEE_RE = re.compile(
    r"\b(?:guarantee[ds]?|guaranteed|definitely will|certainly will|"
    r"we promise|i promise|risk[- ]free|no doubt|absolutely will)\b"
    r"|\b100\s*%",
    re.IGNORECASE,
)

# Hype + the classic AI tells. The brand's "never says" list plus the usual model giveaways.
_HYPE_RE = re.compile(
    r"\b(revolutionary|game[- ]chang(?:er|ing)|cutting[- ]edge|unlock the power|"
    r"unlock(?:ing)? the potential|delve|moreover|furthermore|seamless(?:ly)?|"
    r"leverage|harness the power|in today's (?:fast[- ]paced|digital) world|"
    r"navigat(?:e|ing) the (?:landscape|complexities)|it's worth noting|"
    r"rest assured|elevate your|supercharge|effortless(?:ly)?)\b",
    re.IGNORECASE,
)

# The banned dash characters: em, en, horizontal bar, and the ASCII double hyphen.
_DASH_RE = re.compile(r"[—–―]|--")

# Legal over-claim: language the contract product must never use. It reads/flags a document; it never
# asserts the document is binding/valid/enforceable, never says the reader is protected, never tells them
# whether to sign, and never claims to give legal advice. Checked on the agent's OWN fields only
# (never on a verbatim clause excerpt, where such words may legitimately appear in the contract text).
_LEGAL_OVERCLAIM_RE = re.compile(
    r"\b(legally\s+binding|legally\s+valid|legally\s+enforceable|enforceable\s+in\s+court|"
    r"holds?\s+up\s+in\s+court|iron[- ]?clad|air[- ]?tight|fully\s+protect(?:s|ed)?|"
    r"you\s+are\s+(?:fully\s+)?protected|you\s+are\s+covered|this\s+(?:protects|guarantees|ensures)\s+you|"
    r"legal\s+advice|you\s+should\s+sign|you\s+must\s+sign|do\s+not\s+sign|don'?t\s+sign|safe\s+to\s+sign)\b",
    re.IGNORECASE,
)

# Bottom-up openers that bury the conclusion (Pyramid soft-check on the first sentence).
_PYRAMID_BAD_OPENERS = (
    "first", "to start", "let me start", "before i", "before we", "before anything",
    "before you", "i began", "i started", "initially", "let's begin", "step one",
    "step 1", "so,", "there are a few", "there are two", "there are a couple",
)


def contains_price(text: str) -> bool:
    return bool(_PRICE_RE.search(text or ""))


def contains_guarantee(text: str) -> bool:
    return bool(_GUARANTEE_RE.search(text or ""))


def contains_hype(text: str) -> bool:
    return bool(_HYPE_RE.search(text or ""))


def contains_dash(text: str) -> bool:
    """True if any banned dash (em `—`, en `–`, bar `―`, or `--`) is present."""
    return bool(_DASH_RE.search(text or ""))


def contains_legal_overclaim(text: str) -> bool:
    """True if the text makes a legal claim the contract product must never make (binding/valid/protected/
    enforceable, telling the reader whether to sign, or claiming to give legal advice)."""
    return bool(_LEGAL_OVERCLAIM_RE.search(text or ""))


def contains_exclamation(text: str) -> bool:
    return "!" in (text or "")


def pyramid_violates(text: str) -> bool:
    """True if the opening reads as build-up rather than a conclusion-first statement.

    The opener must be a standalone token (followed by space/punctuation/end), so a real
    conclusion that happens to start with "Firstly" or "First-rate" is not flagged.
    """
    head = (text or "").lstrip()[:120].lower()
    for opener in _PYRAMID_BAD_OPENERS:
        if head.startswith(opener):
            rest = head[len(opener) :]
            if rest == "" or rest[0] in " ,.;:":
                return True
    return False


def check_client_output(
    text: str, *, check_pyramid: bool = True, check_overclaim: bool = False
) -> list[str]:
    """Return the list of voice violations (empty list = passes).

    `check_pyramid` is on for the Writer's report and off for short Interviewer questions
    (a question legitimately opens with an interrogative, not a conclusion). `check_overclaim` adds the
    legal-over-claim check for the contract product, run ONLY on the agent's own fields (never on a
    verbatim clause excerpt).
    """
    issues: list[str] = []
    if contains_price(text):
        issues.append("price")
    if contains_guarantee(text):
        issues.append("guarantee")
    if contains_hype(text):
        issues.append("hype")
    if contains_dash(text):
        issues.append("dash")
    if contains_exclamation(text):
        issues.append("exclamation")
    if check_pyramid and pyramid_violates(text):
        issues.append("pyramid")
    if check_overclaim and contains_legal_overclaim(text):
        issues.append("overclaim")
    return issues


def passes(text: str, *, check_pyramid: bool = True) -> bool:
    """Convenience: True when the text violates no voice rules."""
    return not check_client_output(text, check_pyramid=check_pyramid)


# ── Deterministic sanitiser (the guarantee) ──
def dedash(text: str) -> str:
    """Remove every banned dash, replacing it with natural punctuation. Single hyphens are kept.

    The order matters: number ranges first ("10–20" → "10 to 20"), then standalone dash-only lines
    (a markdown rule) are dropped, then inline em/en/bar dashes and double hyphens become commas.
    """
    if not text:
        return ""
    # Number ranges: "10 — 20" / "10–20" / "10 -- 20" → "10 to 20".
    text = re.sub(r"(\d)\s*(?:[—–―]|--)\s*(\d)", r"\1 to \2", text)
    # A line that is only dashes/whitespace (a markdown horizontal rule) → drop it.
    text = re.sub(r"(?m)^[ \t]*(?:[—–―]+|-{2,})[ \t]*$", "", text)
    # Inline em/en/bar dashes and double+ hyphens (with surrounding spaces) → comma.
    text = re.sub(r"[ \t]*(?:[—–―]|-{2,})[ \t]*", ", ", text)
    # Tidy the artifacts a mechanical replace can leave behind.
    text = re.sub(r"[ \t]*,[ \t]*,", ",", text)       # ", ," → ","
    text = re.sub(r"[ \t]+,", ",", text)               # " ," → ","
    text = re.sub(r",[ \t]*([.;:!?])", r"\1", text)    # ", ." → "."
    text = re.sub(r",([ \t]*(?:\n|$))", r"\1", text)   # comma left dangling at a line/text end → drop
    text = re.sub(r"(?m)^[ \t]*,[ \t]*", "", text)     # leading ", " on a line
    text = re.sub(r"[ \t]{2,}", " ", text)             # collapse runs of spaces (not newlines)
    return text


def sanitize_voice(text: str) -> str:
    """The guaranteed final pass on any stored/displayed agent text: de-dash + soften exclamations.

    Only mechanical fixes that cannot change meaning. Hype/price/guarantee are NOT auto-rewritten
    (the caller re-prompts or falls back to a template for those); this pass exists so a banned
    DASH or `!` can never reach the client, full stop.
    """
    cleaned = dedash(text or "")
    cleaned = cleaned.replace("!", ".")
    return cleaned.strip()
