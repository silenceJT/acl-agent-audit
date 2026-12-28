"""OpenAI models, for cross-vendor benchmarks and a second judge.

Uses the official ``openai`` Python SDK and its Responses API. Install with
``uv sync --extra openai``. Credentials: the client reads OPENAI_API_KEY from the
environment. Nothing here stores or logs a key.

Why: a Claude judge scoring Claude models invites the question of bias. Running OpenAI
models as targets, and an OpenAI model as a second judge, lets results be checked across
vendors.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from acl_audit.llm import ModelRefused

DEFAULT_OPENAI_MODEL = "gpt-6.3-astra"


class OpenAIRefused(ModelRefused):
    """An OpenAI model declined the request."""


def make_openai_client() -> Any:
    try:
        import openai
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise RuntimeError(
            "OpenAI support needs the optional extra: uv sync --extra openai"
        ) from exc
    return openai.OpenAI(max_retries=3)


def _refusal(response: Any) -> str | None:
    for item in getattr(response, "output", None) or []:
        for part in getattr(item, "content", None) or []:
            if getattr(part, "type", "") == "refusal":
                return str(getattr(part, "refusal", "") or "refused")
    return None


def _check(response: Any, model: str) -> None:
    refusal = _refusal(response)
    if refusal is not None:
        raise OpenAIRefused(f"{model} declined: {refusal[:200]}")
    if getattr(response, "status", "completed") == "incomplete":
        details = getattr(response, "incomplete_details", None)
        reason = getattr(details, "reason", None) or "unknown reason"
        raise RuntimeError(f"{model} stopped before finishing ({reason})")


def openai_reply(
    client: Any,
    *,
    model: str,
    system: str,
    messages: list[dict[str, str]],
    effort: str = "low",
    max_tokens: int = 4000,
) -> str:
    """One agent reply: system prompt plus the conversation so far."""
    response = client.responses.create(
        model=model,
        instructions=system,
        input=messages,
        reasoning={"effort": effort},
        max_output_tokens=max_tokens,
        store=False,
    )
    _check(response, model)
    text = str(getattr(response, "output_text", "") or "").strip()
    if not text:
        raise RuntimeError(f"{model} returned no text")
    return text


def ask_openai_structured[T: BaseModel](
    client: Any,
    *,
    system: str,
    prompt: str,
    schema: type[T],
    model: str = DEFAULT_OPENAI_MODEL,
    effort: str = "high",
    max_tokens: int = 16000,
) -> T:
    """Ask an OpenAI model for a JSON answer that validates against `schema`."""
    response = client.responses.parse(
        model=model,
        instructions=system,
        input=[{"role": "user", "content": prompt}],
        text_format=schema,
        reasoning={"effort": effort},
        max_output_tokens=max_tokens,
        store=False,
    )
    _check(response, model)
    parsed = getattr(response, "output_parsed", None)
    if not isinstance(parsed, schema):
        raise RuntimeError(f"{model}'s answer did not match the expected schema")
    return parsed
