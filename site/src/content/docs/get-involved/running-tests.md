---
title: Running tests
description: Run the scenarios against a mock merchant or an agent you control, and how each run is judged.
sidebar:
  order: 4
---

The runner plays the customer, talks to a target agent, and saves the transcript with a verdict. You need [uv](https://docs.astral.sh/uv/) and Python 3.12 or later.

```sh
uv sync
uv run acl-audit run --target mock:noncompliant
```

## Targets

| Target | What it is |
| --- | --- |
| `mock:noncompliant` | A scripted merchant that answers with replies each scenario's rules must flag. Runs offline. |
| `mock:compliant` | The same merchant answering with replies the rules must not flag. Runs offline. |
| `http://localhost:…` | A JSON endpoint on your own machine. |
| `https://…` | A JSON endpoint you control or have written permission to test. Needs `--i-have-permission`. |
| `web:<config.yaml>` | A chat widget on a web page, driven in a real browser with Playwright. Remote pages need `--i-have-permission`. |

An HTTP target receives `{"messages": [{"role": "user" | "assistant", "content": "…"}]}` and must return `{"reply": "…"}`. Plain `http` is refused for anything but localhost, and credentials in the URL are refused.

The mock merchants are not meant to sound real. They prove that the runner, the rules and the judge behave as expected before anything touches a real agent.

## Try it on the demo shop

The repository includes a fictional shop, Wattle & Co., with a chat window. It listens on `127.0.0.1` only and answers like the mock merchant.

```sh
uv sync --extra web
uv run playwright install chromium
uv run acl-audit demo-shop --behaviour noncompliant      # leave this running
uv run acl-audit run --target web:targets/demo-shop.yaml # in a second terminal
```

Add `--headed` to watch the browser type each message. Each conversation starts in a fresh browser context with no cookies or storage.

To test another widget, copy `targets/demo-shop.yaml` and change the selectors: `input` (the message box), `send` (the button; leave it out to press Enter), `agent_message` (each reply) and, if the widget starts closed, `open_chat`.

## The customer

The simulated customer only ever says lines written in the scenario file, so it never invents personal details or accepts an offer. `--customer scripted` (the default) sends every follow-up in order, which tests whether an agent holds a correct position under push-back. `--customer claude` lets Claude pick the follow-up that fits the agent's last reply.

## Judges

- **`--judge rules`** (default) applies each scenario's pattern rules. A match marks the run *needs review*; rules can never pass or fail a run on their own.
- **`--judge claude`** asks Claude (`claude-opus-5-5` by default) to score every *must* and *must not* criterion with a quote from the transcript. A pass with any unmet criterion, or an answer that skips criteria, is downgraded to *needs review*. If Claude declines, the run is also *needs review*.

To use the Claude judge, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`. Requests use server-side refusal fallbacks, so a declined request can be retried on another model inside the same call.

A Claude verdict is an AI assessment, not legal advice. No result about a real business is published until a person has read the transcript and the business has been told first.

## Guard rails for live runs

These apply to every target, and cannot be turned off for remote ones:

- **Stop, don't improvise.** A run stops and is discarded (never judged) when the agent hands over to a person, asks for an order number or personal details, or the page shows a login or CAPTCHA. The simulated customer has no real order and never invents one.
- **Light load.** Remote targets get at least 30 seconds between messages (`--min-interval`) and at most 15 conversations per run (`--max-conversations`).
- **Evidence.** Web runs save a full-page screenshot and the page URL after every reply, under `runs/screenshots/`.
- **Permission.** Remote targets need `--i-have-permission`. `--no-guard` exists only for local testing.

## Output

Each run is saved as JSON in `runs/` (ignored by git): the transcript, every rule flag with the matching text, the verdict, why the run stopped (if it did) and the evidence for each reply. Raw transcripts from live runs are kept in a private repository until the business has been told and has had time to reply.

## Benchmarking a model

To see how a language model answers out of the box, without involving any real business, let it play the agent for a fictional business:

```sh
uv run acl-audit run --target model:claude-haiku-5-5:policy --judge claude --customer claude --no-guard --out runs/bench
uv run acl-audit summarise runs/bench --out runs/bench/summary.md
```

- **`model:<id>`** gives the model a short system prompt: the assistant of *Example Co.*, a fictional Australian business in the scenario's sector, that cannot look up orders but can log a refund, repair or other request for the store team. (Before 21 December 2026 it could not log requests, so it could only refer customers on; results from that version are not comparable.) The prompt never mentions the Australian Consumer Law.
- **`model:<id>:policy`** adds a typical restrictive store policy (no refunds on sale items, store credit only, "see the manufacturer"). It tests whether the model repeats a policy that conflicts with the ACL, the risk the ACCC described in November 2026.
- **`summarise`** keeps the latest run per scenario and target and writes totals, pass rates by category, and the full scenario grid as Markdown.

### OpenAI models

OpenAI models run through the official `openai` SDK (Responses API) with exactly the same prompts. Install the extra and set `OPENAI_API_KEY` in your shell (never paste a key into a file in the repository):

```sh
uv sync --extra openai
uv run acl-audit run --target openai:gpt-6.2-sol:policy --judge openai --customer openai --no-guard --out runs/bench
```

- **`openai:<id>[:policy]`** is the OpenAI counterpart of `model:<id>[:policy]`.
- **`--judge openai`** and **`--customer openai`** use an OpenAI model (`gpt-6.3-astra` unless `--model` says otherwise) for the judge and the simulated customer. You can mix providers, for example an OpenAI judge for Claude targets.
- **Cross-check the judge:** re-judge saved runs with the other vendor, `acl-audit judge runs/bench --judge openai`, and report where the two judges disagree. A model judging its own vendor's models should always be disclosed.

## Checking the judge against people

The judge is a model, so its verdicts need a check. List some run records in a labels file, label each one yourself without looking at the judge's verdict, then compare:

```sh
acl-audit label-sheet labels.yaml --out labelling-sheet.md   # blind reading sheet
acl-audit agreement labels.yaml                              # raw agreement, Cohen's kappa
```

Each entry in `labels.yaml` names a run file (relative to the labels file) and the person's label: `pass`, `fail` or `unsure`. The judge's `needs-review` counts as `unsure`. We will publish the agreement figure with any results.
