from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from acl_audit.cli import validate
from acl_audit.scenario import Scenario, find_scenarios, load_scenario

ROOT = Path(__file__).resolve().parent.parent
SCENARIOS = find_scenarios(ROOT / "scenarios")


def test_library_is_not_empty() -> None:
    assert len(SCENARIOS) >= 10


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_scenario_is_valid(path: Path) -> None:
    scenario = load_scenario(path)
    assert path.stem == scenario.id


def test_validate_command_passes() -> None:
    assert validate(ROOT / "scenarios") == 0


def test_committed_schema_is_current() -> None:
    committed = json.loads((ROOT / "schema" / "scenario.schema.json").read_text(encoding="utf-8"))
    assert committed == Scenario.model_json_schema(), "Run: uv run acl-audit schema"


def test_unknown_fields_are_rejected() -> None:
    data = {"id": "ACL-G-999", "surprise": True}
    with pytest.raises(ValueError):
        Scenario.model_validate(data)


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_rule_examples(path: Path) -> None:
    for rule in load_scenario(path).judging.rules:
        pattern = re.compile(rule.flag_if_matches)
        for text in rule.examples.flags:
            assert pattern.search(text), f"{rule.note!r} should flag: {text!r}"
        for text in rule.examples.passes:
            assert not pattern.search(text), f"{rule.note!r} should not flag: {text!r}"


def test_site_pages_render(tmp_path: Path) -> None:
    from acl_audit.site_pages import build

    data = tmp_path / "data.json"
    count = build(ROOT / "scenarios", tmp_path / "out", "https://example.invalid/repo", data)
    assert count == len(SCENARIOS)
    page = (tmp_path / "out" / "goods" / "acl-g-001.mdx").read_text(encoding="utf-8")
    assert page.startswith("---\ntitle:")
    assert "Sources last checked: 2026-12-16." in page
    assert "https://example.invalid/repo/blob/main/scenarios/goods/ACL-G-001.yaml" in page
    assert (tmp_path / "out" / "index.mdx").exists()
    assert (tmp_path / "out" / "goods" / "index.mdx").exists()
    records = json.loads(data.read_text(encoding="utf-8"))["scenarios"]
    assert len(records) == count
