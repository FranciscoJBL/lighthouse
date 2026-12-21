"""Run-local task state and a journal of explicit protocol traffic. No provider envelopes."""

import json
import os
import re
from datetime import datetime, timezone

from .kernel import encode

PRIVATE = ".marr"
LEGACY_PRIVATE = ".lighthouse"
PRIVATE_DIRS = frozenset((PRIVATE, LEGACY_PRIVATE))
SENSITIVE = re.compile(r"(?:^|[_-])(?:authorization|cookie|secret|password|access_token|refresh_token|api_?key|private_key|token)$", re.I)
HIDDEN = {"reasoning", "reasoning_content", "chain_of_thought", "thinking", "analysis_trace"}


def clean(data):
    """Only journal application data. Drop credentials, attachment bytes and private reasoning."""
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            key = str(k)
            if key.lower() in HIDDEN:
                continue
            if SENSITIVE.search(key):
                out[key] = "[redacted]"
            elif key in ("explanation", "evidence") and isinstance(v, str) and v.startswith(("{", "[")):
                # Apply the same journal filters after the candidate's JSON was packed into text.
                try:
                    structured = json.loads(v)
                    out[key] = encode(clean(structured)) if encode(structured) == v else clean(v)
                except (ValueError, RecursionError):
                    out[key] = clean(v)
            elif key == "artifacts" and isinstance(v, list):
                out[key] = [a.get("name") for a in v if isinstance(a, dict)]
            else:
                out[key] = clean(v)
        return out
    if isinstance(data, (list, tuple)):
        return [clean(value) for value in data]
    if isinstance(data, str):
        return re.sub(r"(?i)\b(Bearer\s+|sk-)[a-z0-9._~+/-]{8,}", "[redacted]", data)
    return data


def atomic(path, content):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)


class Monitor:
    def __init__(self, output, mode, trace="full"):
        self.output = output
        self.private = output / PRIVATE if output else None
        self.trace = trace
        self.tree = {"version": 1, "mode": mode, "status": "running", "nodes": {}}
        self.nodes = self.tree["nodes"]
        self.seq = self.count = self.ms = 0
        self.owners = {}

    def start(self):
        self.tree["started"] = datetime.now(timezone.utc).isoformat()
        if self.private:
            self.private.mkdir(mode=0o700)
        self.append("run", mode=self.tree["mode"], started=self.tree["started"], trace=self.trace)

    def append(self, event_type, **data):
        self.seq += 1
        if self.private:
            entry = {"seq": self.seq, "ms": self.ms, "type": event_type, **data}
            with (self.private / "trace.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(encode(entry) + "\n")

    def publish(self, *changes):
        for change in changes:
            current = self.nodes.setdefault(change["id"], {})
            current.update(change)
        self.tree.update(elapsed_ms=self.ms, messages=self.count)
        self.append("tree", changes=changes)
        if self.output:
            atomic(self.output / "tree.json", encode(self.tree))

    def message(self, node, kind, sender, receiver, body, **extra):
        self.count += 1
        if extra.get("call") in self.owners:
            extra["agent_id"] = self.owners[extra["call"]]
        self.append("message", number=self.count, node=node, depth=self.nodes[node]["depth"],
                    kind=kind, sender=sender, receiver=receiver,
                    body=clean(body) if self.trace == "full" else None, **extra)

    def finish(self, result):
        from .watch import page
        usage = result["usage"]
        self.tree.update(status=result["status"], elapsed_ms=self.ms, messages=self.count)
        self.append("end", status=result["status"], usage={k: usage[k] for k in (
            "agents", "subagents", "subdivisions", "repairs", "instruction_chars", "context_chars",
            "input_tokens", "cached_tokens", "uncached_input_tokens", "cache_write_tokens", "output_tokens",
            "reasoning_tokens", "nonreasoning_output_tokens", "repair_tokens", "total_tokens", "cost_usd") if k in usage})
        if self.output:
            atomic(self.output / "tree.json", encode(self.tree))
            raw = (self.private / "trace.jsonl").read_text(encoding="utf-8")
            atomic(self.private / "monitor.html", page(raw))
