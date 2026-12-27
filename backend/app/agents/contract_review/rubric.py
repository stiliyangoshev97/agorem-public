"""The versioned contract-review rubric: the fixed checklist, weights, closed sets, scoring, and the
absence markers, held as code/data (not prose). This is where the "best-lawyer skill" lives, so the
evaluation is structural and reproducible, never a freestyle opinion.

Nothing here calls a model. `score()` is pure deterministic code: verified per-component statuses ->
weighted points -> a four-level band + four axis indicators (and the operator-only 0-100 number), via a
floor rule. The closed sets (statuses, red-flag tags, detected types, bands) are the contract between the
model and the code: a value outside a set is coerced to a safe default before it can affect a score or a
client response.
"""

from __future__ import annotations

import unicodedata

RUBRIC_VERSION = "contract_review_v1"

# ── the ten components (eight universals + a type overlay + internal consistency), in display order ──
# weight: high=3, low=1, else medium=2 (SPEC: liability + IP high; parties, dispute, consistency low).
COMPONENTS: tuple[str, ...] = (
    "parties_and_execution",
    "scope_and_deliverables",
    "payment_terms",
    "term_and_renewal",
    "termination_and_exit",
    "liability_and_risk",
    "ip_and_confidentiality",
    "dispute_resolution_and_law",
    "type_specific_overlay",
    "internal_consistency",
)

WEIGHTS: dict[str, int] = {
    "parties_and_execution": 1,
    "scope_and_deliverables": 2,
    "payment_terms": 2,
    "term_and_renewal": 2,
    "termination_and_exit": 2,
    "liability_and_risk": 3,
    "ip_and_confidentiality": 3,
    "dispute_resolution_and_law": 1,
    "type_specific_overlay": 2,
    "internal_consistency": 1,
}

COMPONENT_LABELS: dict[str, str] = {
    "parties_and_execution": "Who is signing",
    "scope_and_deliverables": "What is being agreed",
    "payment_terms": "Payment",
    "term_and_renewal": "Duration and renewal",
    "termination_and_exit": "Ending the agreement",
    "liability_and_risk": "Liability and risk",
    "ip_and_confidentiality": "Ownership and confidentiality",
    "dispute_resolution_and_law": "Disputes and governing law",
    "type_specific_overlay": "Points for this kind of contract",
    "internal_consistency": "Internal consistency",
}

# A short, neutral "why it matters" per component, used as a safe fallback when the model's own words
# trip the voice gate. Client-facing, dash-free, no overclaim.
WHY_TEMPLATES: dict[str, str] = {
    "parties_and_execution": "It should be clear exactly who is bound by this and who signs.",
    "scope_and_deliverables": "The work or goods being agreed should be described clearly enough to avoid later disagreement.",
    "payment_terms": "How much, when, and how you are paid is worth confirming before you sign.",
    "term_and_renewal": "How long this lasts, and whether it renews on its own, is worth knowing up front.",
    "termination_and_exit": "How either side can end this, and with how much notice, matters if things change.",
    "liability_and_risk": "Who carries the risk if something goes wrong is one of the most important things to read.",
    "ip_and_confidentiality": "Who owns the work, and what must be kept private, is worth being sure about.",
    "dispute_resolution_and_law": "Where and under which law a disagreement would be handled is worth a look.",
    "type_specific_overlay": "Some points are particular to this kind of contract and worth a closer read.",
    "internal_consistency": "The document should not contradict itself or leave blanks unfilled.",
}

# ── closed sets ──
STATUSES: tuple[str, ...] = ("clear", "worth_checking", "needs_attention", "missing", "not_applicable")
STATUS_FRACTION: dict[str, float] = {
    "clear": 1.0,
    "worth_checking": 0.6,
    "needs_attention": 0.15,
    "missing": 0.0,
    # not_applicable is excluded from the denominator (no penalty, no inflation).
}
CONFIDENCE: tuple[str, ...] = ("high", "medium")

DETECTED_TYPES: tuple[str, ...] = (
    "freelance_service",
    "simple_nda",
    "contractor",
    "simple_rental",
    "coaching",
    "release",
    "simple_supplier",
    "unknown",
    "out_of_scope",
    "not_a_contract",
)
# Types that need a professional: universals still run, but the band is forced to seek_professional_help.
OUT_OF_SCOPE_TYPE = "out_of_scope"
NOT_A_CONTRACT_TYPE = "not_a_contract"

OVERALL_BANDS: tuple[str, ...] = (
    "looks_balanced",
    "few_things_to_clarify",
    "several_points_to_review",
    "seek_professional_help",
)

AXES: tuple[str, ...] = ("completeness", "clarity", "balance", "risk_exposure")
AXIS_INDICATORS: tuple[str, ...] = ("looks_standard", "worth_a_look", "worth_attention")

# Descriptive (never normative) red-flag tags + their client-facing labels (also voice-checked at build).
RED_FLAG_TAGS: tuple[str, ...] = (
    "no_liability_cap_found",
    "auto_renewal_trap",
    "one_sided_indemnity",
    "unilateral_termination",
    "ip_before_payment",
    "missing_payment_protection",
    "penalty_clause_present",
    "unfilled_blank",
    "perpetual_confidentiality",
    "hidden_restrictive_covenant",
    "vague_scope",
)
RED_FLAG_LABELS: dict[str, str] = {
    "no_liability_cap_found": "No limit on liability",
    "auto_renewal_trap": "Renews on its own",
    "one_sided_indemnity": "One sided indemnity",
    "unilateral_termination": "One side can end it alone",
    "ip_before_payment": "Ownership passes before payment",
    "missing_payment_protection": "Little protection on payment",
    "penalty_clause_present": "A penalty clause is present",
    "unfilled_blank": "A blank is left unfilled",
    "perpetual_confidentiality": "Confidentiality with no end",
    "hidden_restrictive_covenant": "A restriction worth noting",
    "vague_scope": "The scope is vague",
}
# Severe flags trip the score floor (force at least several_points_to_review).
SEVERE_RED_FLAGS: frozenset[str] = frozenset(
    {
        "no_liability_cap_found",
        "one_sided_indemnity",
        "unilateral_termination",
        "ip_before_payment",
        "penalty_clause_present",
        "hidden_restrictive_covenant",
        "perpetual_confidentiality",
    }
)

# ── per-type calibration ──
# Some simple contract types do not inherently need every component, so a 'missing' status on one of these
# for that type is benign (it must not punish the band or score), and the matching red flag does not floor.
# Keeps the rubric from reading a clean NDA or release as cautious just because it has no liability cap or no
# payment clause (both normal for those types). Applied in `relax_for_type` before scoring, so the score,
# the band, and the displayed components all agree. Deliberately narrow: predatory or out-of-scope contracts
# (freelance_service, simple_supplier, out_of_scope, ...) have no entry, so their flags still floor.
TYPE_OPTIONAL_COMPONENTS: dict[str, frozenset[str]] = {
    "simple_nda": frozenset({"liability_and_risk", "payment_terms"}),
    "release": frozenset({"liability_and_risk", "payment_terms"}),
}
TYPE_BENIGN_FLAGS: dict[str, frozenset[str]] = {
    "simple_nda": frozenset({"no_liability_cap_found", "missing_payment_protection"}),
    "release": frozenset({"no_liability_cap_found", "missing_payment_protection"}),
}

# ── absence markers (the verifier's independent scan): presence of any marker contradicts 'missing' ──
ABSENCE_MARKERS: dict[str, tuple[str, ...]] = {
    "parties_and_execution": ("between", "parties", "by and between", "tra", "le parti", "fra"),
    "scope_and_deliverables": ("scope", "services", "deliverable", "the work", "oggetto", "prestazion", "servizi", "ambito"),
    "payment_terms": ("payment", "invoice", "fee", "price", "compensation", "pagamento", "fattura", "compenso", "corrispettivo", "prezzo"),
    "term_and_renewal": ("term", "duration", "renew", "effective date", "durata", "rinnovo", "proroga", "decorrenza"),
    "termination_and_exit": ("terminat", "cancel", "withdraw", "notice period", "risoluzione", "recesso", "disdetta", "preavviso"),
    "liability_and_risk": ("liability", "indemnif", "limitation of", "responsabilit", "manleva", "indenniz", "limitazione"),
    "ip_and_confidentiality": ("intellectual property", "copyright", "confidential", "proprietà intellettuale", "riservat", "confidenzial", "diritti"),
    "dispute_resolution_and_law": ("governing law", "jurisdiction", "arbitrat", "dispute", "court", "foro", "legge applicabile", "giurisdizione", "controvers", "tribunale"),
    "internal_consistency": (),  # consistency is never 'missing'
    "type_specific_overlay": (),  # the overlay is only ever applicable/not_applicable
}


# ── coercion helpers (the closed-set contract) ──
def coerce_status(value: object) -> str:
    v = str(value or "").strip().lower()
    return v if v in STATUSES else "worth_checking"


def coerce_confidence(value: object) -> str:
    v = str(value or "").strip().lower()
    return v if v in CONFIDENCE else "medium"


def coerce_detected_type(value: object) -> str:
    v = str(value or "").strip().lower()
    return v if v in DETECTED_TYPES else "unknown"


def coerce_red_flag(value: object) -> str | None:
    v = str(value or "").strip().lower()
    return v if v in RED_FLAG_TAGS else None


def component_label(component: str) -> str:
    return COMPONENT_LABELS.get(component, component)


def red_flag_label(tag: str) -> str:
    return RED_FLAG_LABELS.get(tag, tag)


def why_template(component: str) -> str:
    return WHY_TEMPLATES.get(component, "")


def has_marker(component: str, document_norm: str) -> bool:
    """True if the document appears to contain this component's clause (independent of the evaluator).

    `document_norm` MUST be the NFKC-normalized, lowercased document the verifier already built (`nodes._norm`),
    so the absence-marker scan compares on the same basis as clause grounding and holds across ligatures and
    odd spacing. Each marker is NFKC-normalized the same way, so a non-ASCII marker would still match (today's
    markers are ASCII English stems, the known limit for non-English missing-clause detection)."""
    return any(
        unicodedata.normalize("NFKC", m).lower() in document_norm
        for m in ABSENCE_MARKERS.get(component, ())
    )


def relax_for_type(components: list[dict], detected_type: str | None) -> list[dict]:
    """Calibrate the verified components for the contract type before scoring + display: a 'missing' on a
    component this type does not need becomes 'not_applicable' (excluded, never floored), and a benign flag
    for this type is dropped. A no-op for types with no entry. Returns a new list (inputs untouched)."""
    optional = TYPE_OPTIONAL_COMPONENTS.get(detected_type or "", frozenset())
    benign = TYPE_BENIGN_FLAGS.get(detected_type or "", frozenset())
    if not optional and not benign:
        return components
    out: list[dict] = []
    for original in components:
        c = dict(original)
        if c.get("component") in optional and c.get("status") == "missing":
            c["status"] = "not_applicable"
            c["clause_excerpt"] = ""
            c["red_flag_tag"] = None
        elif c.get("red_flag_tag") in benign:
            c["red_flag_tag"] = None
        out.append(c)
    return out


# ── the deterministic score (pure code) ──
def score(components: list[dict], *, forced_band: str | None = None) -> dict:
    """Compute the operator-only 0-100 number, the four axis indicators, and the owner-facing band.

    `components` are the VERIFIED findings (status already coerced). `forced_band` (e.g. for an
    out-of-scope contract) overrides upward to seek_professional_help. Returns:
      { balance_score: int|None, overall_band: str, axes: [{axis, indicator}], floor_applied: bool }
    The number is suppressed (None) when too few components are applicable, so a thin document can never
    look confidently balanced on an inflated denominator.
    """
    applicable = [c for c in components if c.get("status") != "not_applicable"]
    by_key = {c["component"]: c for c in applicable if c.get("component") in WEIGHTS}
    flags = {c.get("red_flag_tag") for c in applicable if c.get("red_flag_tag")}

    awarded = sum(WEIGHTS[k] * STATUS_FRACTION.get(by_key[k]["status"], 0.0) for k in by_key)
    max_points = sum(WEIGHTS[k] for k in by_key)
    enough = len(by_key) >= 4 and max_points > 0
    balance_score: int | None = round(100 * awarded / max_points) if enough else None

    any_needs_attention = any(c["status"] == "needs_attention" for c in by_key.values())
    missing_high = any(
        by_key[k]["status"] == "missing" and WEIGHTS[k] >= 3 for k in by_key
    )
    severe = bool(flags & SEVERE_RED_FLAGS)
    floor = any_needs_attention or missing_high or severe

    band = _band_from_score(balance_score)
    if floor and band in ("looks_balanced", "few_things_to_clarify"):
        band = "several_points_to_review"
    if not enough and band == "looks_balanced":
        band = "few_things_to_clarify"  # never claim balanced without enough to read
    if forced_band and OVERALL_BANDS.index(forced_band) > OVERALL_BANDS.index(band):
        band = forced_band

    return {
        "balance_score": balance_score,
        "overall_band": band,
        "axes": _axes(by_key, flags),
        "floor_applied": floor,
    }


def _band_from_score(balance_score: int | None) -> str:
    if balance_score is None:
        return "several_points_to_review"
    if balance_score >= 85:
        return "looks_balanced"
    if balance_score >= 65:
        return "few_things_to_clarify"
    if balance_score >= 40:
        return "several_points_to_review"
    return "seek_professional_help"


_ONE_SIDED = frozenset(
    {"one_sided_indemnity", "unilateral_termination", "no_liability_cap_found", "ip_before_payment",
     "penalty_clause_present", "hidden_restrictive_covenant"}
)


def _axes(by_key: dict[str, dict], flags: set) -> list[dict]:
    return [
        {"axis": "completeness", "indicator": _completeness(by_key)},
        {"axis": "clarity", "indicator": _clarity(by_key, flags)},
        {"axis": "balance", "indicator": _balance(by_key, flags)},
        {"axis": "risk_exposure", "indicator": _risk(by_key, flags)},
    ]


def _completeness(by_key: dict[str, dict]) -> str:
    missing = [k for k in by_key if by_key[k]["status"] == "missing" and WEIGHTS[k] >= 2]
    if not missing:
        return "looks_standard"
    return "worth_a_look" if len(missing) == 1 else "worth_attention"


def _clarity(by_key: dict[str, dict], flags: set) -> str:
    ic = by_key.get("internal_consistency", {}).get("status")
    if ic == "needs_attention" or "unfilled_blank" in flags:
        return "worth_attention"
    if ic == "worth_checking" or "vague_scope" in flags:
        return "worth_a_look"
    return "looks_standard"


def _balance(by_key: dict[str, dict], flags: set) -> str:
    if flags & _ONE_SIDED:
        return "worth_attention"
    if any(by_key.get(k, {}).get("status") == "worth_checking" for k in ("liability_and_risk", "termination_and_exit", "ip_and_confidentiality")):
        return "worth_a_look"
    return "looks_standard"


def _risk(by_key: dict[str, dict], flags: set) -> str:
    if any(c["status"] == "needs_attention" for c in by_key.values()) or (flags & SEVERE_RED_FLAGS):
        return "worth_attention"
    if any(by_key[k]["status"] == "worth_checking" and WEIGHTS[k] >= 3 for k in by_key) or flags:
        return "worth_a_look"
    return "looks_standard"
