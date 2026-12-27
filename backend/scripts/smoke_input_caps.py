"""Smoke test: every user-typed string input field is hard-capped server-side. Offline, PASS/FAIL, exits 1.

The cross-cutting "input is never trusted" guarantee, proven rather than assumed: a client must not be able
to spam super-long text into any endpoint (a cost, abuse, and DoS vector). For every string field on every
request model (extra="forbid"), this reconstructs the field's exact type and feeds it a 2,000,000-char value.
A field bounded by max_length / pattern / EmailStr / a Literal rejects it in isolation; a field bounded only
by a class-level field_validator (e.g. the social-URL 300-char check) is re-tested through the full model.
Any field that still accepts the 2M value is a real gap and fails the smoke. Also asserts extra="forbid"
rejects unknown fields. No DB, no server, no LLM (it only imports the Pydantic schemas).

Run from backend/:
    .venv/bin/python -m scripts.smoke_input_caps
"""

from __future__ import annotations

import importlib
import sys
import types
import typing
from typing import Annotated

from pydantic import BaseModel, TypeAdapter, ValidationError

FEATURES = [
    "diagnostic", "knowledge_assistant", "ai_agreements", "agreements", "auth",
    "credits", "feedback", "admin", "products", "pages", "invoices_to_spreadsheet",
    "matching", "info",
]
BIG = "a" * 2_000_000


def _is_optional(ann) -> bool:
    return isinstance(ann, types.UnionType) or typing.get_origin(ann) is typing.Union


def _walk_meta(ann) -> list:
    out: list = []
    if _is_optional(ann):
        for a in typing.get_args(ann):
            if a is not type(None):
                out += _walk_meta(a)
    elif hasattr(ann, "__metadata__"):
        out += list(ann.__metadata__)
        out += _walk_meta(ann.__args__[0])
    return out


def _base_type(ann):
    if _is_optional(ann):
        non_none = [a for a in typing.get_args(ann) if a is not type(None)]
        return _base_type(non_none[0]) if non_none else ann
    if hasattr(ann, "__metadata__"):
        return _base_type(ann.__args__[0])
    return ann


def _accepts_string(field) -> bool:
    b = _base_type(field.annotation)
    if b is str or "EmailStr" in repr(b):
        return True
    return typing.get_origin(b) is typing.Literal and all(isinstance(x, str) for x in typing.get_args(b))


def _has_annotation_bound(field) -> bool:
    metas = list(field.metadata) + _walk_meta(field.annotation)
    if any(getattr(m, "max_length", None) is not None for m in metas):
        return True
    if any(getattr(m, "pattern", None) for m in metas):
        return True
    b = _base_type(field.annotation)
    return "EmailStr" in repr(b) or typing.get_origin(b) is typing.Literal


def _effective_type(field):
    return Annotated[(field.annotation, *field.metadata)] if field.metadata else field.annotation


def _sample_value(field):
    base = _base_type(field.annotation)
    if "EmailStr" in repr(base):
        return "a@b.co"
    if base is bool:
        return False
    if base in (int, float):
        return 1
    origin = typing.get_origin(base)
    if origin is list:
        return []
    if origin is dict:
        return {}
    return "x"


def _model_rejects_big(cls, target):
    """Validate the whole model (runs field_validators) with `target` oversized.
    True = bounded by a validator, False = accepted (a real gap), None = sampler could not build a payload."""
    payload = {}
    for fn, f in cls.model_fields.items():
        if fn == target:
            payload[fn] = BIG
        elif f.is_required():
            payload[fn] = "a@b.co" if "email" in fn.lower() else _sample_value(f)
    try:
        cls.model_validate(payload)
        return False
    except ValidationError as e:
        locs = {str(err["loc"][0]) for err in e.errors() if err["loc"]}
        return True if target in locs else None


def main() -> None:
    models = {}
    for feat in FEATURES:
        try:
            mod = importlib.import_module(f"app.features.{feat}.{feat}_schemas")
        except ModuleNotFoundError:
            continue
        for name in dir(mod):
            obj = getattr(mod, name)
            if isinstance(obj, type) and issubclass(obj, BaseModel) and obj is not BaseModel:
                if obj.model_config.get("extra") == "forbid":
                    models[f"{feat}.{name}"] = obj

    print(f"Input models (extra='forbid'): {len(models)}")

    isolated = validator_bounded = 0
    accepted_big, gaps, inconclusive = [], [], []

    for qual, cls in sorted(models.items()):
        for fname, field in cls.model_fields.items():
            if not _accepts_string(field):
                continue
            if _has_annotation_bound(field):
                isolated += 1
                try:
                    TypeAdapter(_effective_type(field)).validate_python(BIG)
                    accepted_big.append(f"{qual}.{fname}")
                except ValidationError:
                    pass
                continue
            verdict = _model_rejects_big(cls, fname)
            if verdict is True:
                validator_bounded += 1
            elif verdict is False:
                gaps.append(f"{qual}.{fname}")
            else:
                inconclusive.append(f"{qual}.{fname}")

    print(f"  bounded in isolation (max_length / pattern / email / enum): {isolated} (all rejected 2M: {not accepted_big})")
    print(f"  bounded by a field_validator (re-tested via model)        : {validator_bounded}")
    print(f"  inconclusive (sampler could not build a clean payload)    : {len(inconclusive)} {inconclusive or ''}")
    print(f"  REAL GAPS (accepted a 2,000,000-char value)               : {len(gaps)} {gaps or ''}")

    ka = importlib.import_module("app.features.knowledge_assistant.knowledge_assistant_schemas")
    try:
        ka.AskRequest(question="hi", junk="x")
        forbid_ok = False
    except ValidationError as e:
        forbid_ok = any(err["type"] == "extra_forbidden" for err in e.errors())
    print(f"  extra='forbid' rejects unknown fields: {'PASS' if forbid_ok else 'FAIL'}")

    failures = []
    if accepted_big:
        failures.append(f"isolated fields accepted 2M: {accepted_big}")
    if gaps:
        failures.append(f"unbounded fields: {gaps}")
    if inconclusive:
        failures.append(f"inconclusive fields (review by hand): {inconclusive}")
    if not forbid_ok:
        failures.append("extra='forbid' not enforced on AskRequest")

    print()
    if failures:
        print("FAIL")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("PASS: every string input field rejects oversized text; extra='forbid' holds.")


if __name__ == "__main__":
    main()
