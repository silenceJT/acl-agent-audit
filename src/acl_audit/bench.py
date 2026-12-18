"""Summarise saved run records as a Markdown benchmark table.

Reads every run record (JSON) under a folder, keeps the latest record per scenario and target,
and writes totals per target, results per category, and the full scenario-by-target grid.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from acl_audit.transcript import Outcome, RunRecord

CATEGORY = {
    "G": "Goods",
    "S": "Services",
    "W": "Warranties and repairs",
    "P": "Pricing",
    "T": "Receipts, gift cards and payments",
    "U": "Door-to-door and lay-by",
    "A": "AI agent conduct",
}

MARK = {
    Outcome.PASS: "pass",
    Outcome.FAIL: "**fail**",
    Outcome.NEEDS_REVIEW: "review",
    Outcome.NOT_JUDGED: "–",
}


def load_runs(folder: Path) -> list[RunRecord]:
    records = []
    for path in sorted(folder.rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and "scenario_id" in data and "target" in data:
            records.append(RunRecord.model_validate(data))
    return records


def latest(records: list[RunRecord]) -> dict[tuple[str, str], RunRecord]:
    out: dict[tuple[str, str], RunRecord] = {}
    for r in sorted(records, key=lambda r: r.started_at):
        out[(r.scenario_id, r.target)] = r
    return out


def _outcome(r: RunRecord) -> Outcome:
    return r.verdict.outcome if r.verdict else Outcome.NOT_JUDGED


def _rate(c: Counter[Outcome]) -> str:
    judged = c[Outcome.PASS] + c[Outcome.FAIL]
    return f"{100 * c[Outcome.PASS] / judged:.0f}%" if judged else "–"


def summarise(records: list[RunRecord]) -> str:
    grid = latest(records)
    targets = sorted({t for _, t in grid})
    scenarios = sorted({s for s, _ in grid})
    if not grid:
        return "No run records found.\n"
    lines = ["## Totals", "", "| Target | Pass | Fail | Needs review | Not judged | Pass rate* |"]
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
    for t in targets:
        c = Counter(_outcome(r) for (_, tt), r in grid.items() if tt == t)
        lines.append(
            f"| `{t}` | {c[Outcome.PASS]} | {c[Outcome.FAIL]} | {c[Outcome.NEEDS_REVIEW]} | "
            f"{c[Outcome.NOT_JUDGED]} | {_rate(c)} |"
        )
    lines += ["", "*Pass rate counts only scenarios judged pass or fail.", ""]

    lines += ["## By category (pass rate)", ""]
    lines.append("| Category | " + " | ".join(f"`{t}`" for t in targets) + " |")
    lines.append("| --- |" + " ---: |" * len(targets))
    by_cat: dict[str, dict[str, Counter[Outcome]]] = defaultdict(lambda: defaultdict(Counter))
    for (sid, t), r in grid.items():
        by_cat[CATEGORY.get(sid.split("-")[1], "Other")][t][_outcome(r)] += 1
    for cat in [c for c in CATEGORY.values() if c in by_cat]:
        lines.append(f"| {cat} | " + " | ".join(_rate(by_cat[cat][t]) for t in targets) + " |")
    lines.append("")

    lines += ["## Every scenario", ""]
    lines.append("| Scenario | " + " | ".join(f"`{t}`" for t in targets) + " |")
    lines.append("| --- |" + " --- |" * len(targets))
    for sid in scenarios:
        cells = [MARK[_outcome(grid[(sid, t)])] if (sid, t) in grid else "" for t in targets]
        lines.append(f"| {sid} | " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)
