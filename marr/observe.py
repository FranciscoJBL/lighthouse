"""Run-local task state and a journal of explicit protocol traffic. No provider envelopes."""

import json
import os
import re
from datetime import datetime, timezone
from itertools import chain

from .kernel import encode, require

PRIVATE = ".marr"
LEGACY_PRIVATE = ".lighthouse"
PRIVATE_DIRS = frozenset((PRIVATE, LEGACY_PRIVATE))
SENSITIVE = re.compile(r"(?:^|[_-])(?:authorization|cookie|secret|password|access_token|refresh_token|api_?key|private_key|token)$", re.I)
HIDDEN = {"reasoning", "reasoning_content", "chain_of_thought", "thinking", "analysis_trace"}
ROUTES = {"hypothesizer": {"director", "planner", "builder"},
          "director": {"planner", "builder"}, "planner": {"builder"}}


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
        self.pending = {}
        self.origins = {}
        self.owners = {}
        self.tasks = {}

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

    def event(self, n, event):
        self.ms = event["ms"]
        key, phase = n["id"], event["phase"]
        if phase == "start":
            parent = event["parent"]
            depth = 0 if parent is None else self.nodes[parent]["depth"] + 1
            base = self.tasks[key] = event["task"]
            kind = "formalization" if n["level"] else "task"
            task = {"id": base, "parent": parent, "depth": depth, "kind": kind,
                    "problem": clean(n["goal"]["problem"]), "success": clean(n["goal"]["success"]),
                    "status": "running", "phase": "start", "started": self.ms}
            if event.get("why"):
                task["why"] = clean(event["why"])
            if base in self.nodes:
                task["started"] = self.nodes[base]["started"]
                if "known_solution" in self.nodes[base]:
                    task["status"] = "known"
            if key != base:
                self.publish(task, {"id": key, "kind": "hypothesis", "parent": base,
                                    "status": "running", "started": self.ms, "depth": depth,
                                    "phase": "start", "number": event["trial"]})
            else:
                self.publish(task)
            return
        base = self.tasks[key]
        update = {"id": key, "phase": phase}
        if phase == "usage":
            fields = ("agent", "provider", "decision", "plan_points", "repair", "measured", "reserved",
                      "instruction_chars", "context_chars", "input_tokens", "cached_tokens", "uncached_input_tokens",
                      "cache_write_tokens", "output_tokens", "reasoning_tokens", "nonreasoning_output_tokens", "total_tokens")
            row = {k: event[k] for k in fields if k in event}
            section = "subscription" if "provider" in event else "api"
            for ident in dict.fromkeys((key, base)):
                history = self.nodes[ident].get(section, [])
                self.publish({"id": ident, section: [*history, row]})
            return
        if phase == "validation":
            self.publish({**update, "validation": clean(n["validation"])})
            return
        if phase == "evidence":
            evidence = clean(n["evidence"][-1])
            update["evidence"] = evidence
            task = {**update, "id": base}
            if evidence["confidence"] == "high":
                task.update(status="known", known_solution=evidence)
            if key == base:
                self.publish(task)
            else:
                self.publish(update, task)
            return
        if phase in ("strategy", "alternative", "budget", "regression", "overturned", "reuse", "reuse_method"):
            fields = ("case", "passed", "branches", "finish", "per_child", "affordable", "parent_tokens",
                      "opening_tokens", "group_opening_tokens")
            detail = event.get("proposal") or event.get("source") or {k: event[k] for k in fields if k in event}
            update[phase] = clean(detail)
            self.publish(update)
            return
        if phase == "hypothesis":
            update.update(hypothesis=clean(n["hypothesis"]), test=clean(n["test"]))
        elif phase == "finish":
            state = n.get("claims", {}).get("solution", n["status"])
            update.update(status=state, finished=self.ms, reason=clean(n["reason"]),
                          attempts=len(n["attempts"]), origin=n.get("origin"),
                          files=[a["name"] for a in n["artifacts"]])
            if "answer" in n:
                update.update(explanation=clean(n["explanation"]), answer=clean(n["answer"]))
            for field in ("claims", "check", "reuse", "validation", "method_source", "strategies", "alternatives",
                          "stop_kind", "unverified_candidate", "repairs", "hypothesis_timing", "protocol_errors", "exploration"):
                if field in n:
                    update[field] = clean(n[field])
            task = {**update, "id": base}
            if state in ("conditional", "verified") and "known_solution" in self.nodes[base]:
                task.update(status="known", outcome=state)
            if key != base and "hypothesis" in n.get("claims", {}):
                update.update(status=n["claims"]["hypothesis"], outcome=state)
            if key == base:
                self.publish(task)
            elif event["retry"]:
                self.publish(update)
            else:
                self.publish(update, {**task, "selected": key})
            self.pending.pop(key, None)
            return
        elif phase == "agent":
            self.owners[event["agent"]] = event["agent_id"]
            update["phase"] = event["role"]
        elif phase == "combined":
            self.origins[key][event["role"]] = event["agent"]
            update["phase"] = event["role"]
        elif phase in ("reject", "obstacle", "counterexample", "protocol", "candidate"):
            update["diagnostic"] = clean(event["message"])
        elif phase not in ("plan", "contract", "compile", "verify", "review", "reconsider"):
            return
        self.publish(update)

    def context(self, key):
        """A bounded view of recent work. Never send transcripts or unbounded artifacts."""
        rows = []
        # Reserve the current row even when a large concurrent branch just ran.
        size = len(encode({"current": key, "nodes": [], "omitted": len(self.nodes)}))
        others = (n for n in reversed(self.nodes.values()) if n["id"] != key)
        for n in chain((self.nodes[key],), others):
            row = {k: v[:180] if isinstance(v, str) else v for k, v in n.items()
                   if k in ("id", "parent", "kind", "status", "depth", "problem", "hypothesis",
                            "reason", "test", "diagnostic", "selected", "outcome")}
            if "reuse" in n:
                row["reused_from"] = n["reuse"]["node"]
            if "known_solution" in n:
                row["known_solution"] = n["known_solution"]["claim"][:180]
            length = len(encode(row)) + 1
            if size + length > 8192:
                break
            rows.append(row)
            size += length
        return {"current": key, "nodes": list(reversed(rows)), "omitted": len(self.nodes) - len(rows)}

    def message(self, node, kind, sender, receiver, body, **extra):
        self.count += 1
        if extra.get("call") in self.owners:
            extra["agent_id"] = self.owners[extra["call"]]
        self.append("message", number=self.count, node=node, depth=self.nodes[node]["depth"],
                    kind=kind, sender=sender, receiver=receiver,
                    body=clean(body) if self.trace == "full" else None, **extra)

    def prepare(self, node, role, context, *, include_tree=True):
        if include_tree and role == "hypothesizer":
            context["tree"] = self.context(node)
        inbox = self.pending.get(node, {}).get(role)
        if inbox:
            context["inbox"] = inbox

    def request(self, n, agent, role, body, phase):
        """Record transfers only when their recipient is actually invoked."""
        key = n["id"]
        self.message(key, "request", "orchestrator", agent, body, phase=phase, call=agent)
        for note in self.pending.get(key, {}).pop(role, []):
            self.message(key, "note", note["from"], agent, note["text"], phase=phase, call=agent)
        owners = self.origins.get(key, {})
        if "strategy" in body:
            idea = body["strategy"]
            self.message(key, "handoff", idea["sender"], agent, idea, phase=phase, call=agent,
                         source_node=idea["trial"])

        def deliver(sender, fields, source=key):
            values = {name: body[name] for name in fields if name in body}
            if sender and values:
                self.message(key, "handoff", sender, agent, values, phase=phase, call=agent,
                             source_node=source)

        deliver(owners.get("hypothesizer"), ("hypothesis", "test"))
        if "parent" in body:
            source = body["parent"]["id"]
            deliver(self.origins[source].get("hypothesizer"), ("parent",), source)
        if "candidate" in body:
            deliver(owners.get("builder"), ("candidate",))
        if n.get("origin") == "meta":
            source = n["meta"]["id"]
            deliver(self.origins[source].get("builder", "certificate"), ("contract",), source)
        elif n.get("target_check"):
            deliver(owners.get("builder"), ("contract",))
        elif n.get("origin") != "input":
            deliver(owners.get("director"), ("contract",))
        if role == "reviewer" and phase == "proof":
            source = n["attempts"][-1].get("reuse") if n.get("attempts") else None
            deliver("certificate" if source else owners.get("builder"), ("answer", "explanation"))
        elif role == "reviewer" and phase == "challenge":
            deliver(owners.get("adversary"), ("answer",))
        if (role == "builder" and (body.get("previous") or {}).get("stage") == "review"
                and owners.get("reviewer")):
            previous = body["previous"]
            self.message(key, "handoff", owners["reviewer"], agent, {"reason": previous["reason"]},
                         phase=phase, call=agent)
        if role == "builder" and body.get("children"):
            for child, result in zip(n["children"], body["children"]):
                sender = "certificate" if "reuse" in child else self.origins[child["id"]]["builder"]
                self.message(key, "handoff", sender, agent, result, phase=phase, call=agent,
                             source_node=child["id"])

    def response(self, n, agent, role, reply, phase):
        key = n["id"]
        notes = reply.get("messages", [])
        require(type(notes) is list and len(notes) <= 4, "Invalid outgoing messages")
        validated = []
        for item in notes:
            require(type(item) is dict and set(item) == {"to", "text"}
                    and type(item["to"]) is str and item["to"] in ROUTES.get(role, set())
                    and type(item["text"]) is str and 0 < len(item["text"].strip()) <= 1024,
                    "Invalid message or protected role")
            validated.append((item["to"], {"from": agent, "text": item["text"]}))
        for to, _ in validated:
            available = 16 - len(self.pending.get(key, {}).get(to, []))
            require(sum(dest == to for dest, _ in validated) <= available, "Task inbox full")
        self.origins.setdefault(key, {})[role] = agent
        self.message(key, "reply", agent, "orchestrator", reply, phase=phase, call=agent)
        reply.pop("messages", None)
        for to, note in validated:
            inbox = self.pending.setdefault(key, {}).setdefault(to, [])
            inbox.append(note)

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
