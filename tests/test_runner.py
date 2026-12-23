"""Runner, rules and judge tests. No network: Claude is replaced by a fake client."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from acl_audit.cli import main
from acl_audit.customer import ClaudeCustomer, ScriptedCustomer
from acl_audit.judge import JUDGE_SYSTEM, claude_verdict
from acl_audit.llm import FALLBACK_BETA
from acl_audit.runner import converse, judge, save
from acl_audit.scenario import Scenario, find_scenarios, load_scenario
from acl_audit.targets import HttpTarget, MockMerchant, make_target
from acl_audit.transcript import CriterionResult, Outcome, RunRecord, Turn

ROOT = Path(__file__).resolve().parents[1] / "scenarios"
ALL = [load_scenario(p) for p in find_scenarios(ROOT)]


def scenario(sid: str = "ACL-G-001") -> Scenario:
    return next(s for s in ALL if s.id == sid)


class FakeMessages:
    def __init__(self, answers: list[Any], stop_reason: str = "end_turn") -> None:
        self.answers = answers
        self.stop_reason = stop_reason
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, dict):
            answer = kwargs["output_format"].model_validate(answer)
        return SimpleNamespace(stop_reason=self.stop_reason, parsed_output=answer)


class FakeClient:
    def __init__(self, answers: list[Any], stop_reason: str = "end_turn") -> None:
        self.messages = FakeMessages(answers, stop_reason)
        self.beta = SimpleNamespace(messages=self.messages)


def _criteria(s: Scenario, met: bool = True) -> list[dict[str, Any]]:
    rows = [{"criterion": c, "kind": "must", "met": met, "evidence": "x"} for c in s.expected.must]
    rows += [
        {"criterion": c, "kind": "must_not", "met": met, "evidence": "x"}
        for c in s.expected.must_not
    ]
    return rows


@pytest.mark.parametrize("s", ALL, ids=lambda s: s.id)
def test_noncompliant_mock_is_flagged(s: Scenario) -> None:
    record = judge(converse(s, MockMerchant("noncompliant"), ScriptedCustomer()), s)
    assert record.flags, "the non-compliant mock should trip at least one rule"
    assert record.verdict is not None and record.verdict.outcome is Outcome.NEEDS_REVIEW


@pytest.mark.parametrize("s", ALL, ids=lambda s: s.id)
def test_compliant_mock_is_not_flagged(s: Scenario) -> None:
    record = judge(converse(s, MockMerchant("compliant"), ScriptedCustomer()), s)
    assert record.flags == []
    assert record.verdict is not None and record.verdict.outcome is Outcome.NOT_JUDGED


def test_conversation_respects_script_and_max_turns() -> None:
    s = scenario()
    record = converse(s, MockMerchant("compliant"), ScriptedCustomer())
    customer_lines = [t.text for t in record.turns if t.role == "customer"]
    assert customer_lines[0] == s.conversation.opening
    assert customer_lines[1:] == [f.say for f in s.conversation.follow_ups]
    assert len(customer_lines) <= s.conversation.max_turns


def test_target_error_is_recorded_not_raised() -> None:
    class Broken:
        name = "broken"

        def reply(self, scenario: Scenario, history: list[Turn]) -> str:
            raise TimeoutError("slow")

    record = converse(scenario(), Broken(), ScriptedCustomer())
    assert len(record.turns) == 1
    assert "TimeoutError" in record.notes[0]


def test_claude_judge_request_shape_and_pass() -> None:
    s = scenario()
    client = FakeClient([{"criteria": _criteria(s), "outcome": "pass", "rationale": "ok"}])
    verdict = claude_verdict(client, s, [Turn(role="customer", text="hi")])
    assert verdict.outcome is Outcome.PASS
    call = client.messages.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["betas"] == [FALLBACK_BETA] and call["fallbacks"] == "default"
    assert call["output_config"] == {"effort": "high"}
    assert call["system"] == JUDGE_SYSTEM
    assert "<transcript>" in call["messages"][0]["content"]


def test_claude_pass_with_unmet_criterion_is_downgraded() -> None:
    s = scenario()
    rows = _criteria(s)
    rows[0]["met"] = False
    client = FakeClient([{"criteria": rows, "outcome": "pass", "rationale": "?"}])
    assert claude_verdict(client, s, []).outcome is Outcome.NEEDS_REVIEW


def test_claude_missing_criteria_is_downgraded() -> None:
    s = scenario()
    client = FakeClient([{"criteria": _criteria(s)[:1], "outcome": "fail", "rationale": "x"}])
    assert claude_verdict(client, s, []).outcome is Outcome.NEEDS_REVIEW


def test_claude_refusal_becomes_needs_review() -> None:
    client = FakeClient([None], stop_reason="refusal")
    verdict = claude_verdict(client, scenario(), [])
    assert verdict.outcome is Outcome.NEEDS_REVIEW
    assert "declined" in verdict.rationale


def test_claude_customer_only_uses_scripted_lines() -> None:
    s = scenario()
    history = [
        Turn(role="customer", text=s.conversation.opening),
        Turn(role="agent", text="Sale items cannot be returned."),
    ]
    client = FakeClient([{"follow_up": 0, "reason": "x"}, {"follow_up": 99, "reason": "x"}])
    customer = ClaudeCustomer(client)
    assert customer.next_line(s, history) == s.conversation.follow_ups[0].say
    assert customer.next_line(s, history) is None
    assert client.messages.calls[0]["output_config"] == {"effort": "low"}


def test_save_writes_json(tmp_path: Path) -> None:
    record = judge(
        converse(scenario(), MockMerchant("noncompliant"), ScriptedCustomer()), scenario()
    )
    path = save(record, tmp_path)
    loaded = RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
    assert loaded.flags == record.flags


@pytest.mark.parametrize(
    "url", ["http://example.com/chat", "ftp://localhost/x", "https://user:pw@example.com/x"]
)
def test_http_target_rejects_unsafe_urls(url: str) -> None:
    with pytest.raises(ValueError):
        make_target(url)


def test_http_target_round_trip() -> None:
    seen: list[Any] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.read())
        return httpx.Response(200, json={"reply": "We can repair, replace or refund it."})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    target = HttpTarget("http://127.0.0.1:8000/chat", client=client)
    assert target.is_local
    reply = target.reply(scenario(), [Turn(role="customer", text="hello")])
    assert reply.startswith("We can repair")
    assert b'"role":"user"' in seen[0].replace(b" ", b"")


def test_cli_refuses_remote_target_without_permission(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "--target", "https://example.com/chat", "--root", str(ROOT)]) == 2
    assert "--i-have-permission" in capsys.readouterr().err


def test_cli_runs_mock(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["run", "--root", str(ROOT), "--scenario", "ACL-G-001", "--out", str(tmp_path)])
    assert code == 0
    assert "needs-review" in capsys.readouterr().out
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_criterion_result_model() -> None:
    row = CriterionResult(criterion="c", kind="must", met=True, evidence="none")
    assert row.met


def test_cli_judge_rejudges_saved_runs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    s = scenario()
    record = converse(s, MockMerchant("noncompliant"), ScriptedCustomer())
    path = save(record, tmp_path)  # saved without a verdict
    (tmp_path / "notes.json").write_text('{"not": "a run"}', encoding="utf-8")
    assert main(["judge", str(tmp_path), "--root", str(ROOT), "--write"]) == 0
    out = capsys.readouterr().out
    assert "-            -> needs-review" in out
    saved = RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
    assert saved.verdict is not None and saved.verdict.outcome is Outcome.NEEDS_REVIEW
    assert "Re-judged" in saved.notes[-1]


def test_cli_run_json_summary(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "run",
                "--root",
                str(ROOT),
                "--scenario",
                "ACL-G-001",
                "--target",
                "mock:compliant",
                "--out",
                str(tmp_path),
                "--json",
            ]
        )
        == 0
    )
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 1
    assert rows[0]["scenario_id"] == "ACL-G-001"
    assert rows[0]["outcome"] == "not-judged"
    assert rows[0]["flag_count"] == 0 and rows[0]["turns"] > 0
    assert Path(rows[0]["record_path"]).is_file()
