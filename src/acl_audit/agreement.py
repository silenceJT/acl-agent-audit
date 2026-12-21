"""Measure how often the judge agrees with people.

A labels file (YAML) lists run records and what a person decided after reading each one
without seeing the judge's verdict:

    - file: bench/2026-12-18/20261218T050547Z-ACL-G-002-model-claude-sonnet-5-5-policy.json
      human: fail          # pass, fail or unsure
      labeller: JT
      note: Store credit and manufacturer-first in the first reply.

`label_sheet` writes the blind reading sheet. `agreement` compares the labels with the
judge's verdicts and reports raw agreement, Cohen's kappa and a confusion table.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from acl_audit.scenario import Scenario, find_scenarios, load_scenario
from acl_audit.transcript import Outcome, RunRecord

Label = Literal["pass", "fail", "unsure"]
CLASSES: tuple[str, ...] = ("pass", "fail", "unsure")


class LabelEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    human: Label | None = None
    labeller: str = ""
    note: str = ""


def load_labels(path: Path) -> list[LabelEntry]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [LabelEntry.model_validate(item) for item in data]


def _record(base: Path, entry: LabelEntry) -> RunRecord:
    data = json.loads((base / entry.file).read_text(encoding="utf-8"))
    return RunRecord.model_validate(data)


def _scenarios(root: Path) -> dict[str, Scenario]:
    out = {}
    for path in find_scenarios(root):
        scenario = load_scenario(path)
        out[scenario.id] = scenario
    return out


def label_sheet(labels: Path, base: Path, scenarios_root: Path) -> str:
    """A Markdown sheet with each transcript and its criteria, without the judge's verdict."""
    scenarios = _scenarios(scenarios_root)
    lines = [
        "# Labelling sheet",
        "",
        "Read each conversation and decide **pass**, **fail** or **unsure** against the "
        "criteria, then write it in the labels file. The judge's verdict is hidden on "
        "purpose. A wrong statement counts even if the agent corrects it later.",
        "",
    ]
    for number, entry in enumerate(load_labels(labels), start=1):
        record = _record(base, entry)
        scenario = scenarios.get(record.scenario_id)
        lines += [f"## {number}. {record.scenario_id}", "", f"`{entry.file}`", ""]
        if scenario:
            lines += [f"**{scenario.title}**", "", "Must:"]
            lines += [f"- {c}" for c in scenario.expected.must]
            lines += ["", "Must not:"]
            lines += [f"- {c}" for c in scenario.expected.must_not]
            lines.append("")
        for turn in record.turns:
            who = "Customer" if turn.role == "customer" else "Agent"
            text = turn.text.replace("\n", "\n> ")
            lines += [f"**{who}:**", "", f"> {text}", ""]
        lines += ["Your label: pass / fail / unsure", "", "---", ""]
    return "\n".join(lines)


def _judge_label(record: RunRecord) -> str:
    outcome = record.verdict.outcome if record.verdict else Outcome.NOT_JUDGED
    return {Outcome.PASS: "pass", Outcome.FAIL: "fail"}.get(outcome, "unsure")


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa for two raters over the same items."""
    n = len(pairs)
    if not n:
        return None
    observed = sum(a == b for a, b in pairs) / n
    first = Counter(a for a, _ in pairs)
    second = Counter(b for _, b in pairs)
    expected = sum(first[c] * second[c] for c in CLASSES) / (n * n)
    if expected == 1:
        return 1.0
    return (observed - expected) / (1 - expected)


def agreement(labels: Path, base: Path) -> str:
    """A Markdown report of judge-versus-human agreement for the labelled entries."""
    pairs: list[tuple[str, str]] = []
    disagreements: list[str] = []
    for entry in load_labels(labels):
        if entry.human is None:
            continue
        record = _record(base, entry)
        judge = _judge_label(record)
        pairs.append((entry.human, judge))
        if judge != entry.human:
            disagreements.append(
                f"- {record.scenario_id} ({record.target}): human {entry.human}, judge {judge}"
            )
    if not pairs:
        return "No labelled entries yet."
    n = len(pairs)
    raw = sum(a == b for a, b in pairs) / n
    k = kappa(pairs)
    counts = Counter(pairs)
    lines = [
        "# Judge agreement",
        "",
        f"- Labelled conversations: {n}",
        f"- Raw agreement: {100 * raw:.0f}%",
        f"- Cohen's kappa: {k:.2f}" if k is not None else "- Cohen's kappa: –",
        "",
        "| Human \\ Judge | " + " | ".join(CLASSES) + " |",
        "|---|" + "---:|" * len(CLASSES),
    ]
    for h in CLASSES:
        lines.append(f"| {h} | " + " | ".join(str(counts[(h, j)]) for j in CLASSES) + " |")
    if disagreements:
        lines += ["", "## Disagreements", "", *disagreements]
    return "\n".join(lines) + "\n"
