"""The voice gate: agent text is verified, not just generated, and the banned dash can NEVER reach a client.

`check_client_output` detects violations (one re-prompt upstream, then a template fallback); `sanitize_voice`
is the deterministic guarantee that no em/en/bar dash and no exclamation mark survive into stored or shown
text. The em dash is the loudest "an AI wrote this" tell. Pure regex functions, asserted exactly, plus a
seeded fuzz that proves the guarantee holds for arbitrary input while single intra-word hyphens are kept.
"""

from __future__ import annotations

import random

from app.agents.hard_rules import (
    check_client_output,
    contains_dash,
    contains_exclamation,
    contains_guarantee,
    contains_hype,
    contains_legal_overclaim,
    contains_price,
    dedash,
    passes,
    pyramid_violates,
    sanitize_voice,
)


class TestDashDetection:
    def test_flags_every_banned_dash(self):
        assert contains_dash("we read it — then explain")   # em
        assert contains_dash("ten – twenty")                 # en
        assert contains_dash("a ― b")                        # horizontal bar
        assert contains_dash("a -- b")                       # double hyphen

    def test_single_intra_word_hyphen_is_human_not_flagged(self):
        assert not contains_dash("purpose-built")
        assert not contains_dash("non-technical")
        assert not contains_dash("a plain sentence with no dash")


class TestVoiceDetectors:
    def test_price(self):
        # every alternation branch of _PRICE_RE, not just the currency symbol + the cost-word case
        assert contains_price("€5")                       # currency symbol + digit
        assert contains_price("50 USD")                   # digit + currency word
        assert contains_price("we charge per project")    # per hour/project/month
        assert contains_price("100/hr")                   # digit / time-rate
        assert contains_price("it costs around 5000")     # cost word + 3+ digits
        assert contains_price("a 1000 cost to you")       # 3+ digits + cost word
        assert not contains_price("7 questions across 5 steps over 10 hours")

    def test_price_three_digit_floor_boundary(self):
        # the deliberate 3+ digit floor keeps small legitimate counts from tripping the cost-word rule
        assert not contains_price("this costs 99")
        assert contains_price("this costs 100")

    def test_guarantee(self):
        assert contains_guarantee("this is guaranteed to work")
        assert contains_guarantee("we promise results")
        assert contains_guarantee("a risk-free trial")
        assert contains_guarantee("it definitely will work")
        # "100%" is caught whatever follows it (a trailing space used to let it slip the word-boundary)
        assert contains_guarantee("100% certain")
        assert contains_guarantee("we are 100% sure")
        assert contains_guarantee("this is 100%.")
        assert not contains_guarantee("we aim to read it carefully")
        assert not contains_guarantee("a 2100% increase in volume")  # a statistic, not the "100%" claim

    def test_hype_and_ai_tells(self):
        assert contains_hype("a revolutionary tool")
        assert contains_hype("let me delve into this")
        assert contains_hype("leverage our platform")
        assert not contains_hype("we read your document and explain it")

    def test_exclamation(self):
        assert contains_exclamation("Great!")
        assert not contains_exclamation("Great.")

    def test_legal_overclaim_only_on_claims(self):
        # a representative spread across the pattern set, not only the first three
        assert contains_legal_overclaim("this contract is legally binding")
        assert contains_legal_overclaim("this is legally enforceable")
        assert contains_legal_overclaim("this is iron-clad")
        assert contains_legal_overclaim("you are fully protected")
        assert contains_legal_overclaim("you should sign this")
        assert contains_legal_overclaim("you must sign now")
        assert contains_legal_overclaim("do not sign that")
        assert contains_legal_overclaim("it is safe to sign")
        assert contains_legal_overclaim("we give legal advice")
        assert not contains_legal_overclaim("the contract mentions a liability clause")

    def test_pyramid_buildup_openers(self):
        # a spread of bad openers, not only the first two in the list
        assert pyramid_violates("First, we look at your tools.")
        assert pyramid_violates("To start, here is the plan.")
        assert pyramid_violates("Initially, we look at your setup.")
        assert pyramid_violates("Let me start with your tools.")
        assert pyramid_violates("Step one: gather the data.")
        assert pyramid_violates("There are a few things to note.")
        assert not pyramid_violates("Your business is a strong fit because the work repeats daily.")
        # "Firstly" is not the standalone token "first", so it must not be flagged.
        assert not pyramid_violates("Firstly-rate reasoning belongs in the conclusion.")


class TestCheckClientOutput:
    def test_clean_text_has_no_violations(self):
        assert check_client_output("Your business is a strong fit because the work repeats.") == []
        assert passes("Your business is a strong fit because the work repeats.")

    def test_collects_multiple_violation_kinds(self):
        issues = check_client_output("We guarantee a revolutionary result — for €500!")
        assert {"guarantee", "hype", "dash", "price", "exclamation"}.issubset(set(issues))
        assert not passes("a — b")

    def test_pyramid_check_can_be_disabled_for_questions(self):
        question = "First, which tools does your team use every day?"
        assert "pyramid" in check_client_output(question, check_pyramid=True)
        assert "pyramid" not in check_client_output(question, check_pyramid=False)

    def test_overclaim_check_is_opt_in(self):
        text = "This contract is legally binding."
        assert "overclaim" not in check_client_output(text, check_overclaim=False)
        assert "overclaim" in check_client_output(text, check_overclaim=True)


class TestDedashAndSanitizeVoice:
    def test_number_ranges_become_words(self):
        assert "10 to 20" in dedash("10–20")
        assert "10 to 20" in dedash("10 — 20")
        assert "10 to 20" in dedash("10--20")

    def test_inline_dash_becomes_punctuation_no_dash_remains(self):
        out = dedash("we read it — then we explain")
        assert not contains_dash(out)
        assert "we read it, then we explain" == out

    def test_single_hyphen_preserved_through_dedash(self):
        assert dedash("a purpose-built, non-technical tool") == "a purpose-built, non-technical tool"

    def test_sanitize_voice_strips_dash_and_exclamation(self):
        out = sanitize_voice("This is great — really great!")
        assert not contains_dash(out)
        assert "!" not in out

    def test_sanitize_voice_keeps_meaningful_hyphen(self):
        assert "purpose-built" in sanitize_voice("a purpose-built tool")

    def test_sanitize_voice_guarantee_under_fuzz(self):
        """For arbitrary text peppered with banned characters, the output NEVER contains a banned dash or
        an exclamation mark. This is the load-bearing guarantee (the deterministic last pass)."""
        rng = random.Random(20260630)
        words = ["calm", "clear", "purpose-built", "non-technical", "read", "explain", "the", "document",
                 "we", "it", "plain", "honest", "fit", "tool", "agorem"]
        banned = ["—", "–", "―", "--", "!"]
        for _ in range(300):
            n = rng.randint(1, 12)
            tokens: list[str] = []
            for _ in range(n):
                tokens.append(rng.choice(words))
                if rng.random() < 0.4:
                    tokens.append(rng.choice(banned))
            raw = " ".join(tokens)
            out = sanitize_voice(raw)
            assert not contains_dash(out), f"dash survived sanitize_voice for {raw!r} -> {out!r}"
            assert "!" not in out, f"exclamation survived sanitize_voice for {raw!r} -> {out!r}"
