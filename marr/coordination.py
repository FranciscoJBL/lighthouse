"""Task-scoped proposals, target-specific regressions and reusable certificates."""

import json
import re
from pathlib import Path

from .kernel import contract, encode, require, verify
from .proof import digest


def fingerprint(value):
    return digest(encode(value).encode())


def target_id(node):
    # A replacement contract must still pass the target's old counterexamples.
    goal = {k: v for k, v in node["goal"].items() if k != "contract"}
    if "target" in node:
        return fingerprint([node["level"], goal, node["target"]])
    return fingerprint([node["level"], goal])


def obligation(node):
    return fingerprint([target_id(node), node["contract"]])


def support(node):
    """Immediate verified inputs and assumptions carried along their selected paths."""
    children = [c for c in [*node["children"], node.get("meta")] if c and c["status"] == "verified"]
    claims = list(node.get("assumptions", []))
    for child in children:
        claims.extend(support(child)["assumptions"])
    return {"dependencies": [c["id"] for c in children],
            "assumptions": list({encode(c): c for c in claims}.values())}


def hex_id(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


class Knowledge:
    """A run owns its index. Archive import always passes through certificate replay."""

    def __init__(self):
        self.certificates = {}
        self.imported_evidence = {}
        self.methods = {}
        self.negatives = {}
        self.active_targets = set()
        self.disputed = set()
        self.imports = []

    def load(self, archives, regressions, disputes, methods=()):
        from .replay import checked_findings
        from .tree import entries
        witnesses, rules = list(map(Path, archives)), list(map(Path, methods))
        for path in dict.fromkeys(witnesses + rules):
            record, inventory = checked_findings(path)
            source = fingerprint(record)
            self.imports.append(source)
            if record["version"] == 5:
                if path in witnesses:
                    require(inventory["witnesses"], "Archive has no replayable witnesses")
                    for row in inventory["witnesses"]:
                        n = record["problems"][row["node"]]
                        link = {**row, "run": source}
                        key = obligation(n)
                        if key not in self.certificates:
                            blobs = {ref: (path / "knowledge" / ref).read_bytes() for ref in n["references"]}
                            require(all(digest(raw) == ref for ref, raw in blobs.items()), "Changed evidence")
                            self.imported_evidence[key] = (n["candidate"], blobs)
                            self.certificates[key] = (link, n["answer"])
                if path in rules:
                    require(inventory["methods"], "No calibrated methods")
                    for row in inventory["methods"]:
                        target = row["target"]
                        n = record["problems"][row["node"]]
                        self.methods.setdefault(target_id(target), ({**row, "run": source}, n["answer"]))
                continue
            nodes = {n["id"]: n for _, _, n, _ in entries(record["root"])}
            if path in witnesses:
                require(inventory["witnesses"], "Archive has no replayable witnesses")
                for row in inventory["witnesses"]:
                    self.remember(nodes[row["node"]], source)
            if path in rules:
                eligible = [m for m in inventory["methods"] if m["rejected_example"]]
                require(eligible, "No reviewed method with a demonstrated rejection")
                for row in eligible:
                    n = nodes[row["node"]]
                    link = {"run": source, "node": n["id"], "obligation": obligation(n),
                            "assumptions": row["assumptions"], "dependencies": row["dependencies"]}
                    self.methods.setdefault(target_id(n), (link, n["contract"]))
        for path in regressions:
            rows = json.loads(Path(path).read_text(encoding="utf-8"))
            require(type(rows) is list, "Expected a regression list")
            for case in rows:
                require(type(case) is dict and set(case) == {"target", "id", "answer", "reason", "node"}
                        and hex_id(case["target"]) and type(case["reason"]) is str
                        and 0 < len(case["reason"].strip()) <= 12000
                        and type(case["node"]) is str and len(encode(case)) <= 600000
                        and case["id"] == fingerprint([case["target"], case["answer"]]),
                        "Invalid regression record")
                self.negatives[case["id"]] = case
        self.disputed = set(disputes)
        require(self.disputed <= self.negatives.keys(), "Dispute must identify an imported regression")

    def remember(self, n, source="current"):
        if n["status"] != "verified":
            return
        key = obligation(n)
        origin = {"obligation": key, "run": source, "node": n["id"],
                  "proof": n["attempts"][-1]["sha256"], **support(n)}
        self.certificates.setdefault(key, (origin, n["answer"]))

    def record(self, node, answer, reason):
        target = target_id(node)
        ident = fingerprint([target, answer])
        self.negatives[ident] = {"target": target, "id": ident, "answer": answer,
                                 "reason": reason, "node": node["id"]}
        self.disputed.discard(ident)
        return ident

    def cases(self, node):
        target = target_id(node)
        self.active_targets.add(target)
        return [case for case in self.negatives.values() if case["target"] == target]

    def export(self):
        return [c for c in self.negatives.values() if c["target"] in self.active_targets]


def check_link(node, attempt, sources, imports):
    link = attempt["reuse"]
    require(link["obligation"] == obligation(node) and link["proof"] == attempt["sha256"],
            "Reuse does not match the current obligation or proof")
    if link["run"] == "current":
        producer = sources.get(link["node"])
        require(producer is not None and producer is not node and producer["status"] == "verified"
                and obligation(producer) == obligation(node)
                and producer["attempts"][-1]["sha256"] == link["proof"]
                and "reuse" not in producer["attempts"][-1], "Invalid local proof producer")
    else:
        require(hex_id(link["run"]) and link["run"] in imports, "Unknown source archive")


def claims(node):
    """A trial result, a test of a proposition and a literature judgment have different scopes."""
    outcome = node["status"]
    if outcome == "verified" and node.get("origin") != "input":
        outcome = "conditional"
    result = {"solution": outcome, "assumptions": node.get("assumptions", []),
              "literature": [{"claim": e["claim"], "confidence": e["confidence"]}
                             for e in node.get("evidence", [])]}
    if "hypothesis" in node:
        state = "untested"
        if "check" in node and "answer" in node:
            spec = {"kind": "python", "format": "Test on this witness", "predicate": node["check"]}
            verdict = verify({"level": 0, "contract": spec, "data": node["goal"]["data"],
                              "answer": node["answer"]})
            state = ("test_passed" if verdict["accepted"] else
                     "test_failed" if verdict["reason"].startswith("Failed clause:") else "inconclusive")
        result["hypothesis"] = state
    return result


def hypothesis_check(proposal, node):
    if "check" in proposal:
        require(node["level"] == 0, "Witness checks apply only at level zero")
        contract({"kind": "python", "format": "Test on this witness", "predicate": proposal["check"]}, 0)
        node["check"] = proposal["check"]


class Alternatives:
    """Compete for an existing repair slot. No extra trials, votes or calls."""

    def __init__(self):
        self.queues = {}
        self.seen = set()

    @staticmethod
    def validate(idea):
        require(type(idea) is dict and set(idea) == {"strategy", "test"}
                and all(type(v) is str and 0 < len(v.strip()) <= 1024 for v in idea.values()),
                "An alternative needs a strategy and a distinguishing test")

    def offer(self, task, node, agent, idea):
        self.validate(idea)
        key = (task, " ".join(idea["strategy"].casefold().split()))
        if key in self.seen:
            return None
        self.seen.add(key)
        row = dict(idea, sender=agent, trial=node["id"])
        node.setdefault("alternatives", []).append(row)
        self.queues.setdefault(task, []).append(row)
        return row

    def take(self, task):
        queue = self.queues.get(task)
        return queue.pop(0) if queue else None
