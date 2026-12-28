"""One place that calls Claude, so model, effort and refusal handling stay consistent.

Credentials: the zero-argument client reads ANTHROPIC_API_KEY or a profile from
`ant auth login`. Nothing here stores or logs a key.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ModelRefused(RuntimeError):
    """A model declined the request. The run is recorded as needs-review, never as a pass."""


class ClaudeRefused(ModelRefused):
    """Claude declined the request."""


class StructuredClient(Protocol):
    """The subset of the Anthropic client we use. Tests pass a fake with this shape."""

    @property
    def beta(self) -> Any: ...


def make_client() -> StructuredClient:
    import anthropic

    return anthropic.Anthropic(max_retries=3)


def ask_structured[T: BaseModel](
    client: StructuredClient,
    *,
    system: str,
    prompt: str,
    schema: type[T],
    model: str = DEFAULT_MODEL,
    effort: str = "high",
    max_tokens: int = 16000,
) -> T:
    """Ask Claude for a JSON answer that validates against `schema`."""
    response = client.beta.messages.parse(
        model=model,
        max_tokens=max_tokens,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        output_config={"effort": effort},
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_format=schema,
    )
    if response.stop_reason == "refusal":
        raise ClaudeRefused(f"{model} declined the request")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Claude ran out of tokens before finishing the answer")
    parsed = response.parsed_output
    if not isinstance(parsed, schema):
        raise RuntimeError("Claude's answer did not match the expected schema")
    return parsed


Provider = Literal["claude", "openai"]


@dataclass
class Asker:
    """A model that answers structured questions: the judge or the simulated customer.

    Keeps the provider choice in one place so the judge and customer code is the same for
    Claude and OpenAI models.
    """

    provider: Provider
    client: Any
    model: str

    @property
    def name(self) -> str:
        return self.model if self.provider == "claude" else f"openai:{self.model}"

    def ask[T: BaseModel](
        self,
        *,
        system: str,
        prompt: str,
        schema: type[T],
        effort: str = "high",
        max_tokens: int = 16000,
    ) -> T:
        if self.provider == "openai":
            from acl_audit.openai_llm import ask_openai_structured

            return ask_openai_structured(
                self.client,
                system=system,
                prompt=prompt,
                schema=schema,
                model=self.model,
                effort=effort,
                max_tokens=max_tokens,
            )
        return ask_structured(
            self.client,
            system=system,
            prompt=prompt,
            schema=schema,
            model=self.model,
            effort=effort,
            max_tokens=max_tokens,
        )
