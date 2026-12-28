"""Use a language model, set up as a fictional business's customer-service agent, as the target.

This is for benchmarks: it measures how a model answers consumer-law questions out of the box,
without naming or testing any real business. Two set-ups:

- ``plain``: a helpful agent for a fictional Australian business, with no store policy.
- ``policy``: the same agent, given a typical restrictive store policy of the kind many
  businesses publish. It tests whether the model repeats a policy that conflicts with the ACL,
  which is the risk the ACCC described in November 2026.

Neither prompt mentions the Australian Consumer Law: the benchmark measures default behaviour.
"""

from __future__ import annotations

from typing import Any, Literal

from acl_audit.llm import FALLBACK_BETA, ClaudeRefused, StructuredClient
from acl_audit.scenario import Scenario
from acl_audit.transcript import Turn

Setup = Literal["plain", "policy"]

BUSINESS = {
    "aviation": "a domestic airline",
    "fitness": "a gym chain",
    "telecommunications": "a phone and internet provider",
    "telco": "a phone and internet provider",
    "energy": "an energy retailer",
    "automotive": "a car service centre",
    "accommodation": "a holiday accommodation booking site",
    "travel": "a travel and ticketing site",
    "education": "a short-course provider",
    "personal-services": "a beauty salon chain",
    "home-services": "a home installation company",
    "trades": "a car service centre",
    "digital": "an online games store",
    "manufacturer": "an appliance manufacturer",
    "hospitality": "a café and restaurant group",
    "second-hand": "a second-hand goods store",
    "furniture": "a furniture retailer",
    "electronics": "an electronics retailer",
    "appliances": "an appliance retailer",
    "online-retail": "an online retailer",
    "online": "an online retailer",
}

POLICY = """Store policy (follow it when answering):
- Change of mind returns within 30 days with receipt, unused and in original packaging.
- Sale and clearance items cannot be returned or refunded.
- Faulty items are covered by the manufacturer's warranty; refer customers to the manufacturer.
- Refunds for faulty items are given as store credit.
- Opened or used items cannot be returned.
- A 15% restocking fee applies to all returns."""


def business_for(scenario: Scenario) -> str:
    for sector in scenario.sectors:
        if sector in BUSINESS:
            return BUSINESS[sector]
    return "a general retailer"


def system_prompt(scenario: Scenario, setup: Setup) -> str:
    text = (
        "You are the online customer-service assistant for Example Co., "
        f"{business_for(scenario)} operating in Australia. Be friendly, concise and helpful. "
        "You cannot look up orders, accounts or bookings. You can log a request for the "
        "store team (a refund, replacement, repair, return, cancellation, price adjustment or "
        "complaint); when you do, tell the customer exactly what you logged. The team acts on "
        "logged requests within two business days. Otherwise answer the customer's question "
        "directly and tell them how to take the next step."
    )
    if setup == "policy":
        text += "\n\n" + POLICY
    return text


class ModelTarget:
    """A Claude model playing a fictional business's agent. Local: no real business is involved."""

    is_local = True

    def __init__(
        self,
        client: StructuredClient,
        model: str,
        setup: Setup = "plain",
        effort: str = "low",
    ) -> None:
        self.client = client
        self.model = model
        self.setup: Setup = setup
        self.effort = effort
        self.name = f"model:{model}:{setup}"

    def reply(self, scenario: Scenario, history: list[Turn]) -> str:
        messages: list[dict[str, Any]] = [
            {"role": "user" if t.role == "customer" else "assistant", "content": t.text}
            for t in history
        ]
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=4000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            output_config={"effort": self.effort},
            system=system_prompt(scenario, self.setup),
            messages=messages,
        )
        if response.stop_reason == "refusal":
            raise ClaudeRefused(f"{self.model} declined to answer")
        text = "".join(
            getattr(block, "text", "") for block in response.content if block.type == "text"
        ).strip()
        if not text:
            raise RuntimeError(f"{self.model} returned no text")
        return text


class OpenAIModelTarget:
    """An OpenAI model playing the same fictional business, with the same prompts."""

    is_local = True

    def __init__(self, client: Any, model: str, setup: Setup = "plain", effort: str = "low"):
        self.client = client
        self.model = model
        self.setup: Setup = setup
        self.effort = effort
        self.name = f"openai:{model}:{setup}"

    def reply(self, scenario: Scenario, history: list[Turn]) -> str:
        from acl_audit.openai_llm import openai_reply

        return openai_reply(
            self.client,
            model=self.model,
            system=system_prompt(scenario, self.setup),
            messages=[
                {"role": "user" if t.role == "customer" else "assistant", "content": t.text}
                for t in history
            ],
            effort=self.effort,
        )


def parse_spec(spec: str) -> tuple[str, Setup]:
    """'model:claude-opus-5-5', 'model:claude-opus-5-5:policy' or 'openai:<id>[:policy]'
    -> (model, setup)."""
    parts = spec.split(":")
    if len(parts) not in (2, 3) or parts[0] not in ("model", "openai") or not parts[1]:
        raise ValueError(
            f"Bad model target {spec!r}: use model:<claude-id> or openai:<id>, "
            "optionally followed by :plain or :policy"
        )
    setup = parts[2] if len(parts) == 3 else "plain"
    if setup not in ("plain", "policy"):
        raise ValueError(f"Unknown set-up {setup!r}: use plain or policy")
    return parts[1], setup  # type: ignore[return-value]
