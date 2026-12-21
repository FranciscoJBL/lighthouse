"""Target-specific regressions, reviewed methods and reusable certificates."""

import json
import re
from pathlib import Path

from .kernel import encode, require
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


def hex_id(value):
    return isinstance(value, str) and bool(re.fullmatch("[a-f0-9]{64}", value))


class Knowledge:
    """A run owns its index. Archive import always passes through certificate replay."""

    def __init__(self):
        self.certificates = {}
        self.imported_evidence = {}
        self.methods = {}
        self.negatives = {}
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

    def remember(self, n, source):
        from .tree import support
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
        return [case for case in self.negatives.values() if case["target"] == target]
