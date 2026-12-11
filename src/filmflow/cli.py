from __future__ import annotations

import argparse
import importlib.metadata
import json
import math
import sys
from contextlib import redirect_stdout
from functools import partial
from pathlib import Path

from . import __version__, config, events, money, project, workflow
from .config import FilmflowError
from .media import assemble, qa, review, sheet
from .media.probe import probe
from . import post

MEDIA_COMMANDS = ("qa", "sheet", "review", "assemble")


def positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def spending_cap(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError("must be a finite, nonnegative amount")
    return value


def times(text: str) -> list[float]:
    try:
        return [float(part) for part in text.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use comma-separated sample times in seconds") from exc


def package_version() -> str:
    try:
        return importlib.metadata.version("filmflow")
    except importlib.metadata.PackageNotFoundError:
        return __version__


def emit_json(data: object, stream=None) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), file=stream or sys.stdout)


class ArgumentParser(argparse.ArgumentParser):
    json_capable = False
    json_errors = False

    def parse_known_args(self, args=None, namespace=None):
        self.json_errors = False
        if self.json_capable:
            args = sys.argv[1:] if args is None else list(args)
            options = args[:args.index("--")] if "--" in args else args
            self.json_errors = "--json" in options
        parsed, extras = super().parse_known_args(args, namespace)
        self.json_errors |= getattr(parsed, "json", False)
        return parsed, extras

    def error(self, message):
        if self.json_errors:
            emit_json({"error": message})
            self.exit(2)
        super().error(message)


def build_parser() -> argparse.ArgumentParser:
    parser = ArgumentParser(prog="filmflow", allow_abbrev=False,
                            description="Produce and review video takes with explicit spending gates.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {package_version()}")
    parser.add_argument("--root", metavar="DIR", help="project root containing filmflow.yaml")
    cmds = parser.add_subparsers(dest="command", required=True,
                                 parser_class=partial(ArgumentParser, allow_abbrev=False))

    init = cmds.add_parser("init", help="initialize a film project")
    init.add_argument("directory", metavar="DIR", nargs="?")
    json_cmds = []
    for name, description in (("preflight", "validate inputs and estimate cost"), ("run", "generate drafts (dry run by default)")):
        command = cmds.add_parser(name, help=description)
        command.add_argument("ids", metavar="ID", nargs="*")
        command.add_argument("--next", type=positive, metavar="N", help="select the next N shots in order")
        section(command)
        command.add_argument("--force", action="store_true", help="override the redo limit or an explicit shot's foreign claim")
        command.add_argument("--skip-blocked", action="store_true", help="continue past blocked shots")
        command.add_argument("--max-spend", type=spending_cap, metavar="AMOUNT", help="lower the configured per-run cap")
        if name == "run":
            command.add_argument("--why", metavar="TEXT", help="record a reason for skipping production order")
            command.add_argument("--live", action="store_true", help="allow paid submissions")
        json_cmds.append(command)

    resume = cmds.add_parser("resume", help="reconcile tasks, poll and recover downloads")
    resume.add_argument("--assign", nargs=2, metavar=("TAKE", "TASK"), help="assign a verified provider task ID")
    resume.add_argument("--release", nargs="+", default=[], metavar="TAKE", help="release takes verified never to have been created")
    resume.add_argument("--repair", action="store_true", help="quarantine corrupt lines in this machine's log")

    status = cmds.add_parser("status", help="show shot and take status")
    status.add_argument("--all", action="store_true", help="include every take and status detail")
    decide = cmds.add_parser("decide", help="record a decision for a successful draft")
    decide.add_argument("take", metavar="TAKE")
    decide.add_argument("verdict", choices=events.VERDICTS)
    decide.add_argument("--range", metavar="A-B", help="trim a selected draft to a range in seconds")
    decide.add_argument("--reason", metavar="TEXT")

    quote = cmds.add_parser("quote", help="write a quote for selected drafts")
    quote.add_argument("ids", nargs="*", metavar="ID")
    quote.add_argument("--all-selected", action="store_true")
    promote = cmds.add_parser("promote", help="upgrade selected drafts from a quote")
    promote.add_argument("--quote", required=True, metavar="QID")
    promote.add_argument("--live", action="store_true", help="allow paid submissions")
    promote.add_argument("--yes", action="store_true", help="approve the quote")
    promote.add_argument("--max-spend", type=spending_cap, metavar="AMOUNT", help="lower the configured per-run cap")
    ledger = cmds.add_parser("ledger", help="show paid costs, reservations and budget remaining")
    due = cmds.add_parser("due", help="show expiry dates for selected and reviewable drafts")
    probe_cmd = cmds.add_parser("probe", help="inspect a local video file")
    probe_cmd.add_argument("file", type=Path, metavar="FILE")
    qa_cmd = cmds.add_parser("qa", help="run warning-only quality checks")
    qa_cmd.add_argument("takes", nargs="+", metavar="TAKE")
    sheet_cmd = cmds.add_parser("sheet", help="create a timestamped contact sheet")
    sheet_cmd.add_argument("take", metavar="TAKE")
    sheet_cmd.add_argument("--times", type=times, metavar="T1,T2,…")
    sheet_cmd.add_argument("--out", metavar="FILE")
    review_cmd = cmds.add_parser("review", help="generate a static review page")
    review_cmd.add_argument("ids", nargs="*", metavar="ID")
    review_cmd.add_argument("--batch", type=positive, default=10, metavar="N", help="maximum shots (default 10)")
    assemble_cmd = cmds.add_parser("assemble", help="render a rough cut in manifest order")
    section(assemble_cmd)
    assemble_cmd.add_argument("--out", metavar="FILE")
    for sub in (*json_cmds, resume, status, decide, quote, promote, ledger, due,
                qa_cmd, sheet_cmd, review_cmd, assemble_cmd):
        sub.json_capable = True
        sub.add_argument("--json", action="store_true", help="emit machine-readable JSON output")
    post.register(cmds)
    return parser


def section(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--from", dest="start", metavar="ID", help="first shot in the section")
    parser.add_argument("--to", dest="end", metavar="ID", help="last shot in the section, inclusive")


def output_path(state: events.State, path: str | None) -> Path | None:
    if path is None:
        return None
    output = Path(path).expanduser()
    if output.is_absolute():
        if not output.is_relative_to(state.root):
            raise FilmflowError("--out must be inside the project")
        output = output.relative_to(state.root)
    return state.root / config.relative_path(state.root, str(output), "--out")


def render_media(state: events.State, args) -> dict:
    if args.command == "qa":
        takes = [state.take(tid) for tid in args.takes]
        for take in takes:
            if take.status != "succeeded":
                raise FilmflowError(f"{take.id}: a successful task is required for QA")
        entries = []
        for take in takes:
            report = qa.run(state, take)
            entries.append({"take_id": take.id, "path": str(state.root / take.qa),
                            "warnings": [flag["message"] for flag in report["warnings"]],
                            "metrics": report["metrics"]})
        return {"takes": entries}
    if args.command == "sheet":
        take = state.take(args.take)
        if take.video is None:
            raise FilmflowError(f"{take.id}: video has not been downloaded")
        path = output_path(state, args.out)
        if path is not None:
            if path.suffix.lower() not in (".jpg", ".jpeg") or path.exists() or path.is_symlink():
                raise FilmflowError("Sheet output must be a new .jpg or .jpeg file")
        else:
            path = state.config.runtime / "qa" / take.id / state.machine / "contact.jpg"
        samples = sheet.make_sheet(state.root / take.video, path, args.times)
        return {"path": str(path), "take_id": take.id, "times": samples}
    if args.command == "review":
        return review.build_data(state, args.ids, args.batch)
    return assemble.assemble_data(state, args.start, args.end, output_path(state, args.out))


def dispatch(state: events.State, args) -> int:
    command = args.command
    if command == "preflight":
        workflow.drafts(state, args)
    elif command == "run":
        return workflow.run(state, args)
    elif command == "promote":
        return workflow.promote(state, args)
    elif command == "resume":
        return workflow.resume(state, args)
    elif command == "status":
        money.status(state, args.all)
    elif command == "decide":
        money.decide(state, args.take, args.verdict, args.range, args.reason)
    elif command == "quote":
        quote = money.make_quote(state, args.ids, args.all_selected)
        money.show_quote(state, quote)
        print(f"Approve with: filmflow promote --quote {quote.id} --live --yes")
    elif command == "ledger":
        money.ledger(state)
    elif command == "due":
        money.due(state)
    elif command in MEDIA_COMMANDS:
        result = render_media(state, args)
        if command == "qa":
            for row in result["takes"]:
                print(f"{row['path']} · {len(row['warnings'])} warnings")
        else:
            print(result["path"])
    return 0


def dispatch_json(state: events.State, args) -> tuple[int, dict]:
    command = args.command
    if command == "preflight":
        return workflow.preflight_json(state, args)
    if command == "run":
        return workflow.run_json(state, args)
    if command == "promote":
        return workflow.promote_json(state, args)
    if command == "resume":
        return workflow.resume_json(state, args)
    if command == "status":
        return 0, money.status_data(state, args.all)
    if command == "decide":
        return 0, money.decide(state, args.take, args.verdict, args.range, args.reason, quiet=True)
    if command == "quote":
        quote = money.make_quote(state, args.ids, args.all_selected)
        return 0, money.quote_data(state, quote)
    if command == "ledger":
        return 0, money.ledger_data(state)
    if command == "due":
        return 0, money.due_data(state)
    if command in MEDIA_COMMANDS:
        return 0, render_media(state, args)
    raise FilmflowError(f"--json is not supported for {command}")


def _error_payload(args, message: str) -> dict:
    payload = {"error": message}
    if (args.command == "run" and args.live) or (args.command == "promote" and args.live and args.yes):
        payload["hint"] = "read status --json and ledger --json"
    return payload


def _run_dispatch(state: events.State, args) -> int:
    if not getattr(args, "json", False):
        return dispatch(state, args)
    out = sys.stdout
    with redirect_stdout(sys.stderr):
        code, payload = dispatch_json(state, args)
    emit_json(payload, out)
    return code


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        handler = getattr(args, "handler", None)
        if handler is not None:
            return handler(args)
        if args.command == "init":
            if args.directory is not None and args.root is not None:
                raise FilmflowError("Pass DIR or --root to init")
            print(f"Initialized {project.init(args.directory or args.root)}")
            return 0
        if args.command == "probe":
            path = Path(args.root).expanduser() / args.file if args.root else args.file
            print(json.dumps(probe(path), indent=2))
            return 0

        settings = config.load(config.find_root(args.root))
        record = (args.command in ("resume", "decide", "quote", "qa", "sheet")
                  or (args.command == "run" and args.live)
                  or (args.command == "promote" and args.live and args.yes))
        if record:
            with events.locked(settings, config.machine_id()):
                state = events.State(settings)
                state.verify_writable(check_logs=not (args.command == "resume" and args.repair))
                return _run_dispatch(state, args)
        state = events.State(settings)
        for path in state.conflicts():
            print(f"Warning: sync conflict at {path.relative_to(state.root)}", file=sys.stderr)
        for problem in state.problems:
            print(f"Warning: {problem.describe()}", file=sys.stderr)
        return _run_dispatch(state, args)
    except (FilmflowError, OSError, ValueError) as exc:
        if getattr(args, "json", False):
            emit_json(_error_payload(args, str(exc)))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if getattr(args, "json", False):
            emit_json(_error_payload(args, "Interrupted. Use filmflow resume to recover submitted tasks."))
        else:
            print("Interrupted. Use filmflow resume to recover submitted tasks.", file=sys.stderr)
        return 130
