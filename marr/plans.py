"""Run a single CLI role with the user's own subscription and no API key fallback."""

import json
import os
import subprocess
from tempfile import TemporaryDirectory
import time

from .chat import BadResponse, Chat, decode_reply
from .config import Exhausted
from .quota import Allowance, snapshot, window


def cli(args, cwd, timeout, prompt=""):
    try:
        proc = subprocess.run(args, cwd=cwd, input=prompt.encode(), capture_output=True,
                              timeout=timeout, check=True)
        return proc.stdout.decode("utf-8")
    except (OSError, UnicodeError, subprocess.SubprocessError):
        # Neither stderr nor the prompt belongs in the public diagnostics.
        raise RuntimeError(f"{args[0]} CLI failed or timed out. Check installation and subscription login.") from None


def authenticate(provider, cwd):
    if provider == "codex":
        if any(os.environ.get(k) for k in ("CODEX_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL")):
            raise Exhausted("Unset API credentials and endpoint overrides for a Codex plan run")
        try:
            status = subprocess.run(["codex", "login", "status"], cwd=cwd, capture_output=True,
                                    timeout=12, check=True)
        except (OSError, subprocess.SubprocessError):
            raise Exhausted("Check Codex installation and ChatGPT login") from None
        if b"logged in using chatgpt" not in (status.stdout + status.stderr).lower():
            raise Exhausted("Codex requires a ChatGPT login")
    else:
        if any(os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                                           "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
                                           "CLAUDE_CODE_USE_FOUNDRY")):
            raise Exhausted("Unset API credentials and endpoint overrides for a Claude plan run")
        try:
            auth = json.loads(cli(["claude", "auth", "status"], cwd, 12))
            if auth.get("loggedIn") is True and auth.get("authMethod") == "claude.ai":
                return
        except (ValueError, RuntimeError, AttributeError):
            pass
        raise Exhausted("Check Claude Code installation and claude.ai subscription login")


def command(model):
    provider, _, name = model.partition(":")
    if provider == "codex":
        args = ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check",
                "--ignore-user-config", "--sandbox", "read-only", "--disable", "shell_tool",
                "--disable", "multi_agent", "--disable", "multi_agent_v2", "-c", 'web_search="disabled"']
    else:
        args = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--tools", "",
                "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                "--no-session-persistence", "--max-turns", "1"]
    if name:
        args.extend(["--model", name])
    if provider == "codex":
        args.append("-")
    return args


def tokens(usage, provider):
    if provider == "codex":
        cached = usage.get("cached_input_tokens")
        writes = usage.get("cache_write_input_tokens")
        x = usage["input_tokens"]
    else:
        cached = usage.get("cache_read_input_tokens")
        writes = usage.get("cache_creation_input_tokens")
        if any(type(v) is not int or v < 0 for v in (usage["input_tokens"], cached, writes) if v is not None):
            raise ValueError("Invalid CLI token counts")
        x = usage["input_tokens"] + (cached or 0) + (writes or 0)
    return {"prompt_tokens": x, "completion_tokens": usage["output_tokens"],
            "prompt_tokens_details": {"cached_tokens": cached, "cache_write_tokens": writes},
            "completion_tokens_details": {"reasoning_tokens": usage.get("reasoning_output_tokens")}}


def decode(provider, stream):
    """Use only transport events. Agent-generated text never controls the budget."""
    output, usage, windows = None, None, {}
    for line in stream.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        kind = event.get("type")
        if provider == "codex":
            if kind == "item.completed" and event["item"]["type"] == "agent_message":
                output = event["item"]["text"]
            if kind == "turn.completed":
                if usage is not None:
                    raise ValueError("Unexpected extra turn")
                usage = tokens(event["usage"], provider)
        elif kind == "result":
            usage = tokens(event["usage"], provider)
            if not event.get("is_error"):
                output = event.get("result")
        elif kind == "rate_limit_event":
            info = event["rate_limit_info"]
            if info.get("status") == "rejected" or info.get("isUsingOverage"):
                raise Exhausted("Claude rate limit or extra usage reported")
            key = info.get("rateLimitType")
            fraction = info.get("utilization")
            if key in ("five_hour", "seven_day") and type(fraction) in (int, float):
                windows[key] = window(round(100 * fraction, 8), info.get("resetsAt"))
    return output, usage, windows


class Plan:
    prepare = Chat.prepare

    def __init__(self, cfg):
        self.timeout = cfg["limits"]["request_seconds"]
        self.output = cfg["limits"]["max_output_tokens"]
        self.budget = Allowance(cfg["plan_budget"].get("percent"))
        self.last_claude = None
        self.before = None
        self.uncertain = False

    def admit(self, model):
        provider = model.partition(":")[0]
        self.budget.check()
        try:
            with TemporaryDirectory() as cwd:
                authenticate(provider, cwd)
            if self.budget.limit is not None:
                observed = snapshot(provider, last=self.last_claude)
                self.budget.observe(provider, observed, time.time())
                self.before = self.budget.spent()
        except Exhausted as exc:
            self.budget.block = str(exc)
            raise

    def send(self, body):
        model = body["model"]
        provider = model.partition(":")[0]
        prompt = "\n\n".join(m["content"] for m in body["messages"])
        started = time.time()
        with TemporaryDirectory() as cwd:
            raw = cli(command(model), cwd, self.timeout, prompt)
        try:
            output, usage, updates = decode(provider, raw)
        except (ValueError, KeyError, AttributeError, TypeError, OverflowError):
            raise BadResponse("Invalid CLI response or usage data") from None
        return {"text": output, "usage": usage, "updates": updates, "started": started}

    def settle(self, row, envelope, node):
        provider = row["model"].partition(":")[0]
        row.update(provider=provider, task=node, plan_points=None)
        if self.budget.limit is None:
            return
        try:
            updates = envelope.get("updates", {})
            if provider == "claude" and set(updates) == set(self.budget.latest[provider]):
                current = updates
                self.last_claude = (time.time(), updates)
            else:
                current = snapshot(provider, envelope.get("started", time.time()))
            # Reaching the allowance stops the next dispatch, even if this answer is valid.
            self.budget.observe(provider, current, time.time(), after=True)
            row["plan_points"] = round(self.budget.spent() - self.before, 8)
        except Exhausted as exc:
            self.uncertain = True
            self.budget.block = str(exc)
            raise

    @staticmethod
    def parse(envelope):
        try:
            return decode_reply(envelope["text"])
        except (TypeError, ValueError):
            raise BadResponse("Expected one JSON role response from the CLI") from None

    def summary(self, usage):
        measured = self.budget.limit is not None and bool(self.budget.latest)
        summary = {"limit": self.budget.limit, "points": self.budget.spent() if measured and not self.uncertain else None,
                   "stop": self.budget.block,
                   "windows": {key: self.budget.changes(key) for key in self.budget.latest}}
        usage.update(subscription=summary, api_calls=0, plan_calls=len(usage["calls"]), cost_usd=None,
                     blocked=usage["blocked"] or bool(self.budget.block))
