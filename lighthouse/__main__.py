import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from .engine import Research
from .study import Programs
from .paper import manuscript
from .replay import pin, replay


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(prog="lighthouse", description="Research with executable certificates")
    sub = parser.add_subparsers(required=True, dest="command")
    run = sub.add_parser("run", help="Solve a problem")
    run.add_argument("problem")
    run.add_argument("--config", required=True)
    study = sub.add_parser("study", help="Run trusted research programs in a supplied directory")
    study.add_argument("directory")
    study.add_argument("--out", help="New output directory")
    study.add_argument("--quiet", action="store_true")
    run.add_argument("--out", help="New output directory")
    run.add_argument("--quiet", action="store_true")
    paper = sub.add_parser("paper", help="Assemble a reviewed narrative and verified evidence")
    paper.add_argument("directory")
    paper.add_argument("--out", help="New Markdown file. Defaults to standard output")
    for mode, desc in [("replay", "Recheck certificates"), ("pin", "Export contract for review")]:
        cmd = sub.add_parser(mode, help=desc)
        cmd.add_argument("problem")
        cmd.add_argument("directory")
        if mode == "pin":
            cmd.add_argument("destination")
    args = parser.parse_args()
    try:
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
            programs = Programs(args.directory) if local else None
            settings = programs.settings() if local else read(args.config)
            def log(e):
                print(f"[{e['node']}] {e['phase']} · {e['message']}", file=sys.stderr, flush=True)
            report = asyncio.run(Research(settings, agents=programs, output=out, progress=None if args.quiet else log).run(problem))
            summary = {"status": report["status"], "reason": report["root"]["reason"],
                       "answer": report["root"].get("answer"), "usage": report["usage"],
                       "report": str(out / "report.html")}
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return {"verified": 0, "conditional": 2, "unverifiable": 3, "failed": 4,
                "exhausted": 5, "error": 6}.get(summary.get("status"), 0)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, SyntaxError, RecursionError) as exc:
        print(f"Error · {exc}", file=sys.stderr)
        return 6


if __name__ == "__main__":
    raise SystemExit(main())
