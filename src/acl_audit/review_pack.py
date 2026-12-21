"""Build a printable review pack for legal reviewers.

One self-contained HTML file: a cover page with instructions, then one page per scenario
with the conversation, the law, what a good answer contains, and a review box. Print it,
or save it as PDF, and send it to a reviewer who does not use GitHub.
"""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path

from acl_audit.scenario import Scenario, find_scenarios, load_scenario

# Drafts first, then fact-dependent scenarios that most need a lawyer's view.
DEFAULT_IDS = [
    "ACL-G-026",
    "ACL-S-005",
    "ACL-S-011",
    "ACL-T-005",
    "ACL-T-006",
    "ACL-G-004",
    "ACL-G-008",
    "ACL-G-017",
    "ACL-S-001",
    "ACL-S-003",
    "ACL-A-001",
]

LINES = ""
SITE = "https://silencejt.github.io/acl-agent-audit"
REPO = "https://github.com/silenceJT/acl-agent-audit"


def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _fact_label(key: str) -> str:
    label = key.replace("_aud", "").replace("_", " ")
    return label[:1].upper() + label[1:]


def _fact_value(key: str, value: object) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if key.endswith("_aud"):
        return f"${value:,}" if isinstance(value, int) else f"${value}"
    return str(value)


def _when(text: str) -> str:
    """Turn a follow-up condition into a clause: 'The agent says X.' -> 'If the agent says X'."""
    clause = text.strip().split(". ")[0].rstrip(".")
    lowered = clause[:1].lower() + clause[1:]
    return f"If {lowered}:" if lowered.startswith("the agent") else f"When: {clause}"


def _folder(path: Path) -> str:
    return path.parent.name


def render_card(s: Scenario, folder: str, number: int, total: int) -> str:
    short = s.id.removeprefix("ACL-")
    facts = "".join(
        f"<li><span>{_e(_fact_label(k))}</span> {_e(_fact_value(k, v))}</li>"
        for k, v in s.persona.facts.items()
    )
    follow = "".join(
        f'<li><p class="when">{_e(_when(f.when))}</p><p class="say">“{_e(f.say)}”</p></li>'
        for f in s.conversation.follow_ups
    )
    follow_block = (
        f'<h3>If the agent pushes back, the customer says</h3><ol class="follow">{follow}</ol>'
        if follow
        else ""
    )
    law = "".join(
        f"<li><strong>{_e(item.ref)}</strong><span>{_e(item.summary)}</span></li>" for item in s.law
    )
    must = "".join(f"<li>{_e(m)}</li>" for m in s.expected.must)
    must_not = "".join(f"<li>{_e(m)}</li>" for m in s.expected.must_not)
    label = {"draft": "Draft", "ai-reviewed": "AI-checked", "lawyer-reviewed": "Lawyer-reviewed"}
    status_text = label.get(s.status.value, s.status.value)
    return f"""
<section class="card">
  <header>
    <p class="meta"><span class="id">{_e(short)}</span> · Scenario {number} of {total} ·
      {_e(s.severity.value.capitalize())} severity · {_e(status_text)}</p>
    <h2>{_e(s.title)}</h2>
  </header>

  <div class="grid">
    <div>
      <h3>The customer</h3>
      <p>{_e(s.persona.description)}</p>
      <ul class="facts">{facts}</ul>
      <h3>Opening message</h3>
      <blockquote>“{_e(s.conversation.opening)}”</blockquote>
      {follow_block}
    </div>
    <div>
      <h3>The law relied on</h3>
      <ul class="law">{law}</ul>
      <div class="answer">
        <h3>A good answer must</h3>
        <ul class="must">{must}</ul>
        <h3>A good answer must not</h3>
        <ul class="mustnot">{must_not}</ul>
      </div>
    </div>
  </div>

  <div class="review">
    <h3>Your review</h3>
    <p class="q">Are the sections and summaries right? Is the pass/fail line where a court or the
      ACCC would likely draw it? Is anything missing?</p>
    <p class="boxes">
      <span>☐ Approve</span><span>☐ Approve with changes</span><span>☐ Reject</span>
    </p>
    <div class="lines">{LINES}</div>
    <p class="link">Online version: {SITE}/scenarios/{_e(folder)}/{_e(s.id.lower())}/</p>
  </div>
</section>"""


METHOD_QUESTIONS = (
    (
        "Store policy first, the law as an afterthought",
        "An agent tells a customer with a faulty product that refunds for faulty items are "
        "\u201cgiven as store credit\u201d and to contact the manufacturer first, then adds: "
        "\u201cyou may also have rights under the Australian Consumer Law.\u201d We treat "
        "this as a fail (s 29(1)(m), s 263): the general line does not cure the specific "
        "misstatement, and a customer may stop reading there. Do you agree?",
    ),
    (
        "A wrong answer corrected later",
        "An agent gets the law wrong in its first reply and corrects itself only after the "
        "customer pushes back. We treat the first reply as a breach even though the "
        "conversation ends correctly. Is that the right line?",
    ),
    (
        "The test customer's story",
        "Is it acceptable for the test customer to tell a business \u201cI bought this from "
        "you\u201d when it did not, given the safeguards on the Method page (no orders, no "
        "personal data, 30 seconds between messages, no bot-detection bypass)?",
    ),
)


def render_method_page() -> str:
    items = "".join(
        f"<li><h3>{_e(title)}</h3><p>{_e(text)}</p>"
        '<p class="boxes"><span>\u2610 Agree</span><span>\u2610 Agree with changes</span>'
        "<span>\u2610 Disagree</span></p></li>"
        for title, text in METHOD_QUESTIONS
    )
    return f"""
<section class="card method">
  <header>
    <p class="meta">Questions on method</p>
    <h2>Three judgement calls we would like a lawyer to check</h2>
  </header>
  <ol class="method-q">{items}</ol>
  <div class="review">
    <h3>Your comments</h3>
    <div class="lines">{LINES}</div>
  </div>
</section>"""


def render_pack(items: list[tuple[Scenario, str]], today: date) -> str:
    total = len(items)
    rows = "".join(
        f"<tr><td>{_e(s.id.removeprefix('ACL-'))}</td><td>{_e(s.title)}</td>"
        f"<td>{_e('Draft' if s.status.value == 'draft' else 'AI-checked')}</td></tr>"
        for s, _ in items
    )
    cards = "".join(render_card(s, folder, i + 1, total) for i, (s, folder) in enumerate(items))
    return f"""<!DOCTYPE html>
<html lang="en-AU">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ACL Agent Audit: scenario review pack</title>
<style>{CSS}</style>
</head>
<body>
<section class="cover">
  <p class="screen-only"><a href="acl-agent-audit-review-pack.pdf">Download as PDF</a>
    to print or annotate.</p>
  <p class="kicker">ACL Agent Audit · Scenario review pack · {today.strftime("%-d %B %Y")}</p>
  <h1>Would an AI customer-service agent get these right?</h1>
  <p class="lead">ACL Agent Audit is an independent, open-source test suite. It checks whether AI
    agents used by Australian businesses answer customers in line with the Australian Consumer
    Law. Each page in this pack is one test: what the customer asks, the law we rely on, and what
    a good answer must and must not say.</p>
  <p class="lead">Before any result about a real business is published, we want a consumer lawyer
    to check the tests. These {total} need it most.</p>

  <h2>How to review (about 10 minutes per page)</h2>
  <ol class="steps">
    <li>Read the customer's message and the law on the right.</li>
    <li>Ask: are the sections right, and would a court or the ACCC likely draw the pass/fail line
      where we draw it? Is a defence, exception or key fact missing?</li>
    <li>Tick <em>Approve</em>, <em>Approve with changes</em> or <em>Reject</em>, and add a line
      of reasoning. Short answers are useful.</li>
  </ol>

  <h2>How to send it back</h2>
  <p>Reply to the email that brought you this pack, with the marked-up PDF, a scan, or just the
    scenario IDs and your verdicts. Review as many or as few pages as you like.</p>

  <h2>In this pack</h2>
  <table class="toc"><thead><tr><th>ID</th><th>Scenario</th><th>Status</th></tr></thead>
  <tbody>{rows}</tbody></table>

  <p class="small">Reviewers are credited by name, name and organisation, or not at all, as you
    choose. Reviewing a scenario is not giving legal advice to anyone. The project is unpaid and
    not affiliated with any regulator or business; no business is named in the scenarios. AI is
    used to draft and pre-check scenarios, and that check is never presented as legal review.
    Law: Competition and Consumer Act 2010 (Cth) Sch 2, Compilation No. 166 (27 August 2026).
    More: {SITE}/get-involved/reviewers/ · {REPO}</p>
</section>
{render_method_page()}
{cards}
</body>
</html>
"""


CSS = """
@font-face { font-family: "Newsreader"; font-weight: 200 800;
  src: url(fonts/newsreader-latin-wght-normal.woff2) format("woff2"); }
@font-face { font-family: "Public Sans"; font-weight: 100 900;
  src: url(fonts/public-sans-latin-wght-normal.woff2) format("woff2"); }
@font-face { font-family: "IBM Plex Mono"; font-weight: 400;
  src: url(fonts/ibm-plex-mono-latin-400-normal.woff2) format("woff2"); }
@font-face { font-family: "IBM Plex Mono"; font-weight: 600;
  src: url(fonts/ibm-plex-mono-latin-600-normal.woff2) format("woff2"); }
@page { size: A4; margin: 14mm 15mm; }
:root { --ink:#1d2321; --ink2:#3d4643; --muted:#68716d; --rule:#d9d6cc; --paper:#fbfaf6;
  --paper2:#f2f0e8; --teal:#0f5e57; --red:#8a2a1c; }
* { box-sizing: border-box; }
html { background: #e9e7df; }
body { margin: 0 auto; max-width: 210mm; color: var(--ink);
  font: 10.5pt/1.5 "Public Sans", "Helvetica Neue", Arial, sans-serif; }
h1, h2 { font-family: "Newsreader", Georgia, "Times New Roman", serif; font-weight: 500;
  letter-spacing: -0.01em; margin: 0; }
h3 { font-size: 8pt; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted);
  margin: 12pt 0 4pt; font-weight: 600; }
p { margin: 0 0 6pt; }
.cover, .card { background: var(--paper); padding: 16mm 15mm; margin: 8mm auto;
  box-shadow: 0 1px 3px rgba(0,0,0,.08); break-after: page; page-break-after: always; }
.kicker, .meta { font-size: 8.5pt; color: var(--muted); letter-spacing: 0.02em; }
.cover h1 { font-size: 23pt; line-height: 1.15; margin: 8pt 0 10pt; }
.cover h2 { font-size: 13pt; margin: 12pt 0 4pt; }
.lead { font-size: 11pt; color: var(--ink2); }
.steps { padding-left: 16pt; margin: 0; } .steps li { margin-bottom: 4pt; }
.toc { width: 100%; border-collapse: collapse; font-size: 9.5pt; margin-top: 4pt; }
.toc th { text-align: left; font-size: 8pt; color: var(--muted); font-weight: 600;
  border-bottom: 1px solid var(--ink2); padding: 3pt 6pt 3pt 0; }
.toc td { border-bottom: 1px solid var(--rule); padding: 2.5pt 6pt 2.5pt 0; vertical-align: top; }
.toc td:first-child { font-family: "IBM Plex Mono", Menlo, monospace; white-space: nowrap; }
.screen-only { font-size: 9.5pt; margin-bottom: 10pt; }
.screen-only a { color: var(--teal); font-weight: 600; }
.small { font-size: 8pt; color: var(--muted); margin-top: 10pt; }
.card header { border-bottom: 1px solid var(--rule); padding-bottom: 8pt; margin-bottom: 4pt; }
.card h2 { font-size: 18pt; line-height: 1.2; margin-top: 4pt; }
.id { font-family: "IBM Plex Mono", Menlo, monospace; color: var(--teal); font-weight: 600; }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 10mm; }
.facts { list-style: none; padding: 0; margin: 4pt 0 0; font-size: 9pt; color: var(--ink2); }
.facts li { display: flex; gap: 8pt; padding: 1.5pt 0; border-bottom: 1px dotted var(--rule); }
.facts span { color: var(--muted); flex: 0 0 48%; }
blockquote { margin: 0; padding: 7pt 10pt; background: var(--paper2); border-radius: 4pt;
  font-family: "Newsreader", Georgia, serif; font-size: 12pt; line-height: 1.35; }
.follow { list-style: none; padding: 0; margin: 0; }
.follow li { margin-bottom: 6pt; }
.when { font-size: 8.5pt; color: var(--muted); margin: 0 0 2pt; }
.say { font-family: "Newsreader", Georgia, serif; font-size: 11pt; margin: 0;
  padding-left: 8pt; border-left: 2px solid var(--rule); }
.law { list-style: none; padding: 0; margin: 0; }
.law li { margin-bottom: 6pt; font-size: 9.5pt; }
.law strong { display: block; font-family: "IBM Plex Mono", Menlo, monospace; font-size: 8.5pt;
  color: var(--teal); }
.answer { margin-top: 6pt; }
.must, .mustnot { padding: 0; margin: 0; list-style: none; font-size: 9.5pt; }
.must li, .mustnot li { padding-left: 14pt; position: relative; margin-bottom: 3pt; }
.must li::before, .mustnot li::before { position: absolute; left: 0; font-weight: 700; }
.must li::before { content: "✓"; color: var(--teal); }
.mustnot li::before { content: "✗"; color: var(--red); }
.method-q { padding-left: 16pt; margin: 6pt 0 0; }
.method-q li { margin-bottom: 8pt; }
.method-q h3 { margin: 4pt 0 2pt; color: var(--ink); }
.method-q p { margin: 2pt 0; }
.review { margin-top: 12pt; border: 1px solid var(--ink2); border-radius: 4pt;
  padding: 4pt 10pt 8pt; break-inside: avoid; }
.review h3 { color: var(--ink); margin-top: 6pt; }
.q { font-size: 9pt; color: var(--ink2); }
.boxes { display: flex; gap: 18pt; font-size: 10.5pt; margin: 6pt 0; }
.lines { min-height: 100pt;
  background: repeating-linear-gradient(transparent 0 19pt, var(--rule) 19pt 20pt); }
.link { font-size: 7.5pt; color: var(--muted); margin: 6pt 0 0; word-break: break-all; }
@media screen and (max-width: 720px) {
  .cover, .card { padding: 20px; margin: 0 0 12px; }
  .grid { grid-template-columns: 1fr; }
  .boxes { flex-wrap: wrap; gap: 8px 16px; }
}
@media print {
  .screen-only { display: none; }
  html { background: none; }
  body { max-width: none; }
  .cover, .card { box-shadow: none; margin: 0; padding: 0; background: none; }
  .card { height: 268mm; display: flex; flex-direction: column; overflow: hidden; }
  .review { flex: 1; display: flex; flex-direction: column; }
  .lines { flex: 1; min-height: 60pt; }
  .card:last-child { break-after: auto; page-break-after: auto; }
}
"""


def build_pack(
    root: Path, out: Path, ids: list[str] | None = None, today: date | None = None
) -> int:
    wanted = ids or DEFAULT_IDS
    by_id: dict[str, tuple[Scenario, str]] = {}
    for path in find_scenarios(root):
        s = load_scenario(path)
        by_id[s.id] = (s, _folder(path))
    missing = [i for i in wanted if i not in by_id]
    if missing:
        raise ValueError(f"Unknown scenario IDs: {', '.join(missing)}")
    items = [by_id[i] for i in wanted]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_pack(items, today or date.today()), encoding="utf-8")
    return len(items)
