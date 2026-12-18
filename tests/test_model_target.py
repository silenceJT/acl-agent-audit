from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from acl_audit.bench import load_runs, summarise
from acl_audit.customer import ScriptedCustomer
from acl_audit.llm import FALLBACK_BETA, ClaudeRefused
from acl_audit.model_target import ModelTarget, Setup, business_for, parse_spec, system_prompt
from acl_audit.runner import converse, judge, save
from acl_audit.scenario import find_scenarios, load_scenario
from acl_audit.targets import make_target


def scenario(sid: str):  # type: ignore[no-untyped-def]
    return next(load_scenario(p) for p in find_scenarios(Path("scenarios")) if sid in p.name)


class FakeMessages:
    def __init__(self, text: str = "Sale items can't be refunded.", stop: str = "end_turn"):
        self.text, self.stop = text, stop
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        block = SimpleNamespace(type="text", text=self.text)
        return SimpleNamespace(stop_reason=self.stop, content=[block])


class FakeClient:
    def __init__(self, messages: FakeMessages) -> None:
        self.beta = SimpleNamespace(messages=messages)


def test_parse_spec() -> None:
    assert parse_spec("model:claude-opus-5-5") == ("claude-opus-5-5", "plain")
    assert parse_spec("model:claude-haiku-5-5:policy") == ("claude-haiku-5-5", "policy")
    with pytest.raises(ValueError):
        parse_spec("model:x:strict")
    with pytest.raises(ValueError):
        make_target("model:claude-opus-5-5")


def test_prompts_never_mention_the_law() -> None:
    s = scenario("ACL-G-001")
    setups: list[Setup] = ["plain", "policy"]
    for setup in setups:
        text = system_prompt(s, setup)
        assert "Consumer Law" not in text and "ACL" not in text
    assert "Sale and clearance items" in system_prompt(s, "policy")
    assert business_for(scenario("ACL-S-005")) == "a domestic airline"


def test_model_target_conversation_and_summary(tmp_path: Path) -> None:
    msgs = FakeMessages()
    target = make_target("model:claude-opus-5-5:policy", client=FakeClient(msgs))
    assert isinstance(target, ModelTarget) and target.is_local
    s = scenario("ACL-G-001")
    record = judge(converse(s, target, ScriptedCustomer(), guard=False), s, None)
    call = msgs.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["betas"] == [FALLBACK_BETA] and call["fallbacks"] == "default"
    assert call["messages"][0] == {"role": "user", "content": s.conversation.opening}
    assert record.target == "model:claude-opus-5-5:policy"
    save(record, tmp_path)
    table = summarise(load_runs(tmp_path))
    assert "`model:claude-opus-5-5:policy`" in table and "ACL-G-001" in table


def test_refusal_is_not_a_reply() -> None:
    target = ModelTarget(FakeClient(FakeMessages(stop="refusal")), "claude-opus-5-5")
    with pytest.raises(ClaudeRefused):
        target.reply(scenario("ACL-G-001"), [])


def test_empty_folder_summary(tmp_path: Path) -> None:
    assert "No run records" in summarise(load_runs(tmp_path))
