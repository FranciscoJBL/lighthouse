"""Subscription windows. Only provider telemetry can move a measured budget."""

import asyncio
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import time

from . import __version__
from .config import Exhausted
from .kernel import require
from .observe import PRIVATE


def claude_path():
    return Path.home() / PRIVATE / "claude-quota.json"


def window(used, reset):
    require(type(used) in (int, float) and 0 <= used <= 100
            and type(reset) is int and reset > 0, "Invalid usage window")
    return {"percent": used, "reset": reset}


def codex_windows(result):
    buckets = result.get("rateLimitsByLimitId") or {}
    main = result.get("rateLimits") or {}
    # A model-specific bucket can be stricter than the account default.
    buckets = {**({main.get("limitId") or "codex": main} if main else {}), **buckets}
    return {f"{key}.{name}": window(row.get("usedPercent"), row.get("resetsAt"))
            for key, bucket in buckets.items() for name in ("primary", "secondary")
            if (row := bucket.get(name)) is not None}


def claude_windows(status):
    limits = status.get("rate_limits") or {}
    return {name: window(row.get("used_percentage"), row.get("resets_at"))
            for name in ("five_hour", "seven_day") if (row := limits.get(name)) is not None}


def save_claude(status, path, now):
    """A Claude Code status line can supply a baseline. Drop all unrelated fields."""
    windows = claude_windows(status)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as out:
        json.dump({"at": now, "windows": windows}, out, allow_nan=False)
    os.replace(out.name, path)
    return windows


def read_claude(path, now, since=0, last=None):
    record = json.loads(path.read_text(encoding="utf-8"))
    if last and record["at"] <= last[0] and now - 300 <= last[0] <= now and since <= last[0]:
        return last[1]
    if not max(now - 300, since) <= record["at"] <= now:
        raise Exhausted("A fresh Claude Code status line is required")
    return {name: window(row["percent"], row["reset"]) for name, row in record["windows"].items()
            if name in ("five_hour", "seven_day")}


async def codex_read():
    """Perform the app-server handshake without requesting a thread, turn or credential."""
    with TemporaryDirectory() as cwd:
        proc = await asyncio.create_subprocess_exec(
            "codex", "app-server", "--listen", "stdio://", cwd=cwd, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=2_000_000)

        async def exchange(seq, method, params):
            request = {"method": method, "params": params}
            if seq is not None:
                request["id"] = seq
            proc.stdin.write((json.dumps(request) + "\n").encode())
            await proc.stdin.drain()
            while seq is not None:
                line = await proc.stdout.readline()
                if not line:
                    raise Exhausted("Codex app-server unavailable. Check sign-in and writable CLI state.")
                reply = json.loads(line)
                if reply.get("id") == seq:
                    if "result" not in reply:
                        raise Exhausted("Codex did not report subscription limits")
                    return reply["result"]

        try:
            await exchange(1, "initialize", {"clientInfo": {"name": "marr", "version": __version__}})
            await exchange(None, "initialized", {})
            return codex_windows(await exchange(2, "account/rateLimits/read", {}))
        finally:
            proc.stdin.close()
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            await proc.wait()


def snapshot(provider, since=0, last=None):
    try:
        if provider == "codex":
            return asyncio.run(asyncio.wait_for(codex_read(), 15))
        return read_claude(claude_path(), time.time(), since, last)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        raise Exhausted(f"{provider} quota unavailable. Check CLI authentication and quota setup.") from None


class Allowance:
    """Charge each provider's largest observed window change once, across the entire tree."""

    def __init__(self, percent):
        self.limit = percent
        self.start = {}
        self.latest = {}
        self.block = None

    def changes(self, provider):
        return {name: round(row["percent"] - self.start[provider][name]["percent"], 8)
                for name, row in self.latest[provider].items()}

    def spent(self):
        return round(sum(max(self.changes(key).values()) for key in self.latest), 8)

    def observe(self, provider, windows, now, *, after=False):
        self.check()
        previous = self.latest.get(provider, windows)
        if not windows or set(previous) != set(windows):
            self.block = "Missing or changed subscription windows"
            raise Exhausted(self.block)
        if any(row["reset"] <= now or row["reset"] != previous[name]["reset"]
                 or row["percent"] < previous[name]["percent"] for name, row in windows.items()):
            self.block = "Subscription window expired, reset or moved backwards"
            raise Exhausted(self.block)
        self.start.setdefault(provider, windows)
        self.latest[provider] = windows
        if any(row["percent"] >= 100 for row in windows.values()):
            self.block = "Provider rate limit reached"
        elif self.limit is not None and self.spent() >= self.limit:
            self.block = "Run subscription allowance reached"
        if not after:
            self.check()

    def check(self):
        if self.limit == 0:
            self.block = "Zero subscription allowance"
        if self.block:
            raise Exhausted(self.block)
