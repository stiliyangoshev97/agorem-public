"""Pure async LangGraph nodes for contract_review. No DB; the service pre-loads the document text.

Pipeline: extract -> (decline | evaluate) -> verify -> score -> write. The extractor and evaluator are
the model's reasoning; the verifier and score are CODE (substring grounding + closed-set coercion +
deterministic weighting), so the user-visible result is reproducible per document despite low-temperature
upstream variance. Every finding shown to the owner quotes a clause that is a literal substring of the
document; ungrounded findings are dropped before scoring or display. A hard model/parse failure raises
ContractReviewError, which the service treats as a system failure (marks `failed`, charge stands, no
auto-refund per 0.97.0), never a guessed review.
Every model call goes through `claude_client.guarded_call`.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata

from app.agents.contract_review import prompts, rubric
from app.agents.contract_review.state import ContractReviewState
from app.agents.hard_rules import check_client_output, dedash, sanitize_voice
from app.config import get_settings
from app.core.claude_client import guarded_call

logger = logging.getLogger(__name__)

# Per-call wall-clock cap. The evaluator emits a large structured JSON (all components + verbatim
# excerpts), so this is more generous than the diagnostic's short turns; a too-tight cap would fail the
# scan (a system failure) rather than produce a wrong answer. Subscription mode (local dev) routes every
# call through the claude CLI subprocess and does NOT stream, so a long structured turn is far slower than
# the streamed API path and a 120s cap kills the evaluator mid-generation (even on a small contract); it
# gets a larger cap so local testing completes, while production (api mode, streaming) keeps the tight cap.
_TURN_TIMEOUT = 120.0
_SUBSCRIPTION_TURN_TIMEOUT = 300.0


def _turn_timeout() -> float:
    return _SUBSCRIPTION_TURN_TIMEOUT if get_settings().claude_auth_mode == "subscription" else _TURN_TIMEOUT
_FIXABLE_ISSUES = {"dash", "exclamation"}  # sanitize_voice repairs these deterministically
_NEUTRAL_FINDING = "This section is worth a closer look."
# A clause-pointing excerpt must be at least this many normalized characters to ground. Below it, a quote
# is too trivial to anchor a finding (a bare "and"/"the" appears in almost any document), so a short excerpt
# is never treated as grounded even when it is technically a substring.
_MIN_GROUNDED_EXCERPT_CHARS = 10


class ContractReviewError(Exception):
    """The agent could not produce a grounded result. The service marks the scan `failed`; the charge stands (no auto-refund, 0.97.0)."""


def _parse_json(text: str) -> dict | None:
    if not text:
        return None
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
        t = re.sub(r"\n?```$", "", t).strip()
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end == -1 or end < start:
        return None
    try:
        parsed = json.loads(t[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


async def _text_call(system: str, user: str, *, model: str | None, max_tokens: int, call_site: str) -> str:
    completion = await guarded_call(
        system=system, user_text=user, model=model, max_tokens=max_tokens,
        temperature=0,  # the same contract yields the same statuses, score, and band on every run
        timeout=_turn_timeout(), feature="ai_agreements", call_site=call_site,
    )
    return (completion.text or "").strip()


async def _json_call(system: str, user: str, *, model: str | None, max_tokens: int, call_site: str) -> dict | None:
    for attempt in range(2):
        u = user if attempt == 0 else f"{user}\n\nReply with ONLY the JSON object, nothing else."
        data = _parse_json(await _text_call(system, u, model=model, max_tokens=max_tokens, call_site=call_site))
        if data is not None:
            return data
    return None


def _norm(text: str) -> str:
    """Normalize for GROUNDING COMPARISON ONLY (never for display): NFKC + lowercase + whitespace collapse.

    NFKC folds ligatures (the single-glyph fi/fl) and recomposes accented and Cyrillic characters, so an
    accented, Cyrillic, or odd-spacing PDF excerpt grounds against the model's quote instead of failing the
    exact-substring check that broke foreign-language contracts. The displayed clause_excerpt always stays the
    verbatim raw text; only the match runs on the normalized form. The same normalization is applied to the
    document and to the absence-marker scan, so both sides compare identically."""
    normalized = unicodedata.normalize("NFKC", text or "")
    return re.sub(r"\s+", " ", normalized).strip().lower()


def _clean_field(text: str, *, fallback: str) -> str:
    """De-dash an agent field; if an unfixable voice/overclaim violation remains, use the safe fallback."""
    cleaned = sanitize_voice(text or "")
    issues = check_client_output(cleaned, check_pyramid=False, check_overclaim=True)
    if any(i not in _FIXABLE_ISSUES for i in issues):
        return fallback
    return cleaned


# ── extractor ──
async def extract(state: ContractReviewState) -> dict:
    settings = get_settings()
    document = state.get("document_text", "")

    data = await _json_call(
        prompts.extractor_system(),
        prompts.extractor_user(document),
        model=settings.content_model, max_tokens=3000, call_site="extractor",
    )
    if data is None:
        raise ContractReviewError("extract_failed")
    detected_type = rubric.coerce_detected_type(data.get("detected_type"))
    extracted = [e for e in (data.get("extracted") or []) if isinstance(e, dict)]
    return {"detected_type": detected_type, "extracted": extracted}


def route_after_extract(state: ContractReviewState) -> str:
    return "decline" if state.get("detected_type") == rubric.NOT_A_CONTRACT_TYPE else "evaluate"


async def decline(state: ContractReviewState) -> dict:
    """Honest decline for a non-contract: no components run, no review guessed. The not-legal-advice
    disclaimer is deliberately empty here: we read nothing and interpreted nothing, so a 'this is not
    legal advice' line would be misleading. The decline message itself is the whole, honest response."""
    return {
        "result": {
            "declined": True,
            "detected_type": rubric.NOT_A_CONTRACT_TYPE,
            "headline": prompts.NOT_A_CONTRACT_MESSAGE,
            "plain_summary": "",
            "overall_band": None,
            "axes": [],
            "components": [],
            "watch_outs": [],
            "missing_or_worth_adding": [],
            "questions_to_ask": [],
            "not_legal_advice": "",
            "rubric_version": rubric.RUBRIC_VERSION,
        }
    }


# ── evaluator ──
async def evaluate(state: ContractReviewState) -> dict:
    settings = get_settings()
    document = state.get("document_text", "")

    # max_tokens must clear the FULL rubric JSON, not the average. The evaluator returns the closed set of
    # ~11 weighted components, each quoting its clause verbatim in the document's own language, so the output
    # is bounded by the rubric (not the contract length) at a measured ~2.9k to 3.3k tokens across short and
    # 57k-char contracts. The old 2400 cap truncated that JSON mid-object in api mode (the API enforces
    # max_tokens; the subscription SDK does not, which is why it only failed in api/prod, worst on verbose
    # languages like Italian). 6000 clears the rubric bound with margin; the actual bill settles to real usage.
    data = await _json_call(
        prompts.evaluator_system(),
        prompts.evaluator_user(document, state.get("extracted") or []),
        model=settings.evaluator_model, max_tokens=6000, call_site="evaluator",
    )
    if data is None:
        raise ContractReviewError("evaluate_failed")
    components = [c for c in (data.get("components") or []) if isinstance(c, dict) and c.get("component") in rubric.WEIGHTS]
    if not components:
        raise ContractReviewError("no_components")
    return {"components_raw": components}


# ── verifier (code grounding + closed-set coercion + an optional blind LLM support check) ──
async def verify(state: ContractReviewState) -> dict:
    settings = get_settings()
    document = state.get("document_text", "")
    doc_norm = _norm(document)  # NFKC + lower + whitespace-collapsed; both grounding and the marker scan use it
    raw = state.get("components_raw") or []

    # Optional blind support check; failure degrades to code-only grounding (the real guarantee).
    unsupported: set[str] = set()
    try:
        verdict_data = await _json_call(
            prompts.verifier_system(),
            prompts.verifier_user(document, raw),
            model=settings.content_model, max_tokens=1500, call_site="verifier",
        )
        for v in (verdict_data or {}).get("verdicts") or []:
            if isinstance(v, dict) and v.get("supported") is False and v.get("component"):
                unsupported.add(str(v["component"]))
    except Exception as exc:  # noqa: BLE001 — the substring check below is the binding guarantee
        logger.warning("contract_review verifier LLM unavailable, using code grounding only: %s", exc)

    seen: set[str] = set()
    verified: list[dict] = []
    for c in raw:
        component = c.get("component")
        if component not in rubric.WEIGHTS or component in seen:
            continue
        status = rubric.coerce_status(c.get("status"))
        excerpt = str(c.get("clause_excerpt") or "").strip()

        if status == "missing":
            # An independent marker scan against the SAME NFKC-normalized document: if the clause's markers
            # ARE present, the 'missing' is not confirmed, so drop it (never claim missing when the document
            # likely contains it).
            if rubric.has_marker(component, doc_norm):
                continue
            confidence = "medium"  # absence is always the lower-confidence lane
        elif status == "not_applicable":
            excerpt = ""
            confidence = rubric.coerce_confidence(c.get("confidence"))
        else:
            # A clause-pointing finding MUST quote a real substring (NFKC-normalized so foreign text grounds),
            # be long enough to anchor a finding, and survive the blind check. internal_consistency is a
            # cross-document judgment, not one clause, so it may stand without an excerpt; an ungrounded quote
            # is never shown.
            excerpt_norm = _norm(excerpt)
            grounded = (
                bool(excerpt)
                and len(excerpt_norm) >= _MIN_GROUNDED_EXCERPT_CHARS
                and excerpt_norm in doc_norm
                and component not in unsupported
            )
            if component != "internal_consistency" and not grounded:
                continue
            if not grounded:
                excerpt = ""
            confidence = rubric.coerce_confidence(c.get("confidence"))

        seen.add(component)
        why_fallback = rubric.why_template(component)
        finding = _clean_field(c.get("finding") or "", fallback=_NEUTRAL_FINDING)
        why = _clean_field(c.get("why_it_matters") or "", fallback=why_fallback)
        suggested = sanitize_voice(c.get("suggested_question") or "")
        if status in ("clear", "not_applicable") or check_client_output(suggested, check_pyramid=False, check_overclaim=True):
            suggested = ""  # no question on a section that is fine; also drop one that cannot pass the gate
        if status == "missing" and why_fallback:
            why = why_fallback  # phrased as "worth adding", never a confident accusation
        verified.append(
            {
                "component": component,
                "status": status,
                "finding": finding,
                "clause_excerpt": excerpt,  # verbatim; NEVER de-dashed/voice-gated (it is evidence)
                "excerpt_location": dedash(str(c.get("excerpt_location") or ""))[:200],
                "why_it_matters": why,
                "suggested_question": suggested,
                "red_flag_tag": rubric.coerce_red_flag(c.get("red_flag_tag")),
                "confidence": confidence,
            }
        )
    if not verified:
        raise ContractReviewError("nothing_grounded")
    return {"components": verified}


# ── score (pure deterministic code) ──
async def score(state: ContractReviewState) -> dict:
    detected = state.get("detected_type")
    components = rubric.relax_for_type(state.get("components") or [], detected)
    forced = "seek_professional_help" if detected == rubric.OUT_OF_SCOPE_TYPE else None
    result = rubric.score(components, forced_band=forced)
    return {
        "components": components,  # type-calibrated, so the written display agrees with the score
        "balance_score": result["balance_score"],
        "overall_band": result["overall_band"],
        "axes": result["axes"],
    }


# ── writer (calm Pyramid-first prose + assembles the client display schema) ──
async def write(state: ContractReviewState) -> dict:
    band = state.get("overall_band") or "several_points_to_review"
    components = state.get("components") or []
    detected = state.get("detected_type")

    summary_points = [
        f"{rubric.component_label(c['component'])}: {c['finding']}"
        for c in components
        if c["status"] in ("needs_attention", "worth_checking", "missing")
    ]
    headline, plain_summary = await _compose_prose(band, summary_points)

    return {
        "headline": headline,
        "plain_summary": plain_summary,
        "result": _assemble(band, detected, state.get("axes") or [], components, headline, plain_summary),
    }


async def _compose_prose(band: str, summary_points: list[str]) -> tuple[str, str]:
    """One guarded writer call with a single corrective re-prompt, then a safe band template fallback."""
    fb = prompts.band_fallback(band)
    system = prompts.writer_system(band)
    user = prompts.writer_user(summary_points)

    for attempt in range(2):
        u = user if attempt == 0 else f"{user}\n\n{prompts.writer_reprompt(['voice'])}"
        try:
            data = _parse_json(await _text_call(system, u, model=None, max_tokens=1000, call_site="writer"))
        except Exception as exc:  # noqa: BLE001 — fall back to the safe template, never fail the review
            logger.warning("contract_review writer call failed: %s", exc)
            data = None
        if not data:
            continue
        headline = sanitize_voice(str(data.get("headline") or ""))
        summary = sanitize_voice(str(data.get("plain_summary") or ""))
        h_ok = headline and not check_client_output(headline, check_pyramid=True, check_overclaim=True)
        s_ok = summary and not check_client_output(summary, check_pyramid=False, check_overclaim=True)
        if h_ok and s_ok:
            return headline, summary
    return fb["headline"], fb["summary"]


def _assemble(
    band: str,
    detected: str | None,
    axes: list[dict],
    components: list[dict],
    headline: str,
    plain_summary: str,
) -> dict:
    axes_out = [
        {"axis": a["axis"], "indicator": a["indicator"], "one_line": _axis_one_line(a["axis"], a["indicator"])}
        for a in axes
    ]
    components_out = [
        {
            "component": c["component"],
            "label": rubric.component_label(c["component"]),
            "status": c["status"],
            "finding": c["finding"],
            "clause_excerpt": c["clause_excerpt"],
            "excerpt_location": c["excerpt_location"],
            "why_it_matters": c["why_it_matters"],
            "suggested_question": c["suggested_question"],
            "red_flag_tag": c["red_flag_tag"],
            "red_flag_label": rubric.red_flag_label(c["red_flag_tag"]) if c["red_flag_tag"] else None,
            "confidence": c["confidence"],
        }
        for c in components
        if c["status"] != "not_applicable"
    ]
    watch_outs = [
        {"component": c["component"], "label": c["label"], "finding": c["finding"],
         "red_flag_tag": c["red_flag_tag"], "red_flag_label": c["red_flag_label"]}
        for c in components_out
        if c["red_flag_tag"] or c["status"] == "needs_attention"
    ]
    missing_or_worth_adding = [
        {"clause_type": c["label"], "why_it_matters": c["why_it_matters"]}
        for c in components_out
        if c["status"] == "missing"
    ]
    seen_q: set[str] = set()
    questions_to_ask: list[str] = []
    for c in components_out:
        q = c["suggested_question"]
        if q and q.lower() not in seen_q:
            seen_q.add(q.lower())
            questions_to_ask.append(q)

    result = {
        "declined": False,
        "headline": headline,
        "plain_summary": plain_summary,
        "detected_type": detected,
        "overall_band": band,
        "axes": axes_out,
        "components": components_out,
        "watch_outs": watch_outs,
        "missing_or_worth_adding": missing_or_worth_adding,
        "questions_to_ask": questions_to_ask,
        "not_legal_advice": prompts.NOT_LEGAL_ADVICE,
        "rubric_version": rubric.RUBRIC_VERSION,
    }
    if band == "seek_professional_help" or detected == rubric.OUT_OF_SCOPE_TYPE:
        result["escalation_note"] = prompts.ESCALATION_NOTE
    return result


_AXIS_LABELS: dict[str, str] = {
    "completeness": "Completeness",
    "clarity": "Clarity",
    "balance": "Balance",
    "risk_exposure": "Risk",
}
_INDICATOR_PHRASE: dict[str, str] = {
    "looks_standard": "looks standard",
    "worth_a_look": "worth a look",
    "worth_attention": "worth attention",
}


def _axis_one_line(axis: str, indicator: str) -> str:
    label = _AXIS_LABELS.get(axis, axis)
    phrase = _INDICATOR_PHRASE.get(indicator, indicator)
    return f"{label}: {phrase}"
