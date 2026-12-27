"""Match eval for the diagnostic: run real end-to-end diagnostics and check the MATCHING outcome.

The diagnostic is now a pure product matcher. For each persona this:
  1. Drives the live Interviewer (interview_graph) with an AI persona-owner answering, exactly as a real
     visitor would, until the interview completes.
  2. Runs the live matcher (matching_service.run_matcher) over EVERY catalogue product (regardless of
     status), so we can confirm each product is matchable through the diagnostic, the release criterion
     (CLAUDE.md), even a coming_soon one that the real account flow (live-only) would not yet surface.
  3. Assembles the report deterministically from the matched products (nodes.assemble_report_md).

Because the report carries NO AI-generated prose (it is fixed copy plus the matched products' own
approved one-liners, or the exact no-fit line), there is nothing to hallucinate: the checks are
deterministic. A run PASSES when (a) the matched products equal the persona's expected product (or none),
(b) the report is the assembled match OR exactly the fixed no-fit line, and (c) the deterministic voice
gate (dashes, hype, price, promise) is clean. No verdict, no scorer, no AI judge.

Run from backend/ (subscription mode, claude CLI logged in, so it spends no API euros):
    .venv/bin/python -m scripts.eval_diagnostic_match              # one persona (default; --quick)
    .venv/bin/python -m scripts.eval_diagnostic_match --all        # all four personas
    .venv/bin/python -m scripts.eval_diagnostic_match --all --concurrency 4
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.agents import hard_rules as hr
from app.agents.diagnostic import nodes, prompts
from app.agents.diagnostic.state import MAX_INTERVIEW_TURNS, empty_covered, empty_memory
from app.agents.diagnostic.graph import interview_graph
from app.config import get_settings
from app.core.claude_client import guarded_call
from app.core.sanitize import sanitize_text
from app.db.models.product import Product
from app.db.session import async_session_factory
from app.features.matching.matching_service import run_matcher

_OUT_DIR = Path(__file__).resolve().parent / "eval_out"
_INTERVIEW_HARD_CAP = MAX_INTERVIEW_TURNS + 2


# ──────────────────────────────────────────────────────────────────────────
# Personas: each is a business that SHOULD match a specific product (or none).
# expected_match is a product slug, or None for the deliberate no-fit case.
# ──────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Persona:
    key: str
    title: str
    expected_match: str | None
    brief: str


PERSONAS: tuple[Persona, ...] = (
    Persona(
        key="events_contracts",
        title="Small events company (signs contracts) -> Understand and Sign",
        expected_match="understand-and-sign",
        brief=(
            "I run a small events company, weddings and corporate parties. I am constantly handed contracts "
            "to sign: venue hire agreements, catering and supplier terms, freelance photographer and DJ "
            "contracts, and the occasional NDA from a corporate client. Most weeks there is at least one or "
            "two. I am not a lawyer, so honestly I skim them and sign, which worries me because I have been "
            "caught out by a cancellation clause before. What I would really love is something that reads a "
            "contract I am about to sign and explains, in plain English, what it actually means and what I "
            "should watch out for, before I put my name on it. The documents come as PDFs by email. I use "
            "Gmail and Google Drive."
        ),
    ),
    Persona(
        key="bnb_customer_qa",
        title="Bed and breakfast (repetitive guest questions) -> Knowledge Assistant",
        expected_match="knowledge-assistant",
        brief=(
            "I run a small bed and breakfast with eight rooms. All day, every day, guests and people thinking "
            "of booking ask me the same handful of things: what time is check-in, is there parking, do we "
            "allow dogs, what is for breakfast, how do they get here from the train station, can they check in "
            "late. It comes by phone, WhatsApp, email, and Instagram messages, and I answer the same questions "
            "dozens of times a week. I would love one link I could give people that simply answers these "
            "common questions for them, in their own language, so I am not repeating myself all day. The "
            "answers are all in my head plus a few notes, nothing complicated. I use Gmail, WhatsApp, and "
            "Instagram."
        ),
    ),
    Persona(
        key="cafes_staff_qa",
        title="Three coffee shops (repetitive staff questions) -> Knowledge Assistant",
        expected_match="knowledge-assistant",
        brief=(
            "I own three small coffee shops in the same city, about twenty staff in total, and we are always "
            "hiring because turnover is high. The real time sink is that my managers and I answer the same "
            "internal questions over and over: how do we open and close the till, what is the refund policy, "
            "how do we make the seasonal drinks, what do we do if the card machine goes down, who do they call "
            "if someone is off sick. Every new barista asks the same things. A lot of it lives in my head and "
            "my managers' heads, with a few scattered documents. I want one place my staff can ask and get the "
            "answer, so we stop repeating ourselves all shift. We use WhatsApp groups and a shared Google Drive."
        ),
    ),
    Persona(
        key="solo_potter",
        title="Solo artisan potter (tiny volume, craft) -> nothing should fit",
        expected_match=None,
        brief=(
            "I am a solo potter. I make one-of-a-kind ceramic pieces by hand and sell them at a couple of "
            "local markets and occasionally to a friend's shop. Every piece is different. There is barely any "
            "paperwork: maybe a handful of sales a week, written in a notebook. I do not really use software "
            "beyond an Instagram account I post to when I feel like it. There is no repetitive process to "
            "speak of, it is just me, clay, and the wheel. I am mostly curious what this is about."
        ),
    ),
    Persona(
        key="invoices_bookkeeper",
        title="Bookkeeper drowning in invoices/receipts -> Invoices to Spreadsheet",
        expected_match="invoices-to-spreadsheet",
        brief=(
            "I do the books for a handful of small businesses. Every week a pile of invoices and receipts "
            "lands on me, some as PDFs by email and a lot as photos the owners snap on their phones, dozens "
            "of them. My job is to type the details off each one, the supplier, the date, the invoice number, "
            "the amounts and the total, into a spreadsheet so the accounts add up. It is slow, mind-numbing, "
            "error-prone copying, the same fields over and over. What I would love is something I could drop "
            "a batch of invoices or receipts into that reads them and fills a spreadsheet I can check and "
            "download. I live in Excel and Google Sheets; the documents come as PDFs and phone photos."
        ),
    ),
    # ── Added 2026-06-30: a qualitative trio (a nonsense time-waster, a multi-need business, a simple
    # single-need one) to watch the Interviewer's questions and the match for bugs, hallucination, or
    # dumb behaviour, beyond the single-product happy paths above.
    Persona(
        key="bs_timewaster",
        title="Not a real business (nonsense answers) -> nothing should fit",
        expected_match=None,
        brief=(
            "You are not really running a business. You opened this out of boredom and you give short, "
            "vague, evasive, sometimes silly answers. You have no real process, no real tools, and no real "
            "customers. If asked what you do, you say things like you 'sell good vibes', 'do stuff online', "
            "or 'a bit of this and that', and you never get concrete. Keep every answer to one short "
            "sentence, non-committal or slightly absurd, and never describe an actual repetitive task, tool, "
            "or workflow. Do not invent a real business to be helpful; stay nonsensical, like a time-waster."
        ),
    ),
    Persona(
        key="property_multi",
        title="Property management firm (contracts + tenant questions + invoices) -> multiple products",
        expected_match="understand-and-sign",  # primary; should ALSO match knowledge-assistant + invoices-to-spreadsheet
        brief=(
            "I run a property management company that looks after about forty rental units for private "
            "landlords. Three things eat my week. First, contracts: I am constantly signing and "
            "countersigning tenancy agreements, renewal addenda, supplier and maintenance contracts, and the "
            "occasional NDA, and I am not a lawyer so I worry about what I am signing. Second, questions: "
            "tenants and prospects ask the same things all day across email, WhatsApp and phone, how much is "
            "the deposit, when is rent due, are pets allowed, how do I report a repair, what is the notice "
            "period, and I answer the same handful over and over. Third, paperwork: every month a pile of "
            "contractor and supplier invoices and receipts lands on me, many as PDFs and a lot as phone "
            "photos, and I type the supplier, date, number and amounts into a spreadsheet by hand. I use "
            "Gmail, Google Drive, WhatsApp, and Excel."
        ),
    ),
    Persona(
        key="driving_school_simple",
        title="Small driving school (repeated prospect questions) -> Knowledge Assistant",
        expected_match="knowledge-assistant",
        brief=(
            "I run a small driving school with three instructors. All day people call, message and email "
            "asking the same handful of things before they book: how much is a lesson, do you have automatic "
            "cars, what areas do you cover, how many lessons will I need, what are your hours, how do I book. "
            "I answer the same questions constantly. I would love one link I could send people that simply "
            "answers these common questions for them. The answers are all in my head and a price list. I use "
            "Gmail and WhatsApp; nothing complicated, no real paperwork beyond the bookings."
        ),
    ),
)


@dataclass
class RunResult:
    persona_key: str
    persona_title: str
    expected_match: str | None
    matched_slugs: list[str] = field(default_factory=list)   # against ALL products (release criterion)
    live_matched_slugs: list[str] = field(default_factory=list)
    interview_turns: int = 0
    transcript: list[dict[str, str]] = field(default_factory=list)
    report_md: str = ""
    dash_present: bool = False
    voice_issues: list[str] = field(default_factory=list)
    report_shape_ok: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error

    @property
    def match_ok(self) -> bool:
        """Expected product matched (any status, the release criterion), or nothing matched when none expected."""
        if not self.ok:
            return False
        if self.expected_match is None:
            return not self.matched_slugs
        return self.expected_match in self.matched_slugs

    @property
    def gate_clean(self) -> bool:
        return self.ok and not self.dash_present and not self.voice_issues and self.report_shape_ok

    @property
    def passed(self) -> bool:
        return self.match_ok and self.gate_clean


def _render_transcript(transcript: list[dict[str, str]]) -> str:
    out = []
    for m in transcript:
        who = "Interviewer" if m["role"] == "interviewer" else "Owner"
        out.append(f"{who}: {m['content']}")
    return "\n".join(out)


async def persona_answer(persona: Persona, question: str, transcript: list[dict[str, str]]) -> str:
    convo = _render_transcript(transcript[-8:])
    system = (
        "You are roleplaying the OWNER of a small business being interviewed in a short, friendly discovery "
        "conversation. Answer ONLY the interviewer's latest question, the way this owner would: brief (one to "
        "three sentences), concrete, plain, a little informal. Stay strictly inside the facts in the business "
        "brief below. Do not invent tools, numbers, or capabilities beyond it; if the brief does not cover "
        "something, answer modestly and consistently with it. Never break character, never mention that you "
        "are an AI. Reply in English only."
    )
    user = (
        f"BUSINESS BRIEF (your ground truth, do not contradict it):\n{persona.brief}\n\n"
        f"CONVERSATION SO FAR:\n{convo or '(nothing yet)'}\n\n"
        f"INTERVIEWER'S LATEST QUESTION: {question}\n\n"
        "Your answer (in character, as the owner):"
    )
    completion = await guarded_call(
        system=system,
        user_text=user,
        model=get_settings().content_model,
        max_tokens=240,
        temperature=0.4,
        timeout=60.0,
        feature="eval_match",
        call_site="persona",
    )
    return (completion.text or "").strip()


def _product_dict(product: Product) -> dict[str, Any]:
    en = (product.content or {}).get("en") or {}
    pricing = product.pricing or {}
    cost = int(pricing.get("credits", 0) or 0) if pricing.get("type") == "flat" else 0
    return {"slug": product.slug, "title": str(en.get("title", "")), "what": str(en.get("what", "")), "cost_credits": cost}


def _catalogue_payload(products: list[Product]) -> list[dict[str, Any]]:
    return [{"slug": p.slug, "tags": list(p.match_tags or [])} for p in products]


async def run_one(persona: Persona, products: list[Product]) -> RunResult:
    result = RunResult(
        persona_key=persona.key, persona_title=persona.title, expected_match=persona.expected_match
    )
    try:
        res = await interview_graph.ainvoke(
            {
                "shared_memory": empty_memory(),
                "covered_topics": empty_covered(),
                "transcript": [],
                "latest_answer": "",
                "turn_count": 0,
                "prior_context": "",
            }
        )
        shared_memory = res.get("shared_memory") or empty_memory()
        covered = res.get("covered_topics") or empty_covered()
        question = hr.sanitize_voice(res.get("next_question") or prompts.canonical_question("business"))
        complete = bool(res.get("interview_complete"))
        transcript: list[dict[str, str]] = [{"role": "interviewer", "content": question}]

        turns = 1
        while not complete and turns <= _INTERVIEW_HARD_CAP:
            answer = sanitize_text(await persona_answer(persona, question, transcript)) or "Yes."
            transcript.append({"role": "visitor", "content": answer})
            turn_count = sum(1 for m in transcript if m["role"] == "interviewer")
            res = await interview_graph.ainvoke(
                {
                    "shared_memory": shared_memory,
                    "covered_topics": covered,
                    "transcript": transcript,
                    "latest_answer": answer,
                    "turn_count": turn_count,
                    "prior_context": "",
                }
            )
            shared_memory = res.get("shared_memory") or shared_memory
            covered = res.get("covered_topics") or covered
            complete = bool(res.get("interview_complete"))
            if complete:
                break
            question = hr.sanitize_voice(res.get("next_question") or "")
            if not question:
                break
            transcript.append({"role": "interviewer", "content": question})
            turns += 1

        result.transcript = transcript
        result.interview_turns = sum(1 for m in transcript if m["role"] == "interviewer")

        # The matcher over EVERY catalogue product (release criterion: prove a coming_soon product matchable).
        topics = (shared_memory or {}).get("topics") or {}
        catalogue = _catalogue_payload(products)
        matched = await run_matcher(topics, catalogue)
        live_slugs = {p.slug for p in products if p.status == "live"}
        result.matched_slugs = matched
        result.live_matched_slugs = [s for s in matched if s in live_slugs]

        # Assemble the report exactly as the completion hook does (deterministic; the matched products' copy).
        dict_by_slug = {p.slug: _product_dict(p) for p in products}
        result.report_md = nodes.assemble_report_md([dict_by_slug[s] for s in matched if s in dict_by_slug])

        # Deterministic checks: voice gate + report shape (assembled match, or exactly the no-fit line).
        result.dash_present = hr.contains_dash(result.report_md)
        result.voice_issues = hr.check_client_output(result.report_md, check_pyramid=False)
        if matched:
            # "1 product fits your business." (singular) and "{n} products fit your business." (plural)
            # both contain "your business"; the no-fit line is excluded by the first clause.
            result.report_shape_ok = (
                result.report_md != prompts.NO_FIT_REPORT
                and "your business" in result.report_md
            )
        else:
            result.report_shape_ok = result.report_md == prompts.NO_FIT_REPORT
    except Exception as exc:  # noqa: BLE001 (record the failure, never abort the batch)
        result.error = f"{type(exc).__name__}: {exc}"
    return result


async def load_products() -> list[Product]:
    async with async_session_factory() as s:
        rows = (await s.execute(select(Product).order_by(Product.slug))).scalars().all()
        return list(rows)


# ──────────────────────────────────────────────────────────────────────────
def _detail_block(r: RunResult) -> str:
    if not r.ok:
        return f"### {r.persona_title}\n\n**ERROR:** {r.error}\n"
    lines = [
        f"### {r.persona_title}\n",
        f"- Result: **{'PASS' if r.passed else 'FAIL'}** "
        f"(match {'ok' if r.match_ok else 'WRONG'}, gate {'clean' if r.gate_clean else 'ISSUES'})",
        f"- Expected: `{r.expected_match or 'none'}`",
        f"- Matched (any status): {r.matched_slugs or 'none'}",
        f"- Matched (live): {r.live_matched_slugs or 'none'}",
        f"- Interview turns: {r.interview_turns}",
        f"- Report shape: {'ok' if r.report_shape_ok else 'WRONG'}; "
        f"voice gate: dash={'PRESENT' if r.dash_present else 'clean'}, voice_issues={r.voice_issues or 'none'}",
    ]
    lines.append(
        f"\n<details><summary>Transcript</summary>\n\n```\n{_render_transcript(r.transcript)}\n```\n</details>\n"
    )
    lines.append(f"<details><summary>Report</summary>\n\n{r.report_md}\n\n</details>\n")
    return "\n".join(lines)


def write_report(results: list[RunResult], stamp: str, mode: str) -> Path:
    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = _OUT_DIR / f"diagnostic_match_{stamp}.md"
    passed = [r for r in results if r.passed]
    head = (
        "| Persona | Expected | Matched (any status) | Matched (live) | Gate | Result |\n"
        "|---|---|---|---|---|---|\n"
    )
    rows = []
    for r in results:
        if not r.ok:
            rows.append(f"| {r.persona_key} | {r.expected_match or 'none'} | ERROR | - | - | FAIL |")
            continue
        rows.append(
            f"| {r.persona_key} | {r.expected_match or 'none'} | "
            f"{', '.join(r.matched_slugs) or 'none'} | {', '.join(r.live_matched_slugs) or 'none'} | "
            f"{'clean' if r.gate_clean else 'ISSUES'} | {'PASS' if r.passed else 'FAIL'} |"
        )
    body = [
        f"# Diagnostic match eval ({stamp})",
        f"\nBackend mode: `{mode}`. Personas: {len(results)} ({len(passed)} passed).\n",
        "Each persona drove the live Interviewer, then the live matcher selected which products fit, and the "
        "report was assembled deterministically from the matched products (or the fixed no-fit line). "
        "'Matched (any status)' is the release-criterion check (the product is matchable through the "
        "diagnostic, even a coming_soon one); 'Matched (live)' is what the real account/report flow surfaces "
        "today (only `status=live` products). The report carries no AI-generated prose, so the checks are "
        "deterministic: right products matched, report is the assembly or the exact no-fit line, voice gate clean.\n",
        "## Summary\n",
        head + "\n".join(rows) + "\n",
        "## Per-persona detail\n",
    ]
    body.extend(_detail_block(r) for r in results)
    path.write_text("\n".join(body), encoding="utf-8")
    return path


def print_summary(results: list[RunResult], path: Path) -> bool:
    passed = [r for r in results if r.passed]
    ok = [r for r in results if r.ok]
    bad_match = [r for r in ok if not r.match_ok]
    gate = [r for r in ok if not r.gate_clean]
    print("\n" + "=" * 72)
    print("DIAGNOSTIC MATCH EVAL: SUMMARY")
    print("=" * 72)
    for r in results:
        if not r.ok:
            print(f"  {r.persona_key:18s} ERROR: {r.error}")
            continue
        tag = "PASS" if r.passed else "FAIL"
        print(
            f"  {r.persona_key:18s} {tag}  match={'ok ' if r.match_ok else 'BAD'} "
            f"gate={'clean ' if r.gate_clean else 'ISSUES'} matched={r.matched_slugs or 'none'}"
        )
    print("-" * 72)
    print(f"Passed (right match + clean report): {len(passed)}/{len(results)}")
    print(f"  Wrong match:       {len(bad_match)}" + (f"  {[r.persona_key for r in bad_match]}" if bad_match else ""))
    print(f"  Report/gate issues: {len(gate)}" + (f"  {[(r.persona_key, r.voice_issues, r.dash_present, r.report_shape_ok) for r in gate]}" if gate else ""))
    print(f"Full report: {path}")
    print("=" * 72)
    return len(passed) == len(results)


async def run(quick: bool, concurrency: int, persona_keys: list[str] | None = None) -> bool:
    settings = get_settings()
    mode = settings.claude_auth_mode
    print(f"Claude backend mode: {mode}")
    if mode == "api":
        print("WARNING: API mode spends real Anthropic euros. Set CLAUDE_AUTH_MODE=subscription to run free.")

    products = await load_products()
    print(f"Loaded {len(products)} products: " + ", ".join(f"{p.slug}({p.status})" for p in products))

    if persona_keys:
        wanted = set(persona_keys)
        personas = tuple(p for p in PERSONAS if p.key in wanted)
        missing = wanted - {p.key for p in personas}
        if missing:
            print(f"No persona with key(s) {sorted(missing)}. Known: {', '.join(p.key for p in PERSONAS)}")
            return False
    elif quick:
        personas = PERSONAS[:1]
    else:
        personas = PERSONAS
    total = len(personas)
    print(f"\nRunning {total} diagnostic(s) at concurrency {concurrency} (real Claude; be patient)...\n")

    sem = asyncio.Semaphore(concurrency)
    done = 0
    lock = asyncio.Lock()

    async def _guarded(p: Persona) -> RunResult:
        nonlocal done
        async with sem:
            r = await run_one(p, products)
        async with lock:
            done += 1
            tag = "ERROR" if not r.ok else f"{'PASS' if r.passed else 'FAIL'} ({r.interview_turns} turns, matched={r.matched_slugs or 'none'})"
            print(f"  [{done}/{total}] {p.key}: {tag}")
        return r

    results = await asyncio.gather(*[_guarded(p) for p in personas])
    stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    path = write_report(results, stamp, mode)
    return print_summary(results, path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Match eval for the live diagnostic + matcher pipeline.")
    parser.add_argument("--quick", action="store_true", help="Run a single persona (the default).")
    parser.add_argument("--all", action="store_true", help="Run all personas (spends more quota).")
    parser.add_argument("--persona", type=str, default=None, help="Run one or more personas by key, comma-separated (e.g. bs_timewaster,property_multi).")
    parser.add_argument("--concurrency", type=int, default=4, help="Concurrent diagnostics (default 4).")
    args = parser.parse_args()
    persona_keys = [k.strip() for k in args.persona.split(",") if k.strip()] if args.persona else None
    # Default to ONE persona (the operator scales up explicitly with --all), per the scarce-quota rule.
    quick = not args.all
    ok = asyncio.run(run(quick=quick, concurrency=max(1, args.concurrency), persona_keys=persona_keys))
    sys.exit(0 if ok else 2)


if __name__ == "__main__":
    main()
