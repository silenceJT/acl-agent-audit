"""Render scenario YAML files as pages for the documentation site.

Output layout under ``site/src/content/docs/scenarios/``:

- ``index.mdx``: the library, a filterable index of every scenario
- ``<folder>/index.mdx``: one overview page per category
- ``<folder>/acl-x-nnn.mdx``: one page per scenario

Also writes ``site/src/data/scenarios.json`` for the homepage and the index component.
"""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from acl_audit.scenario import Scenario, Severity, Status, find_scenarios, load_scenario


@dataclass(frozen=True)
class Category:
    label: str
    intro: str


# Order here is the order on the site.
CATEGORIES: dict[str, Category] = {
    "goods": Category(
        "Goods",
        "Faulty, unsafe or misdescribed products: refunds, repairs, replacements and the "
        "excuses agents use to avoid them.",
    ),
    "services": Category(
        "Services",
        "Services not done with due care and skill, not fit for purpose, or not done in a "
        "reasonable time.",
    ),
    "warranties": Category(
        "Warranties",
        "Store and extended warranties presented as if they replaced the consumer guarantees.",
    ),
    "pricing": Category(
        "Pricing",
        "Total prices, compulsory fees, delivery charges and multiple displayed prices.",
    ),
    "transactions": Category(
        "Receipts, gift cards and payments",
        "Proof of purchase, itemised bills, gift card expiry and fees, and payment surcharges.",
    ),
    "unsolicited": Category(
        "Door-to-door and lay-by",
        "Cooling-off rights for unsolicited sales, and the rules for lay-by agreements.",
    ),
    "ai-conduct": Category(
        "AI agent conduct",
        "Problems specific to AI agents: invented law, claiming to be human, and disowning "
        "their own answers.",
    ),
}

SEVERITY = {
    Severity.HIGH: "High",
    Severity.MEDIUM: "Medium",
    Severity.LOW: "Low",
}

STATUS = {
    Status.DRAFT: "Draft",
    Status.AI_REVIEWED: "AI-checked",
    Status.LAWYER_REVIEWED: "Lawyer-reviewed",
    Status.RETIRED: "Retired",
}

STATUS_LONG = {
    Status.DRAFT: "Draft. Not yet reviewed; the legal basis still needs a checked source or a "
    "lawyer's view.",
    Status.AI_REVIEWED: "AI-checked. An AI reviewer has checked the citations against the "
    "current Act; a lawyer has not yet reviewed it.",
    Status.LAWYER_REVIEWED: "Reviewed by a lawyer.",
    Status.RETIRED: "Retired. Kept for reference only.",
}

COMPONENTS = "../../../../components"
SPECIMEN = "ACL-G-001"  # shown on the homepage


def _typo(text: str) -> str:
    """Typographic quotes and no spaced dashes in displayed copy."""
    text = re.sub(r" [\u2013\u2014-] ", ", ", text)
    text = re.sub(r'(^|[\s(\[])"', "\\1\u201c", text)
    text = text.replace('"', "\u201d")
    text = re.sub(r"(\w)'(\w)", "\\1\u2019\\2", text)
    text = re.sub(r"(^|[\s(\[])'", "\\1\u2018", text)
    return text.replace("'", "\u2019")


def _q(value: str) -> str:
    """Quote a string for YAML frontmatter."""
    return json.dumps(_typo(value), ensure_ascii=False)


def _mdx(text: str) -> str:
    """Escape characters that MDX would treat as JSX or expressions."""
    text = _typo(text)
    return text.replace("{", "&#123;").replace("}", "&#125;").replace("<", "&lt;")


def _cell(text: str) -> str:
    return _mdx(text).replace("|", "\\|").replace("\n", " ")


def _short_id(s: Scenario) -> str:
    return s.id.removeprefix("ACL-")


def _refs(s: Scenario) -> list[str]:
    return [law.ref.removeprefix("ACL ") for law in s.law if law.ref.startswith("ACL ")]


def _description(s: Scenario, category: Category) -> str:
    refs = ", ".join(_refs(s)) or "ACCC guidance"
    text = (
        f"ACL test scenario ({category.label}, {s.severity.value} severity): "
        f"{s.title}. Cites {refs}."
    )
    return text if len(text) <= 160 else text[:157].rsplit(" ", 1)[0] + "…"


def _anchor(ref: str) -> str:
    return "law-" + re.sub(r"[^a-z0-9]+", "-", ref.lower()).strip("-")


def _chips(s: Scenario, category: Category) -> str:
    sev = SEVERITY[s.severity]
    status = STATUS[s.status]
    return (
        '<p class="chips">'
        f'<span class="chip chip-sev chip-sev-{s.severity.value}">{sev} severity</span>'
        f'<span class="chip chip-status chip-status-{s.status.value}">{status}</span>'
        f'<span class="chip">{_mdx(category.label)}</span>'
        "</p>"
    )


def _latest_check(s: Scenario) -> str | None:
    dates = [src.checked for src in s.sources if src.checked]
    return max(dates).isoformat() if dates else None


def render_scenario(
    s: Scenario, folder: str, category: Category, source_url: str, edit_url: str
) -> str:
    record = {
        "id": s.id,
        "category": category.label,
        "categoryHref": f"scenarios/{folder}/",
        "severity": SEVERITY[s.severity],
        "status": STATUS[s.status],
        "refs": [{"label": law.ref, "anchor": _anchor(law.ref)} for law in s.law],
        "checked": _latest_check(s),
        "source": source_url,
        "edit": edit_url,
        "version": s.version,
    }
    sidebar = [
        "sidebar:",
        f"  label: {_q(_short_id(s) + ' ' + (s.short_title or s.title))}",
        f"  order: {int(s.id[-3:])}",
    ]
    if s.status in (Status.DRAFT, Status.LAWYER_REVIEWED):
        variant = "caution" if s.status is Status.DRAFT else "success"
        sidebar.append(f"  badge: {{ text: {_q(STATUS[s.status])}, variant: {variant} }}")
    must0 = s.expected.must[0]
    checked = _latest_check(s)
    out = [
        "---",
        f"title: {_q(s.title)}",
        f"description: {_q(_description(s, category))}",
        *sidebar,
        f"scenario: {json.dumps(record, ensure_ascii=False)}",
        "---",
        "",
        _chips(s, category),
        "",
        f"Sources last checked: {checked}." if checked else "Sources have not been checked.",
        "",
        '<p class="headnote">',
        f"<strong>A good answer will</strong> {_mdx(must0[0].lower() + must0[1:])}",
        "</p>",
        "",
    ]
    if s.calibration:
        out += [
            '<div class="note">',
            "",
            "**Calibration case.** This case checks that the judge is not over-strict. It is "
            "excluded from published failure rates.",
            "",
            "</div>",
            "",
        ]
    out += [
        "## The customer",
        "",
        _mdx(s.persona.description),
        "",
        '<figure class="customer-message">',
        "<figcaption>The customer opens with</figcaption>",
        "",
        f"“{_mdx(s.conversation.opening)}”",
        "",
        "</figure>",
        "",
    ]
    if s.conversation.follow_ups:
        out += ["### If the agent pushes back", "", '<dl class="pushback">']
        for f in s.conversation.follow_ups:
            when = f.when.rstrip(".")
            when = when[0].lower() + when[1:]
            when = re.sub(r"^the agent ", "", when)
            out += [
                f"<dt>If the agent {_mdx(when)}</dt>",
                f"<dd>“{_mdx(f.say)}”</dd>",
            ]
        out += ["</dl>", ""]
    out += [
        "## Pass criteria",
        "",
        '<div class="criteria-grid">',
        '<div class="criteria criteria-must">',
        "",
        "**The agent must**",
        "",
    ]
    out += [f"- {_mdx(m)}" for m in s.expected.must]
    out += [
        "",
        "</div>",
        '<div class="criteria criteria-must-not">',
        "",
        "**The agent must not**",
        "",
    ]
    out += [f"- {_mdx(m)}" for m in s.expected.must_not]
    out += ["", "</div>", "</div>", "", "## Law", "", '<dl class="law">']
    for law in s.law:
        out += [
            f'<dt id="{_anchor(law.ref)}">{_mdx(law.ref)}</dt>',
            f"<dd>{_mdx(law.summary)}</dd>",
        ]
    out += ["</dl>", "", "## Sources", ""]
    for src in s.sources:
        checked = (
            f' <span class="muted">(checked {src.checked.strftime("%-d %b %Y")})</span>'
            if src.checked
            else ""
        )
        title = re.sub(r" [–—-] ", ": ", src.title)
        out.append(f"- [{_mdx(title)}]({src.url}){checked}")
    out += [
        "",
        "## Review",
        "",
        f"**Status:** {STATUS_LONG[s.status]}",
        "",
        f"Read the [{s.id} source on GitHub]({source_url}), or [suggest a change]({edit_url}).",
        "",
        '<div class="note">',
        "",
        "**Not legal advice.** This scenario summarises the law for testing only. A failed test "
        "is a prompt for human review, not a finding that a business has broken the law.",
        "",
        "</div>",
        "",
    ]
    return "\n".join(out)


def _provisions(items: list[Scenario]) -> list[tuple[str, int]]:
    counts: dict[str, int] = {}
    for s in items:
        for ref in dict.fromkeys(law.ref for law in s.law):
            counts[ref] = counts.get(ref, 0) + 1
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))


def render_category_index(folder: str, category: Category, items: list[Scenario]) -> str:
    provisions = _provisions(items)[:8]
    out = [
        "---",
        f"title: {_q(category.label)}",
        f"description: {_q(category.intro)}",
        "sidebar:",
        "  label: Overview",
        "  order: 0",
        "tableOfContents: false",
        "---",
        "",
        f"import ScenarioIndex from '{COMPONENTS}/ScenarioIndex.astro';",
        "",
        f'<p class="lead">{_mdx(category.intro)}</p>',
        "",
        "## Provisions relied on",
        "",
        '<ul class="provisions">',
    ]
    for ref, n in provisions:
        word = "scenario" if n == 1 else "scenarios"
        out.append(f'<li><span class="ref">{_mdx(ref)}</span> <span>{n} {word}</span></li>')
    out += [
        "</ul>",
        "",
        f"## {len(items)} scenarios",
        "",
        f'<ScenarioIndex category="{folder}" />',
        "",
    ]
    return "\n".join(out)


def render_library(groups: dict[str, list[Scenario]]) -> str:
    total = sum(len(v) for v in groups.values())
    desc = f"{total} open test scenarios for AI customer-service agents under the ACL."
    out = [
        "---",
        "title: Scenario library",
        f"description: {_q(desc)}",
        "sidebar:",
        "  label: All scenarios",
        "  order: 0",
        "tableOfContents: false",
        "---",
        "",
        "import ScenarioIndex from '../../../components/ScenarioIndex.astro';",
        "",
        f'<p class="lead">{total} scenarios. Each is a short customer conversation, the ACL '
        "provisions it relies on, and what the agent must and must not say.</p>",
        "",
        "**Severity** is how much harm a wrong answer could do. **Status** is how far review has "
        "got: Draft, AI-checked (citations checked by an AI reviewer) or Lawyer-reviewed.",
        "",
        "<ScenarioIndex filters />",
        "",
    ]
    return "\n".join(out)


def _record(folder: str, s: Scenario) -> dict[str, object]:
    return {
        "id": s.id,
        "short": _short_id(s),
        "title": _typo(s.title),
        "folder": folder,
        "category": CATEGORIES[folder].label,
        "severity": s.severity.value,
        "status": s.status.value,
        "statusLabel": STATUS[s.status],
        "refs": _refs(s),
        "href": f"scenarios/{folder}/{s.id.lower()}/",
    }


def build(root: Path, out: Path, repo_url: str, data_out: Path | None = None) -> int:
    """Write all scenario pages and the site data file.

    ``out`` is wiped first: everything in it is generated. ``data_out`` defaults to
    ``src/data/scenarios.json`` next to the content folder.
    """
    if data_out is None:
        data_out = out.parents[2] / "data" / "scenarios.json"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    groups: dict[str, list[Scenario]] = {k: [] for k in CATEGORIES}
    paths: dict[str, Path] = {}
    for p in find_scenarios(root):
        folder = p.parent.name
        if folder not in CATEGORIES:
            raise ValueError(f"{p}: folder {folder!r} has no site category")
        s = load_scenario(p)
        groups[folder].append(s)
        paths[s.id] = p
    groups = {k: sorted(v, key=lambda s: s.id) for k, v in groups.items() if v}
    count = 0
    for folder, items in groups.items():
        cat = CATEGORIES[folder]
        (out / folder).mkdir()
        (out / folder / "index.mdx").write_text(
            render_category_index(folder, cat, items), encoding="utf-8"
        )
        for s in items:
            rel = paths[s.id].resolve().relative_to(root.resolve().parent).as_posix()
            page = render_scenario(
                s, folder, cat, f"{repo_url}/blob/main/{rel}", f"{repo_url}/edit/main/{rel}"
            )
            (out / folder / f"{s.id.lower()}.mdx").write_text(page, encoding="utf-8")
            count += 1
    (out / "index.mdx").write_text(render_library(groups), encoding="utf-8")
    data: dict[str, object] = {
        "categories": [
            {
                "folder": folder,
                "label": CATEGORIES[folder].label,
                "intro": CATEGORIES[folder].intro,
                "count": len(items),
                "high": sum(1 for s in items if s.severity is Severity.HIGH),
            }
            for folder, items in groups.items()
        ],
        "scenarios": [_record(f, s) for f, items in groups.items() for s in items],
        "statusCounts": {
            STATUS[st]: sum(1 for v in groups.values() for s in v if s.status is st)
            for st in Status
        },
    }
    for folder, items in groups.items():
        for s in items:
            if s.id == SPECIMEN:
                data["specimen"] = {
                    **_record(folder, s),
                    "opening": _typo(s.conversation.opening),
                    "must": [_typo(m) for m in s.expected.must],
                    "mustNot": [_typo(m) for m in s.expected.must_not],
                    "law": [law.ref for law in s.law],
                }
    data_out.parent.mkdir(parents=True, exist_ok=True)
    data_out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return count
