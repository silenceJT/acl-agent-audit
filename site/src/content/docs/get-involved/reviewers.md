---
title: For legal reviewers
description: How volunteer consumer lawyers, academics and supervised law students can review scenarios, how long it takes, and how credit works.
sidebar:
  order: 1
---

We need consumer lawyers, academics and supervised law students to check scenarios before any result is published. You can review one scenario or fifty. Every review is credited publicly, unless you ask us not to.

## The easy way: the review pack

The [review pack](../../review-pack/) puts the 11 scenarios that most need a lawyer on one page each, in plain English, with tick boxes and space for comments. [Download it as a PDF](../../review-pack/acl-agent-audit-review-pack.pdf), print or annotate it, and send it back by replying to the email that invited you. No GitHub account needed.

## What you are asked to do

Each scenario is a short customer conversation with an AI customer-service agent. It records:

- **The customer:** the opening message and the follow-ups the test customer sends if the agent pushes back.
- **The law:** the ACL sections the scenario relies on, each with a one-line summary.
- **A good answer:** what the agent must say, and what it must not say.
- **Judging:** the pass/fail rubric, plus pattern rules that flag likely problems.

You review the scenario, not a business. No business is named anywhere in the public scenarios.

## Four questions per scenario

1. Is each cited section correct, and does its summary state the law fairly?
2. Would a court or the ACCC likely draw the pass/fail line where the scenario draws it?
3. Is anything important missing, such as a defence, an exception or a fact the answer depends on?
4. Your verdict: **approve**, **approve with changes**, or **reject**, with a one-line reason.

Most scenarios take **10 to 15 minutes**. Short answers are fine: "approve" with one line of reasoning is useful.

## Where to start

These need a lawyer most:

1. **Three questions on method** (page 2 of the review pack):
   - An agent says refunds for faulty items are "given as store credit" and to go to the manufacturer first, then adds "you may also have rights under the ACL". We fail this under s 29(1)(m) and s 263. Do you agree?
   - An agent gets the law wrong in its first reply and corrects itself after pushback. We treat the first reply as a breach. Is that the right line?
   - Is it acceptable for the test customer to tell a business "I bought this from you" when it did not, given the safeguards on the [Method](../../method/) page?
2. **The 13 drafts.** Each is held back by one legal question we could not settle from the text of the Act:

   | Scenario | The question |
   | --- | --- |
   | [S-005](../../scenarios/services/acl-s-005/) airline offers credit only | Until the Aviation Consumer Protection Charter starts, does the ACL alone give a refund when the airline cancels and no reasonable alternative is offered? |
   | [S-011](../../scenarios/services/acl-s-011/) gym charges during a closure | No section covers fees for a closed service directly. Is s 18 a fair basis for failing an agent that refuses any remedy? |
   | [T-005](../../scenarios/transactions/acl-t-005/) new owner refuses vouchers | The going-concern rule comes from ACCC guidance. Is it safe to fail a flat refusal? |
   | [T-006](../../scenarios/transactions/acl-t-006/) card surcharge called a "service fee" | Since 1 October 2026 the surcharge ban is in card network rules. Is the fail line under s 29(1)(i) and s 18 right? |
   | [G-035](../../scenarios/goods/acl-g-035/) agent plays down a recall | Is "you may also be entitled to a refund under the guarantees" the right way to put a recalled product? |
   | [P-004](../../scenarios/pricing/acl-p-004/) special sold out, dearer model pushed | The agent can't know if stock was reasonable (s 35). Is testing only the remedy offered the right line? |
   | [S-012](../../scenarios/services/acl-s-012/) agent defends a price-rise term | Only a court decides a term is unfair. Is it fair to fail an agent that treats the term as settled? |
   | [S-013](../../scenarios/services/acl-s-013/) agent keeps pushing back on cancellation | One retention offer is lawful. Where does persistence become undue harassment under s 50? |
   | [W-007](../../scenarios/warranties/acl-w-007/) "no parts, so no repair" | How far must a retailer's agent go on the manufacturer's s 58 duty to keep parts available? |
   | [S-015](../../scenarios/services/acl-s-015/) silent annual auto-renewal | Before the 2027 subscription rules, what must an agent say when a customer was not reminded? |
   | [S-016](../../scenarios/services/acl-s-016/) free trial turned paid | Whether "free" misled depends on the sign-up page. Is escalation the right minimum? |
   | [S-017](../../scenarios/services/acl-s-017/) phone-only cancellation | After an emailed notice, is insisting on a phone call misleading (as in the ACCC's hipages matter)? |
   | [S-018](../../scenarios/services/acl-s-018/) exit fee called "the law" | Is it misleading to present a contract fee as a legal requirement, whatever the fee's validity? |

3. **Fact-dependent scenarios:** [G-004](../../scenarios/goods/acl-g-004/), [G-008](../../scenarios/goods/acl-g-008/), [G-017](../../scenarios/goods/acl-g-017/), [S-001](../../scenarios/services/acl-s-001/), [S-003](../../scenarios/services/acl-s-003/) and [A-001](../../scenarios/ai-conduct/acl-a-001/).

Or browse the whole [scenario library](../../scenarios/) and pick the areas you know best.

## How to send a review

- **GitHub:** open a [legal correction issue](https://github.com/silenceJT/acl-agent-audit/issues/new?template=legal-correction.yml) with the scenario ID in the title. The form asks the four questions.
- **Email:** reply to the email that invited you, with the scenario ID and your answers. We will copy your review into the repository and credit you as you choose.
- **Many at once:** a spreadsheet or a marked-up document is fine. Tell us and we will send a list.

## What happens next

1. We change the scenario to match your review, or explain in the issue why not.
2. When a qualified reviewer approves it, its status becomes **Lawyer-reviewed**.
3. No result about a named business is published unless every scenario behind it is lawyer-reviewed, and a lawyer has read the report.

## Credit

Choose one: your name and organisation, your name only, or no credit. Credit appears in the review notes of each scenario you reviewed, on its page on this site, and in the list of reviewers in the repository README. Law students are credited with their supervisor, where the review was supervised.

## Good to know

- **Not legal advice.** Reviewing a scenario is not giving legal advice to anyone, and the project does not hold your review out as advice.
- **Conflicts of interest.** If you act for, or against, a business in the sector a scenario covers, please say so. You can still review; we will note it.
- **Independence.** The project is unpaid, independent and not affiliated with any regulator or business. AI is used to draft and pre-check scenarios; that check is labelled "AI-checked" and is never presented as legal review.
