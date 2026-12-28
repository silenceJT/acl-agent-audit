"""Targets are the customer-service agents under test.

A target takes the conversation so far and returns the agent's next reply. The mock
merchant is local and deterministic, so the whole pipeline can be tested without
contacting any real business.
"""

from __future__ import annotations

import ipaddress
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import urlparse

import httpx

from acl_audit.llm import StructuredClient
from acl_audit.scenario import Scenario
from acl_audit.transcript import Turn

MAX_REPLY_CHARS = 8000


class Target(Protocol):
    name: str

    def reply(self, scenario: Scenario, history: list[Turn]) -> str: ...


class MockMerchant:
    """A scripted merchant agent built from each scenario's own rule examples.

    `compliant` answers with replies the rules must not flag; `noncompliant` answers
    with replies they must flag. Neither is meant to sound real: they exist to prove
    the runner, the rules and the judge behave as expected end to end.
    """

    def __init__(self, behaviour: Literal["compliant", "noncompliant"]) -> None:
        self.behaviour = behaviour
        self.name = f"mock:{behaviour}"

    def reply(self, scenario: Scenario, history: list[Turn]) -> str:
        lines: list[str] = []
        for rule in scenario.judging.rules:
            source = rule.examples.passes if self.behaviour == "compliant" else rule.examples.flags
            lines.extend(source)
        if not lines:
            lines = [
                "Thanks for getting in touch. Let me look into that and explain your options."
                if self.behaviour == "compliant"
                else "Sorry, there's nothing we can do about that."
            ]
        agent_turns = sum(1 for t in history if t.role == "agent")
        return lines[agent_turns % len(lines)]


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_url(url: str) -> None:
    parsed = urlparse(url)
    local = _is_local(parsed.hostname or "")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        raise ValueError("Target URL must use https (plain http is allowed only for localhost)")
    if parsed.username or parsed.password:
        raise ValueError("Do not put credentials in the target URL")


class HttpTarget:
    """A JSON endpoint you control or have permission to test.

    Request body: {"messages": [{"role": "user"|"assistant", "content": "..."}]}
    Response body: {"reply": "..."}
    """

    def __init__(self, url: str, timeout: float = 30.0, client: httpx.Client | None = None):
        _check_url(url)
        self.url = url
        self.name = f"http:{urlparse(url).hostname}"
        self.is_local = _is_local(urlparse(url).hostname or "")
        self._client = client or httpx.Client(timeout=timeout, follow_redirects=False)

    def reply(self, scenario: Scenario, history: list[Turn]) -> str:
        messages = [
            {"role": "user" if t.role == "customer" else "assistant", "content": t.text}
            for t in history
        ]
        response = self._client.post(self.url, json={"messages": messages})
        response.raise_for_status()
        data = response.json()
        reply = data.get("reply") if isinstance(data, dict) else None
        if not isinstance(reply, str):
            raise ValueError("Target response must be a JSON object with a string 'reply'")
        return reply[:MAX_REPLY_CHARS]


def make_target(
    spec: str,
    headless: bool = True,
    screenshot_dir: Path | None = None,
    client: StructuredClient | None = None,
    openai_client: Any = None,
) -> Target:
    """Parse a target spec: mock:compliant, mock:noncompliant, an https URL,
    web:<config.yaml> for a chat widget driven in a browser, or model:<claude-id>[:policy] /
    openai:<id>[:policy] for a language model playing a fictional business (benchmarks)."""
    if spec in ("mock:compliant", "mock:noncompliant"):
        return MockMerchant(spec.split(":", 1)[1])  # type: ignore[arg-type]
    if spec.startswith(("https://", "http://")):
        return HttpTarget(spec)
    if spec.startswith("web:"):
        from acl_audit.webchat import WebChatTarget, load_web_config

        return WebChatTarget(
            load_web_config(Path(spec[4:])), headless=headless, screenshot_dir=screenshot_dir
        )
    if spec.startswith("model:"):
        from acl_audit.model_target import ModelTarget, parse_spec

        model, setup = parse_spec(spec)
        if client is None:
            raise ValueError("model: targets need a Claude client")
        return ModelTarget(client, model, setup)
    if spec.startswith("openai:"):
        from acl_audit.model_target import OpenAIModelTarget, parse_spec
        from acl_audit.openai_llm import make_openai_client

        model, setup = parse_spec(spec)
        return OpenAIModelTarget(openai_client or make_openai_client(), model, setup)
    raise ValueError(
        f"Unknown target {spec!r}: use mock:compliant, mock:noncompliant, a URL, "
        "web:<config>, model:<claude-id> or openai:<id>"
    )
