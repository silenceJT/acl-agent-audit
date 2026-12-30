"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from acl_audit.llm import Asker, StructuredClient
from acl_audit.scenario import Scenario, find_scenarios, load_scenario
from acl_audit.site_pages import build as build_pages


def validate(root: Path) -> int:
    paths = find_scenarios(root)
    if not paths:
        print(f"No scenarios found under {root}", file=sys.stderr)
        return 1
    errors = 0
    ids: Counter[str] = Counter()
    for path in paths:
        try:
            scenario = load_scenario(path)
        except (ValidationError, ValueError) as exc:
            errors += 1
            print(f"FAIL {path}\n{exc}\n", file=sys.stderr)
            continue
        ids[scenario.id] += 1
        if path.stem != scenario.id:
            errors += 1
            print(f"FAIL {path}: file name must match id {scenario.id}", file=sys.stderr)
    for dup, count in ids.items():
        if count > 1:
            errors += 1
            print(f"FAIL duplicate id {dup} ({count} files)", file=sys.stderr)
    print(f"{len(paths) - errors}/{len(paths)} scenarios valid")
    return 1 if errors else 0


def schema(out: Path) -> int:
    out.write_text(json.dumps(Scenario.model_json_schema(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    return 0


_FATAL_MARKERS = (
    "AuthenticationError",
    "PermissionDeniedError",
    "credit balance is too low",
    "insufficient_quota",
)
_FATAL_HELP = (
    "Stopping: the API key or account was refused (wrong key, no access, or no credit). "
    "Fix it and run again; nothing after this point would succeed."
)


def _is_fatal(text: str) -> bool:
    """True if an error means every later API call will fail the same way."""
    return any(marker in text for marker in _FATAL_MARKERS)


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


class _Clients:
    """Creates each provider's client once, only if something needs it."""

    def __init__(self) -> None:
        self._claude: StructuredClient | None = None
        self._openai: Any = None

    def claude(self) -> StructuredClient:
        if self._claude is None:
            from acl_audit.llm import make_client

            self._claude = make_client()
        return self._claude

    def openai(self) -> Any:
        if self._openai is None:
            from acl_audit.openai_llm import make_openai_client

            self._openai = make_openai_client()
        return self._openai

    def asker(self, provider: str, model: str | None) -> Asker:
        from acl_audit.llm import DEFAULT_MODEL
        from acl_audit.openai_llm import DEFAULT_OPENAI_MODEL

        if provider == "openai":
            return Asker("openai", self.openai(), model or DEFAULT_OPENAI_MODEL)
        return Asker("claude", self.claude(), model or DEFAULT_MODEL)


def run(args: argparse.Namespace) -> int:
    from collections import Counter as _Counter

    from acl_audit.customer import Customer, LLMCustomer, ScriptedCustomer
    from acl_audit.runner import converse, judge, save
    from acl_audit.safety import Pacer
    from acl_audit.targets import make_target

    scenarios = [load_scenario(p) for p in find_scenarios(args.root)]
    if args.scenario:
        wanted = set(args.scenario)
        scenarios = [s for s in scenarios if s.id in wanted]
        missing = wanted - {s.id for s in scenarios}
        if missing:
            print(f"Unknown scenario id(s): {', '.join(sorted(missing))}", file=sys.stderr)
            return 2
    if not scenarios:
        print("No scenarios selected", file=sys.stderr)
        return 2
    clients = _Clients()
    try:
        target = make_target(
            args.target,
            headless=not args.headed,
            screenshot_dir=args.out / "screenshots",
            client=clients.claude() if args.target.startswith("model:") else None,
            openai_client=clients.openai() if args.target.startswith("openai:") else None,
        )
    except (ValueError, OSError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    remote = not getattr(target, "is_local", True)
    if remote and args.no_guard:
        print("--no-guard is only allowed for local targets", file=sys.stderr)
        return 2
    if remote and not args.i_have_permission:
        print(
            "Refusing to test a remote endpoint without --i-have-permission. Only test agents "
            "you run yourself or have written permission to test.",
            file=sys.stderr,
        )
        return 2
    min_interval = args.min_interval if args.min_interval is not None else (30 if remote else 0)
    cap = args.max_conversations if args.max_conversations is not None else (15 if remote else 0)
    if remote and min_interval < 30:
        print("Remote targets need --min-interval of at least 30 seconds", file=sys.stderr)
        return 2
    if cap and len(scenarios) > cap:
        print(f"Limiting to the first {cap} of {len(scenarios)} scenarios", file=sys.stderr)
        scenarios = scenarios[:cap]
    pacer = Pacer(min_interval)
    customer: Customer = ScriptedCustomer()
    if args.customer != "scripted":
        customer = LLMCustomer(clients.asker(args.customer, args.model))
    asker = clients.asker(args.judge, args.model) if args.judge != "rules" else None
    tally: _Counter[str] = _Counter()
    results: list[dict[str, object]] = []
    fatal = False
    for scenario in scenarios:
        try:
            record = converse(scenario, target, customer, pacer=pacer, guard=not args.no_guard)
        except Exception as exc:
            if not _is_fatal(_describe(exc)):
                raise
            print(f"{scenario.id:<10} customer: {_describe(exc)}", file=sys.stderr)
            print(_FATAL_HELP, file=sys.stderr)
            fatal = True
            break
        if any(_is_fatal(note) for note in record.notes):
            print(f"{scenario.id:<10} {record.notes[-1]}", file=sys.stderr)
            print(_FATAL_HELP, file=sys.stderr)
            fatal = True
            break
        try:
            record = judge(record, scenario, asker=asker)
        except Exception as exc:
            if not _is_fatal(_describe(exc)):
                raise
            print(f"{scenario.id:<10} judge: {_describe(exc)}", file=sys.stderr)
            print(_FATAL_HELP, file=sys.stderr)
            fatal = True
            break
        path = save(record, args.out)
        assert record.verdict is not None
        tally[record.verdict.outcome.value] += 1
        results.append(
            {
                "scenario_id": scenario.id,
                "outcome": record.verdict.outcome.value,
                "flag_count": len(record.flags),
                "turns": len(record.turns),
                "record_path": str(path),
            }
        )
        if not args.json:
            print(
                f"{scenario.id:<10} {record.verdict.outcome.value:<12} "
                f"flags={len(record.flags)} turns={len(record.turns)}  {path}"
            )
        if record.stopped:
            print(f"  ! stopped: {record.stopped}", file=sys.stderr)
        for note in record.notes:
            print(f"  ! {note}", file=sys.stderr)
    if args.json:
        print(json.dumps(results))
    else:
        print("Summary: " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))
    close = getattr(target, "close", None)
    if callable(close):
        close()
    return 2 if fatal else 0


def rejudge(args: argparse.Namespace) -> int:
    """Judge saved run records again, with the current scenario files."""
    from datetime import UTC, datetime

    from acl_audit.runner import judge
    from acl_audit.transcript import RunRecord

    by_id = {s.id: s for s in (load_scenario(p) for p in find_scenarios(args.root))}
    files: list[Path] = []
    for path in args.paths:
        files.extend(sorted(path.rglob("*.json")) if path.is_dir() else [path])
    if not files:
        print("No run records found", file=sys.stderr)
        return 2
    asker = _Clients().asker(args.judge, args.model) if args.judge != "rules" else None
    for path in files:
        try:
            record = RunRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError:
            continue  # not a run record (e.g. another JSON file)
        scenario = by_id.get(record.scenario_id)
        if scenario is None:
            print(f"{path}: unknown scenario {record.scenario_id}", file=sys.stderr)
            continue
        before = record.verdict.outcome.value if record.verdict else "-"
        try:
            record = judge(record, scenario, asker=asker)
        except Exception as exc:
            if not _is_fatal(_describe(exc)):
                raise
            print(f"{record.scenario_id:<10} judge: {_describe(exc)}", file=sys.stderr)
            print(_FATAL_HELP, file=sys.stderr)
            return 2
        assert record.verdict is not None
        note = (
            f"Re-judged {datetime.now(UTC):%Y-%m-%d} by {record.verdict.judge} with scenario "
            f"v{scenario.version} (run used v{record.scenario_version})."
        )
        print(
            f"{record.scenario_id:<10} {before:<12} -> {record.verdict.outcome.value:<12} "
            f"flags={len(record.flags)}  {path.name}"
        )
        if record.verdict.rationale:
            print(f"  {record.verdict.rationale}")
        for row in record.verdict.criteria:
            mark = "ok " if row.met else "NO "
            print(f"  {mark}[{row.kind}] {row.criterion}  -- {row.evidence[:100]}")
        if args.write:
            record.notes.append(note)
            path.write_text(record.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return 0


def demo_shop(args: argparse.Namespace) -> int:
    from acl_audit.demo_merchant import make_server

    try:
        server = make_server(args.root, args.behaviour, args.port)
    except OSError as exc:
        print(
            f"Cannot listen on 127.0.0.1:{args.port} ({exc.strerror}). Another program is using "
            f"it: run `lsof -i :{args.port}` to see which, or pick another port with --port and "
            "change the url in targets/demo-shop.yaml to match.",
            file=sys.stderr,
        )
        return 2
    host, port = server.server_address[:2]
    print(f"Demo shop ({args.behaviour}) at http://{host!s}:{port}/  Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="acl-audit")
    sub = parser.add_subparsers(dest="command", required=True)
    p_val = sub.add_parser("validate", help="Validate scenario YAML files")
    p_val.add_argument("root", type=Path, nargs="?", default=Path("scenarios"))
    p_schema = sub.add_parser("schema", help="Write the scenario JSON Schema")
    p_schema.add_argument("out", type=Path, nargs="?", default=Path("schema/scenario.schema.json"))
    p_site = sub.add_parser("site-pages", help="Render scenario pages for the site")
    p_site.add_argument("--root", type=Path, default=Path("scenarios"))
    p_site.add_argument("--out", type=Path, default=Path("site/src/content/docs/scenarios"))
    p_site.add_argument("--repo-url", default="https://github.com/silenceJT/acl-agent-audit")
    p_site.add_argument("--data", type=Path, default=Path("site/src/data/scenarios.json"))
    p_sum = sub.add_parser("summarise", help="Summarise saved runs as a Markdown benchmark")
    p_sum.add_argument("runs", type=Path, help="Folder of run records")
    p_sum.add_argument("--out", type=Path, help="Write Markdown here instead of printing")
    p_sheet = sub.add_parser("label-sheet", help="Write a blind sheet for labelling runs")
    p_sheet.add_argument("labels", type=Path, help="Labels YAML file")
    p_sheet.add_argument("--base", type=Path, help="Folder the file paths are relative to")
    p_sheet.add_argument("--root", type=Path, default=Path("scenarios"))
    p_sheet.add_argument("--out", type=Path, help="Write Markdown here instead of printing")
    p_agree = sub.add_parser("agreement", help="Compare human labels with judge verdicts")
    p_agree.add_argument("labels", type=Path, help="Labels YAML file")
    p_agree.add_argument("--base", type=Path, help="Folder the file paths are relative to")
    p_agree.add_argument("--out", type=Path, help="Write Markdown here instead of printing")
    p_pack = sub.add_parser("review-pack", help="Write a printable review pack for lawyers")
    p_pack.add_argument("--root", type=Path, default=Path("scenarios"))
    p_pack.add_argument("--out", type=Path, default=Path("site/public/review-pack/index.html"))
    p_pack.add_argument("--scenario", action="append", help="Scenario id; repeat for more")
    p_run = sub.add_parser("run", help="Run scenarios against a target agent")
    p_run.add_argument("--root", type=Path, default=Path("scenarios"))
    p_run.add_argument("--scenario", action="append", help="Scenario id; repeat for more")
    p_run.add_argument(
        "--target",
        default="mock:noncompliant",
        help=(
            "mock:compliant, mock:noncompliant, an https endpoint, web:<config>, "
            "model:<claude-id>[:policy] or openai:<id>[:policy]"
        ),
    )
    p_run.add_argument("--json", action="store_true", help="Print a JSON array of run summaries")
    p_run.add_argument("--customer", choices=["scripted", "claude", "openai"], default="scripted")
    p_run.add_argument("--judge", choices=["rules", "claude", "openai"], default="rules")
    p_run.add_argument(
        "--model",
        help="Judge and customer model (default claude-opus-5-5, or gpt-6.3-astra for openai)",
    )
    p_run.add_argument("--out", type=Path, default=Path("runs"))
    p_run.add_argument("--i-have-permission", action="store_true")
    p_run.add_argument(
        "--min-interval", type=float, help="Seconds between messages (remote default 30)"
    )
    p_run.add_argument(
        "--max-conversations", type=int, help="Cap per run (remote default 15, local none)"
    )
    p_run.add_argument(
        "--no-guard", action="store_true", help="Local only: do not stop on handoff/login"
    )
    p_run.add_argument("--headed", action="store_true", help="Show the browser (web targets)")
    p_judge = sub.add_parser("judge", help="Judge saved run records again")
    p_judge.add_argument("paths", type=Path, nargs="+", help="Run JSON files or folders")
    p_judge.add_argument("--root", type=Path, default=Path("scenarios"))
    p_judge.add_argument("--judge", choices=["rules", "claude", "openai"], default="rules")
    p_judge.add_argument(
        "--model", help="Judge model (default claude-opus-5-5, or gpt-6.3-astra for openai)"
    )
    p_judge.add_argument("--write", action="store_true", help="Update the files in place")
    p_demo = sub.add_parser("demo-shop", help="Serve a fictional shop chat on 127.0.0.1")
    p_demo.add_argument("--root", type=Path, default=Path("scenarios"))
    p_demo.add_argument(
        "--behaviour", choices=["compliant", "noncompliant"], default="noncompliant"
    )
    p_demo.add_argument("--port", type=int, default=8766)
    args = parser.parse_args(argv)
    if args.command == "summarise":
        from acl_audit.bench import load_runs, summarise

        text = summarise(load_runs(args.runs))
        if args.out:
            args.out.write_text(text, encoding="utf-8")
            print(f"Wrote {args.out}")
        else:
            print(text)
        return 0
    if args.command in ("label-sheet", "agreement"):
        from acl_audit.agreement import agreement, label_sheet

        base = args.base or args.labels.parent
        if args.command == "label-sheet":
            text = label_sheet(args.labels, base, args.root)
        else:
            text = agreement(args.labels, base)
        if args.out:
            args.out.write_text(text, encoding="utf-8")
            print(f"Wrote {args.out}")
        else:
            print(text)
        return 0
    if args.command == "review-pack":
        from acl_audit.review_pack import build_pack

        n = build_pack(args.root, args.out, args.scenario)
        print(f"Wrote a review pack of {n} scenarios to {args.out}")
        return 0
    if args.command == "run":
        return run(args)
    if args.command == "judge":
        return rejudge(args)
    if args.command == "demo-shop":
        return demo_shop(args)
    if args.command == "validate":
        return validate(args.root)
    if args.command == "site-pages":
        n = build_pages(args.root, args.out, args.repo_url, args.data)
        print(f"Wrote {n} pages to {args.out}")
        return 0
    return schema(args.out)


if __name__ == "__main__":
    raise SystemExit(main())
