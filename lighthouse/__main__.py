import argparse
import asyncio
import json
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from .config import MODES
from .engine import Research
from .study import Programs
from .paper import manuscript, pull_request
from .replay import pin, replay


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(prog="lighthouse", description="Research with executable certificates")
    sub = parser.add_subparsers(required=True, dest="command")
    watch = sub.add_parser("watch", help="Watch live events on a private loopback URL")
    watch.add_argument("directory", help="Run output directory. It may not exist yet.")
    watch.add_argument("--port", type=int, default=0, help="Local port, selected automatically by default")
    run = sub.add_parser("run", help="Solve a problem")
    run.add_argument("problem")
    run.add_argument("--config", required=True)
    study = sub.add_parser("study", help="Run trusted research programs in a supplied directory")
    study.add_argument("directory")
    for command in (run, study):
        command.add_argument("--mode", choices=MODES, help="Override the mode (default build)")
        command.add_argument("--max-hypotheses", type=int, help="Maximum proposals per research task")
        command.add_argument("--max-subagents", type=int, help="Shared role invocation ceiling")
        command.add_argument("--web-config", help="Opt into a bounded web search policy from a JSON file")
        command.add_argument("--trace", choices=("full", "metadata"), help="Record traffic locally, optionally omit bodies")
        command.add_argument("--reuse", action="append", default=[], metavar="RESULTS",
                             help="Replay a successful archive and consider exact matching witnesses")
        command.add_argument("--regressions-from", action="append", default=[], metavar="JSON",
                             help="Import an inspected regressions.json file")
        command.add_argument("--dispute", action="append", default=[], metavar="ID",
                             help="Request fresh independent judgment if this imported negative passes")
        command.add_argument("--out", help="New output directory")
        command.add_argument("--quiet", action="store_true")
    paper = sub.add_parser("paper", help="Assemble a reviewed narrative and verified evidence")
    paper.add_argument("directory")
    paper.add_argument("--out", help="New Markdown file. Defaults to standard output")
    pr = sub.add_parser("pr", help="Render a GitHub PR body without publishing")
    pr.add_argument("directory")
    pr.add_argument("--repo", required=True, help="GitHub owner/repo containing the submitted revision")
    pr.add_argument("--revision", help="Full Git commit SHA. Defaults to HEAD")
    for mode, desc in [("replay", "Recheck certificates"), ("pin", "Export contract for review")]:
        cmd = sub.add_parser(mode, help=desc)
        cmd.add_argument("problem")
        cmd.add_argument("directory")
        if mode == "pin":
            cmd.add_argument("destination")
    args = parser.parse_args()
    try:
        if args.command == "watch":
            from .watch import watch as serve_monitor
            serve_monitor(args.directory, args.port)
            return 0
        if args.command == "pr":
            revision = args.revision or subprocess.check_output(
                ["git", "-C", args.directory, "rev-parse", "HEAD"], text=True).strip()
            body = pull_request(args.directory, args.repo, revision)
            sys.stdout.buffer.write(body.encode("utf-8"))
            return 0
        if args.command == "paper":
            body = manuscript(args.directory)
            if args.out:
                with Path(args.out).open("x", encoding="utf-8") as out:
                    out.write(body)
            else:
                sys.stdout.buffer.write(body.encode("utf-8"))
            return 0
        local = args.command == "study"
        problem = read(Path(args.directory) / "problem.json" if local else args.problem)
        if args.command == "replay":
            summary = replay(problem, args.directory)
        elif args.command == "pin":
            pin(problem, args.directory, args.destination)
            summary = {"exported": args.destination, "notice": "Review this contract before using it as a criterion."}
        else:
            out = Path(args.out or datetime.now().strftime("runs/%Y%m%d-%H%M%S-%f"))
            programs = Programs(args.directory, args.mode or "build") if local else None
            settings = programs.settings() if local else read(args.config)
            if args.web_config:
                settings["web"] = read(args.web_config)
            if args.trace:
                settings["trace"] = args.trace
            if args.mode:
                settings["mode"] = args.mode
            for key in ("max_hypotheses", "max_subagents"):
                if getattr(args, key) is not None:
                    settings.setdefault("limits", {})[key] = getattr(args, key)

            def log(e):
                print(f"[{e['node']}] {e['phase']} · {e['message']}", file=sys.stderr, flush=True)
            engine = Research(settings, agents=programs, output=out, progress=None if args.quiet else log,
                              reuse=args.reuse, regressions=args.regressions_from, dispute=args.dispute)
            report = asyncio.run(engine.run(problem))
            summary = {"mode": report["mode"], "status": report["status"], "reason": report["root"]["reason"],
                       "answer": report["root"].get("answer"), "usage": report["usage"],
                       "claims": report["root"]["claims"], "regressions": str(out / "regressions.json"),
                       "monitor": str(out / ".lighthouse/monitor.html"), "tree": str(out / "tree.json"),
                       "report": str(out / "report.html"), "tasks": str(out / "tasks/REPORT.md")}
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return {"verified": 0, "conditional": 2, "unverifiable": 3, "failed": 4,
                "exhausted": 5, "error": 6}.get(summary.get("status"), 0)
    except (OSError, subprocess.CalledProcessError, ValueError, RuntimeError, KeyError, TypeError, IndexError, SyntaxError, RecursionError) as exc:
        print(f"Error · {exc}", file=sys.stderr)
        return 6


if __name__ == "__main__":
    raise SystemExit(main())
