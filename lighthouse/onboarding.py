"""Resolve a first run without guessing who pays or silently selecting a remote provider."""

from pathlib import Path
import sys

from .kernel import require

PACKAGE = Path(__file__).resolve().parent


def resource(name):
    installed = PACKAGE / name
    if installed.is_dir():
        return installed
    return PACKAGE.parent / {"census": "problems/census-coverage", "agent_skill": ".agents/skills/lighthouse"}[name]


def install_skill(root):
    text = (resource("agent_skill") / "SKILL.md").read_bytes()
    files = []
    for kind in (".agents", ".claude"):
        path = Path(root) / kind / "skills/lighthouse/SKILL.md"
        require(not any(p.is_symlink() for p in (path, *list(path.parents)[:3])),
                "Refusing to write through a skill symlink")
        if path.exists():
            require(path.is_file() and path.read_bytes() == text, f"Existing skill differs at {path}")
        files.append(path)
    for path in files:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(text)
    return {"workspace_skills": [str(p) for p in files]}


def ask(label, flag):
    require(sys.stdin.isatty(), f"Missing {flag}. Non-interactive runs require an explicit value.")
    print(label, file=sys.stderr, end=" ", flush=True)
    try:
        text = input().strip()
    except EOFError:
        text = ""
    require(text, "Cancelled before dispatch")
    return text


def configure(args, supplied):
    cfg = supplied.copy()
    require(not (args.provider and args.config), "Choose --provider or --config")
    if not args.config:
        provider = args.provider or ask("Which subscription should receive this task? (codex/claude)", "--provider")
        require(provider in ("codex", "claude"), "Choose codex or claude")
        cfg = {"backend": "plan", "models": [provider], "trace": "metadata"}
    limits = cfg.setdefault("limits", {}).copy()
    cfg["limits"] = limits
    if args.max_tokens is not None:
        limits["max_tokens"] = args.max_tokens
    if cfg.get("backend") == "plan":
        if args.plan_percent is not None:
            require("plan_budget" not in cfg, "Choose a plan budget in one place")
            cfg["plan_budget"] = {"percent": args.plan_percent}
        if args.calls_only:
            require("plan_budget" not in cfg, "Cannot override a configured plan budget")
            cfg["plan_budget"] = {"calls_only": True}
        if "plan_budget" not in cfg:
            amount = ask("Maximum plan percentage points for this run? (0 blocks calls)", "--plan-percent")
            cfg["plan_budget"] = {"percent": float(amount)}
        if "calls_only" in cfg["plan_budget"] and "max_subagents" not in limits and args.max_subagents is None:
            limits["max_subagents"] = int(ask("Maximum CLI calls with percentage tracking off?", "--max-subagents"))
    else:
        require(args.plan_percent is None and not args.calls_only, "Subscription flags need a plan provider")
        if cfg.get("backend") == "chat" and "max_tokens" not in limits:
            limits["max_tokens"] = int(ask("Maximum API tokens for this run?", "--max-tokens"))
    return cfg
