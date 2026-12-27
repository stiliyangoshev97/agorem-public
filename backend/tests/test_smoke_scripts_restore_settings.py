"""A smoke script must restore the operator's real `app_settings`, never a hardcoded seed.

The smokes run against the DEV database and temporarily widen caps and ceilings. If a teardown writes back a
LITERAL, it writes back whatever the value was on the day the script was authored, silently reverting every
migration that has moved it since. This has bitten twice: `smoke_knowledge_assistant` used to hardcode the
Knowledge Assistant product to `coming_soon` (resetting a live product on every run), and its teardown then
restored `knowledge_retrieval_max_distance` to the original seed of 0.55, undoing migrations 0054 and 0055
which had raised it to 0.90 precisely because 0.55 under-retrieved real facts.

The rule is structural and cheap to check: inside a `finally:` block, an `app_settings` write must take its
value from a name captured before the override, never from a constant. Pure static analysis, no DB, no LLM.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

SCRIPTS = sorted((pathlib.Path(__file__).resolve().parents[1] / "scripts").glob("smoke_*.py"))


def _literal_settings_restores(path: pathlib.Path) -> list[str]:
    """Every `app_settings` write in a `finally:` block whose value is a literal."""
    source = path.read_text()
    findings: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Try):
            continue
        for statement in node.finalbody:
            for call in ast.walk(statement):
                if not isinstance(call, ast.Call):
                    continue
                segment = ast.get_source_segment(source, call) or ""
                # `await _set_setting("key", 0.55)`
                if (
                    isinstance(call.func, ast.Name)
                    and call.func.id == "_set_setting"
                    and len(call.args) >= 2
                    and isinstance(call.args[1], ast.Constant)
                ):
                    findings.append(f"{path.name}:{call.lineno}: {segment[:90]}")
                # `update(AppSetting).where(...).values(value=50)`
                if (
                    isinstance(call.func, ast.Attribute)
                    and call.func.attr == "values"
                    and "AppSetting" in segment
                ):
                    for keyword in call.keywords:
                        if keyword.arg == "value" and isinstance(keyword.value, ast.Constant):
                            findings.append(f"{path.name}:{call.lineno}: {segment[:90]}")
    return findings


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_teardown_restores_a_captured_value_not_a_literal(script: pathlib.Path):
    findings = _literal_settings_restores(script)
    assert not findings, (
        "A smoke teardown writes a hardcoded app_settings value back into the dev DB. Capture the operator's "
        "real value before overriding it and restore that name instead:\n  " + "\n  ".join(findings)
    )


def test_the_checker_actually_catches_a_hardcoded_restore():
    """Falsify the checker itself, so a silently-passing rule cannot give false comfort."""
    bad = ast.parse(
        "async def main():\n"
        "    try:\n"
        "        pass\n"
        "    finally:\n"
        '        await _set_setting("knowledge_retrieval_max_distance", 0.55)\n'
    )
    assert bad  # the sample parses
    tmp = pathlib.Path(__file__).parent / "_checker_probe.py"
    tmp.write_text(
        "async def main():\n"
        "    try:\n"
        "        pass\n"
        "    finally:\n"
        '        await _set_setting("knowledge_retrieval_max_distance", 0.55)\n'
        "        await s.execute(update(AppSetting).where(AppSetting.key == 'x').values(value=50))\n"
    )
    try:
        findings = _literal_settings_restores(tmp)
        assert len(findings) == 2, findings
    finally:
        tmp.unlink()


def test_a_captured_name_restore_passes_the_checker():
    """The fixed shape must NOT trip the rule, or the test is just banning teardowns."""
    tmp = pathlib.Path(__file__).parent / "_checker_probe_ok.py"
    tmp.write_text(
        "async def main():\n"
        "    original = await _get_setting('knowledge_retrieval_max_distance')\n"
        "    try:\n"
        "        pass\n"
        "    finally:\n"
        "        await _set_setting('knowledge_retrieval_max_distance', original)\n"
        "        await s.execute(update(AppSetting).where(AppSetting.key == 'x').values(value=original))\n"
    )
    try:
        assert _literal_settings_restores(tmp) == []
    finally:
        tmp.unlink()
