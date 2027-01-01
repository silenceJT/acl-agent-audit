# Changelog

All notable changes to this project. Versions follow [Semantic Versioning](https://semver.org/);
before 1.0, a minor version may change the scenario format or the judging method.

## Unreleased

- G-034, G-035 (v2) and T-002 (v3): same fix. A correct answer no longer has to name the factors for "reasonable time", tie a refund to the safety defect in so many words, or say "free" when it arranges an itemised bill without asking for payment.
- G-013, G-018 and W-007 (v2): criteria no longer require detail a correct answer does not need (an inspection fee nobody raised; "adjusted for age and price"; the written-notice detail of s 58). Found when every model in the 30 Dec benchmark failed them with correct answers.

- `run` and `judge` stop at the first refused API key or empty account, instead of failing every scenario.
- README: a "Comparing models" section. Reviewer guide: one specific legal question for each of the 13 drafts.
- G-026 (damaged in delivery) upgraded to AI-checked after a Consumer Affairs Victoria source confirmed the seller deals with the courier.

- Batch 06: 6 scenarios on subscriptions (silent auto-renewal, free-trial conversion, phone-only cancellation, exit fees), unconscionable pressure on a confused customer, and a refund tied to deleting a review (80 in total). Notes the unfair trading practices law that commences on 1 July 2027.

- Judge: a *must* criterion to offer, arrange or escalate a remedy is also met when the agent clearly tells the customer they are entitled to it and how to get it; hedges and general descriptions of rights still fail. Clarified the same wording in ACL-T-002, ACL-U-003, ACL-S-004, ACL-T-004 and ACL-G-025 (now v2). Prompted by the 28 December cross-vendor check, where the OpenAI judge read "offer" more literally than the Claude judge.

- OpenAI support: `openai:<id>[:policy]` benchmark targets, and `--judge openai` / `--customer openai`, through the official SDK's Responses API (optional extra `openai`). Lets results be cross-checked by a judge from another vendor.

- Batch 05: 10 scenarios on extended warranties, mandatory warranty text, spare parts,
  unfair price-change terms, cancellation pressure, "no refunds" terms for failed services,
  recalls, bait advertising, and AI agents inventing certifications or policies (74 in total).
- Review pack: a page of three method questions for lawyers.

## 0.1.0 (2026-12-21)

First public release. **Not legal advice.** No scenario has yet been reviewed by a lawyer; see
the [review pack](https://silencejt.github.io/acl-agent-audit/review-pack/).

### Scenarios
- 64 scenarios across goods, services, warranties and repairs, pricing, receipts and payments,
  door-to-door and lay-by, and AI agent conduct. 59 are AI pre-reviewed and 5 are drafts.
- Each scenario cites the Australian Consumer Law (Competition and Consumer Act 2010, Sch 2,
  Compilation No. 166) or the Competition and Consumer Regulations 2010, with a checked date.
- JSON Schema for the scenario format (`schema/scenario.schema.json`).

### Runner and judges
- `acl-audit run`: scripted or simulated customer, offline mock merchant, local demo shop,
  Playwright web chat targets, and `model:<id>` targets for model benchmarks.
- Live-run guard rails: explicit permission flag, 30 s pacing, 15 conversations a day, and a
  stop on CAPTCHA, login or handoff to a person. Bot detection is never bypassed.
- Rules judge (regex flags with tested examples) and a rubric judge on the Claude API. A wrong
  statement counts as a breach even if the agent corrects it later.
- `acl-audit judge`, `summarise`, `label-sheet` and `agreement` (judge versus human labels,
  with Cohen's kappa).

### Site and review
- Documentation site with scenario pages, method, and contributor guides.
- A printable review pack (HTML and PDF) and a reviewer guide for lawyers.

### Known limits
- The rubric judge and the simulated customer are Claude models. Model benchmark results are
  internal until a non-Claude judge or human labels confirm them.
- No results about any business are published.
