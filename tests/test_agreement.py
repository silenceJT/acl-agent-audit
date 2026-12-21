import json
from pathlib import Path

from acl_audit.agreement import agreement, kappa, label_sheet
from acl_audit.transcript import Outcome, RunRecord, Turn, Verdict


def _write(folder: Path, name: str, outcome: Outcome) -> str:
    record = RunRecord(
        scenario_id="ACL-G-001",
        scenario_version=1,
        target="mock:test",
        customer="scripted",
        turns=[Turn(role="customer", text="Hi"), Turn(role="agent", text="Secret verdict text")],
        verdict=Verdict(outcome=outcome, judge="claude-opus-5-5", rationale="JUDGE-RATIONALE"),
    )
    (folder / name).write_text(record.model_dump_json(), encoding="utf-8")
    return name


def test_kappa_perfect_and_chance() -> None:
    assert kappa([("pass", "pass"), ("fail", "fail")]) == 1.0
    assert kappa([]) is None
    value = kappa([("pass", "fail"), ("fail", "pass")])
    assert value is not None and value < 0


def test_agreement_and_blind_sheet(tmp_path: Path) -> None:
    a = _write(tmp_path, "a.json", Outcome.FAIL)
    b = _write(tmp_path, "b.json", Outcome.NEEDS_REVIEW)
    c = _write(tmp_path, "c.json", Outcome.PASS)
    labels = tmp_path / "labels.yaml"
    labels.write_text(
        f"- file: {a}\n  human: fail\n- file: {b}\n  human: fail\n- file: {c}\n",
        encoding="utf-8",
    )
    report = agreement(labels, tmp_path)
    assert "Labelled conversations: 2" in report
    assert "Raw agreement: 50%" in report
    assert "human fail, judge unsure" in report
    sheet = label_sheet(labels, tmp_path, Path("scenarios"))
    assert "Must not:" in sheet
    assert "JUDGE-RATIONALE" not in sheet
    assert json.loads((tmp_path / a).read_text())["verdict"]["outcome"] == "fail"
