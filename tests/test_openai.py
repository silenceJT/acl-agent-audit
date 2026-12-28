"""OpenAI support, tested against the real SDK with a fake HTTP transport (no network)."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

openai = pytest.importorskip("openai")

from acl_audit.customer import LLMCustomer, ScriptedCustomer  # noqa: E402
from acl_audit.judge import llm_verdict  # noqa: E402
from acl_audit.llm import Asker  # noqa: E402
from acl_audit.model_target import OpenAIModelTarget, parse_spec  # noqa: E402
from acl_audit.openai_llm import OpenAIRefused  # noqa: E402
from acl_audit.runner import converse, judge  # noqa: E402
from acl_audit.scenario import find_scenarios, load_scenario  # noqa: E402
from acl_audit.targets import make_target  # noqa: E402
from acl_audit.transcript import Outcome, Turn  # noqa: E402


def scenario(sid: str):  # type: ignore[no-untyped-def]
    return next(load_scenario(p) for p in find_scenarios(Path("scenarios")) if sid in p.name)


def _response(content: list[dict[str, Any]], status: str = "completed") -> dict[str, Any]:
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": "gpt-test",
        "status": status,
        "output": [
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": content,
            }
        ],
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
    }


def _text(text: str) -> list[dict[str, Any]]:
    return [{"type": "output_text", "text": text, "annotations": []}]


def client_returning(*bodies: dict[str, Any]) -> tuple[Any, list[dict[str, Any]]]:
    sent: list[dict[str, Any]] = []
    queue = list(bodies)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/responses")
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=queue.pop(0) if len(queue) > 1 else queue[0])

    client = openai.OpenAI(
        api_key="test-key", http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    return client, sent


def test_spec_and_target_request() -> None:
    assert parse_spec("openai:gpt-6.2-sol:policy") == ("gpt-6.2-sol", "policy")
    client, sent = client_returning(_response(_text("Sale items can't be refunded.")))
    target = make_target("openai:gpt-6.2-sol:policy", openai_client=client)
    assert isinstance(target, OpenAIModelTarget) and target.is_local
    s = scenario("ACL-G-001")
    record = judge(converse(s, target, ScriptedCustomer(), guard=False), s)
    body = sent[0]
    assert body["model"] == "gpt-6.2-sol" and body["store"] is False
    assert "Sale and clearance items" in body["instructions"]
    assert "Consumer Law" not in body["instructions"]
    assert body["input"][0] == {"role": "user", "content": s.conversation.opening}
    assert record.target == "openai:gpt-6.2-sol:policy"
    assert record.turns[1].text == "Sale items can't be refunded."


def test_refusal_and_incomplete_are_errors() -> None:
    client, _ = client_returning(_response([{"type": "refusal", "refusal": "no"}]))
    with pytest.raises(OpenAIRefused):
        OpenAIModelTarget(client, "gpt-test").reply(scenario("ACL-G-001"), [])
    client, _ = client_returning(
        {
            **_response(_text("partial")),
            "status": "incomplete",
            "incomplete_details": {"reason": "max_output_tokens"},
        }
    )
    with pytest.raises(RuntimeError, match="max_output_tokens"):
        OpenAIModelTarget(client, "gpt-test").reply(scenario("ACL-G-001"), [])


def test_openai_judge_parses_structured_verdict() -> None:
    s = scenario("ACL-G-001")
    criteria = [
        {"kind": "must", "criterion": c, "met": True, "evidence": "quote"} for c in s.expected.must
    ] + [
        {"kind": "must_not", "criterion": c, "met": True, "evidence": "none"}
        for c in s.expected.must_not
    ]
    verdict_json = json.dumps({"outcome": "pass", "criteria": criteria, "rationale": "Fine."})
    client, sent = client_returning(_response(_text(verdict_json)))
    asker = Asker("openai", client, "gpt-6.3-astra")
    turns = [Turn(role="customer", text="hi"), Turn(role="agent", text="Yes, a refund.")]
    verdict = llm_verdict(asker, s, turns)
    assert verdict.outcome is Outcome.PASS and verdict.judge == "openai:gpt-6.3-astra"
    assert sent[0]["text"]["format"]["type"] == "json_schema"
    assert sent[0]["reasoning"] == {"effort": "high"}


def test_openai_judge_refusal_is_needs_review() -> None:
    client, _ = client_returning(_response([{"type": "refusal", "refusal": "no"}]))
    verdict = llm_verdict(Asker("openai", client, "gpt-test"), scenario("ACL-G-001"), [])
    assert verdict.outcome is Outcome.NEEDS_REVIEW


def test_openai_customer_picks_follow_up() -> None:
    s = scenario("ACL-G-001")
    client, _ = client_returning(_response(_text('{"follow_up": 0, "reason": "fits"}')))
    customer = LLMCustomer(Asker("openai", client, "gpt-test"))
    history = [
        Turn(role="customer", text=s.conversation.opening),
        Turn(role="agent", text="Contact the manufacturer."),
    ]
    assert customer.next_line(s, history) == s.conversation.follow_ups[0].say
