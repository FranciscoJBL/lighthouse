import argparse
import asyncio
import json
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from . import __version__
from .config import Exhausted
from .onboarding import ask, configure, install_skill, resource
from .engine import Research
from .observe import PRIVATE
from .study import Census, Programs, Researchers
from .legacy import Research as LegacyResearch
from .paper import manuscript, pull_request
from .replay import checked_findings, pin, replay


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(prog="marr", description="Multi-Agent Recursive Research with executable certificates")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(required=True, dest="command")
    watch = sub.add_parser("watch", help="Watch live events on a private loopback URL")
    watch.add_argument("directory", help="Run output directory. It may not exist yet.")
    watch.add_argument("--port", type=int, default=0, help="Local port, selected automatically by default")
    demo = sub.add_parser("demo", help="Test a census hypothesis and replay the result offline")
    demo.add_argument("--out", help="New output directory")
    demo.add_argument("--quiet", action="store_true")
    skill = sub.add_parser("skill", help="Install the shared instructions into a workspace")
    skill.add_argument("--install", required=True, metavar="DIRECTORY")
    quota = sub.add_parser("quota", help="Read account limits without starting a model turn")
    quota.add_argument("provider", choices=["codex", "claude"])
    quota.add_argument("--capture", action="store_true", help="Read Claude Code status line JSON from stdin")
    run = sub.add_parser("run", help="Investigate a question from JSON or plain language")
    source = run.add_mutually_exclusive_group()
    source.add_argument("problem", nargs="?")
    source.add_argument("--goal", help="Problem in plain language")
    run.add_argument("--success", help="What would count as success?")
    run.add_argument("--config", help="Private provider configuration")
    run.add_argument("--provider", choices=["codex", "claude"], help="Use your local CLI subscription")
    budget = run.add_mutually_exclusive_group()
    budget.add_argument("--plan-percent", type=float, help="Run allowance in observed percentage points")
    budget.add_argument("--tokens-only", action="store_true", help="Authorize a token ceiling without percentage tracking")
    run.add_argument("--max-tokens", type=int, help="Shared token budget")

    study = sub.add_parser("study", help="Run trusted research programs in a supplied directory")
    study.add_argument("directory")
    # Exact reproduction flags embedded in historical manuscripts.
    for flag in ("--max-subagents", "--max-hypotheses"):
        study.add_argument(flag, type=int, help=argparse.SUPPRESS)
    for command in (run, study):
        command.add_argument("--mode", choices=("research",), help=argparse.SUPPRESS)
        command.add_argument("--resume", metavar="RESULTS", help="Continue saved work with a freshly authorized round")
        command.add_argument("--max-agents", type=int, help="Distinct agent identities across the entire run")
        command.add_argument("--max-parallel", type=int, help="Maximum parallel work")
        command.add_argument("--web-config", help="Opt into a bounded web search policy from a JSON file")
        command.add_argument("--trace", choices=("full", "metadata"), help="Record traffic locally, optionally omit bodies")
        command.add_argument("--reuse", action="append", default=[], metavar="RESULTS",
                             help="Recheck exact matching witnesses, including completed work in partial archives")
        command.add_argument("--reuse-methods", action="append", default=[], metavar="RESULTS",
                             help="Reconsider reviewed validation methods for matching targets")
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
    findings = sub.add_parser("findings", help="Recheck and list completed work, even in an unfinished run")
    findings.add_argument("directory")
    for mode, desc in [("replay", "Recheck certificates"), ("pin", "Export contract for review")]:
        cmd = sub.add_parser(mode, help=desc)
        cmd.add_argument("problem")
        cmd.add_argument("directory")
        if mode == "pin":
            cmd.add_argument("destination")
    args = parser.parse_args(None if len(sys.argv) > 1 else ["demo"])
    try:
        if args.command == "findings":
            result, inventory = checked_findings(args.directory)
            print(json.dumps({"root_status": result["status"], **inventory}, indent=2, ensure_ascii=False))
            return 0
        if args.command == "skill":
            print(json.dumps(install_skill(args.install), indent=2))
            return 0
        if args.command == "quota":
            from .quota import claude_path, save_claude, snapshot
            import time
            if args.capture:
                if args.provider != "claude":
                    parser.error("--capture expects Claude Code status line input")
                windows = save_claude(json.load(sys.stdin), claude_path(), time.time())
                print(" · ".join(f"{k} {v['percent']}%" for k, v in windows.items()) or "Quota unavailable")
            else:
                windows = snapshot(args.provider)
                if not windows or any(v["reset"] <= time.time() for v in windows.values()):
                    raise RuntimeError("Missing or expired quota")
                print(json.dumps(windows, indent=2))
            return 0
        if args.command == "demo":
            directory = resource("census")
            problem = read(directory / "problem.json")
            programs = Census(directory)
            out = Path(args.out or datetime.now().strftime("runs/census-%Y%m%d-%H%M%S-%f"))
            engine = Research(programs.settings(), agents=programs, output=out)
            result = asyncio.run(engine.run(problem))
            if result["status"] != "solved":
                raise RuntimeError(result["root"]["reason"])
            answer = replay(problem, out)["answer"]
            trial = result["root"]["hypotheses"][0]
            claims = {"hypothesis": trial["outcome"]}
            names = [problem["data"]["names"][i] for i in answer["rank"][:2]]
            (out / "problem.json").write_text(json.dumps(problem, ensure_ascii=False, indent=2), encoding="utf-8")
            if sys.stdout.isatty() and not args.quiet:
                print(f"MARR · Verified and replayed\n\n{problem['problem']}\n"
                      f"Hypothesis · {trial['hypothesis']}\n"
                      f"Prediction · {claims['hypothesis'].replace('_', ' ')}\n"
                      f"{' and '.join(names)} exceed half by {answer['margin']:,} people.\n"
                      f"{result['usage']['subagents']} local roles · 0 model calls\n\n"
                      f"Report    {out.resolve() / 'report.html'}\n"
                      f"Monitor   {out.resolve() / PRIVATE / 'monitor.html'}")
            else:
                print(json.dumps({"status": "solved", "replayed": True, "study": problem["problem"],
                                  "hypothesis": trial["hypothesis"], "test": trial["test"], "claims": claims,
                                  "leading_pair": names, "margin_above_half": answer["margin"],
                                  "usage": result["usage"], "report": str(out / "report.html"),
                                  "monitor": str(out / PRIVATE / "monitor.html")}, ensure_ascii=False, indent=2))
            if not args.quiet:
                print("Next, use marr run for your own goal or marr --help for all commands.",
                      file=sys.stderr)
            return 0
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
        if args.command == "run" and args.resume and args.problem is None and args.goal is None:
            problem = read(Path(args.resume) / "report.json")["root"]["goal"]
        elif args.command == "run" and args.problem is None:
            problem = {"problem": args.goal or ask("What question should MARR investigate?", "--goal"),
                       "success": args.success or ask("What would count as success?", "--success")}
        else:
            if args.command == "run" and args.success is not None:
                parser.error("Use --success with --goal, not a problem file")
            problem = read(Path(args.directory) / "problem.json" if local else args.problem)
        if args.command == "replay":
            summary = replay(problem, args.directory)
        elif args.command == "pin":
            pin(problem, args.directory, args.destination)
            summary = {"exported": args.destination, "notice": "Review this contract before using it as a criterion."}
        else:
            out = Path(args.out or datetime.now().strftime("runs/%Y%m%d-%H%M%S-%f"))
            programs = None
            if local:
                v1 = any((Path(args.directory) / name).exists() for name in ("researcher.py", "verifier.py"))
                programs = Researchers(args.directory) if v1 else Programs(args.directory)
            settings = programs.settings() if local else configure(args, read(args.config) if args.config else {})
            if args.web_config:
                settings["web"] = read(args.web_config)
            if args.trace:
                settings["trace"] = args.trace
            for key in ("max_agents", "max_parallel", "max_subagents", "max_hypotheses"):
                if getattr(args, key, None) is not None:
                    settings.setdefault("limits", {})[key] = getattr(args, key)

            def log(e):
                print(f"[{e['node']}] {e['phase']} · {e['message']}", file=sys.stderr, flush=True)
            legacy = local and not v1
            if legacy and args.resume:
                parser.error("Resume requires a v1 study")
            runner = LegacyResearch if legacy else Research
            source = args.resume
            while True:
                engine = runner(settings, agents=programs, output=out, progress=None if args.quiet else log,
                                **({} if legacy else {"resume": source}),
                                reuse=args.reuse, reuse_methods=args.reuse_methods,
                                regressions=args.regressions_from, dispute=args.dispute)
                report = asyncio.run(engine.run(problem))
                if args.command == "run" and args.problem is None:
                    (out / "problem.json").write_text(json.dumps(problem, ensure_ascii=False, indent=2), encoding="utf-8")
                if (local or report["status"] != "paused" or args.quiet or not sys.stdin.isatty()
                        or "token" not in report["root"]["reason"].lower()
                        or report["usage"]["unconfirmed_reservation"]):
                    break
                print(f'Paused · {report["root"]["reason"]} · {out / "report.html"}', file=sys.stderr)
                print(f'Authorize a new round with the same providers {engine.cfg["models"]} '
                      f'and a fresh allowance under {settings.get("plan_budget", "API billing")}? '
                      'Enter additional tokens or press Enter to stay paused.', file=sys.stderr)
                more = sys.stdin.readline().strip()
                if not more or more == "0":
                    break
                if not more.isdecimal() or not 0 < int(more) <= 10**9:
                    raise ValueError("Invalid token allowance. Round remains paused.")
                settings["limits"]["max_tokens"] = int(more)
                source, out = out, out.with_name(out.name + "-next")
            summary = {"mode": report["mode"], "status": report["status"], "reason": report["root"]["reason"],
                       "answer": report["root"].get("answer"), "usage": report["usage"],
                       "unverified_candidate": report["root"].get("unverified_candidate"),
                       "stop_kind": report["root"].get("stop_kind"),
                       "hypothesis": report["root"].get("hypothesis"), "test": report["root"].get("test"),
                       "findings": str(out / "findings.json"),
                       "claims": report["root"].get("claims"), "regressions": str(out / "regressions.json"),
                       "monitor": str(out / PRIVATE / "monitor.html"), "tree": str(out / "tree.json"),
                       "report": str(out / "report.html"), "tasks": str(out / "tasks/REPORT.md")}
            if not legacy:
                summary.update(graph=str(out / "graph.json"), round=report["round"],
                               hypotheses=report["root"]["hypotheses"], basis=report["root"].get("origin"))
                if report["status"] != "solved":
                    summary["unverified_candidate"] = report["root"].get("candidate")
                if report["status"] in ("paused", "dead_end"):
                    summary["resume"] = f"Supply --resume {out} with a new output directory and explicit round budget."
            if args.command == "run" and args.problem is None:
                summary["problem"] = str(out / "problem.json")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return {"solved": 0, "known": 2, "dead_end": 3, "paused": 5, "verified": 0, "conditional": 2, "unverifiable": 3, "failed": 4,
                "exhausted": 5, "error": 6}.get(summary.get("status"), 0)
    except (Exhausted, OSError, subprocess.CalledProcessError, ValueError, RuntimeError, KeyError, TypeError, AttributeError, IndexError, SyntaxError, RecursionError) as exc:
        print(f"Error · {exc}", file=sys.stderr)
        return 6


if __name__ == "__main__":
    raise SystemExit(main())
