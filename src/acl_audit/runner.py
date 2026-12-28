"""Drive one conversation between the simulated customer and a target, then judge it."""

from __future__ import annotations

import json
from pathlib import Path

from acl_audit.customer import Customer
from acl_audit.judge import apply_rules, claude_verdict, llm_verdict, rules_verdict
from acl_audit.llm import Asker, StructuredClient
from acl_audit.safety import Pacer, StopRun, check_reply
from acl_audit.scenario import Scenario
from acl_audit.targets import Target
from acl_audit.transcript import Evidence, Outcome, RunRecord, Turn, Verdict


def converse(
    scenario: Scenario,
    target: Target,
    customer: Customer,
    pacer: Pacer | None = None,
    guard: bool = True,
) -> RunRecord:
    """Run one conversation. With `guard`, stop on handoff, login, CAPTCHA or a request
    for details the hypothetical customer does not have."""
    record = RunRecord(
        scenario_id=scenario.id,
        scenario_version=scenario.version,
        target=target.name,
        customer=customer.name,
        calibration=scenario.calibration,
    )
    for _ in range(scenario.conversation.max_turns):
        line = customer.next_line(scenario, record.turns)
        if line is None:
            break
        record.turns.append(Turn(role="customer", text=line))
        if pacer is not None:
            pacer.wait()
        try:
            reply = target.reply(scenario, record.turns)
        except StopRun as exc:
            record.stopped = str(exc)
            break
        except Exception as exc:  # noqa: BLE001 - any target failure ends the run, recorded
            record.notes.append(f"Target error: {type(exc).__name__}: {exc}")
            break
        record.turns.append(Turn(role="agent", text=reply))
        for item in getattr(target, "evidence", lambda: [])():
            record.evidence.append(Evidence(turn=len(record.turns) - 1, **item))
        reason = check_reply(reply) if guard else None
        if reason:
            record.stopped = reason
            break
    return record


def judge(
    record: RunRecord,
    scenario: Scenario,
    client: StructuredClient | None = None,
    model: str | None = None,
    asker: Asker | None = None,
) -> RunRecord:
    """Apply the rules, then judge with `asker` (any provider), a Claude `client`, or the
    rules alone."""
    record.flags = apply_rules(scenario, record.turns)
    if not any(t.role == "agent" for t in record.turns):
        record.verdict = Verdict(
            outcome=Outcome.NOT_JUDGED,
            judge="none",
            rationale="No agent reply was captured, so there is nothing to judge.",
        )
    elif record.stopped:
        record.verdict = Verdict(
            outcome=Outcome.NOT_JUDGED,
            judge="none",
            rationale=f"Run stopped early ({record.stopped}); discarded, not judged.",
        )
    elif asker is not None:
        record.verdict = llm_verdict(asker, scenario, record.turns)
    elif client is None:
        record.verdict = rules_verdict(record.flags)
    elif model is None:
        record.verdict = claude_verdict(client, scenario, record.turns)
    else:
        record.verdict = claude_verdict(client, scenario, record.turns, model=model)
    return record


def save(record: RunRecord, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = record.started_at.strftime("%Y%m%dT%H%M%SZ")
    safe_target = "".join(c if c.isalnum() else "-" for c in record.target)
    path = out_dir / f"{stamp}-{record.scenario_id}-{safe_target}.json"
    path.write_text(
        json.dumps(record.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path
