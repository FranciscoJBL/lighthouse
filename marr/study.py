"""Execute explicitly selected, trusted research code in separate interpreter processes."""

import json
from pathlib import Path
import subprocess
import sys

from .examples import hypothesis_program
from .kernel import encode, require
from .proof import digest


WITNESS_ROLES = ("adversary", "builder", "reviewer")


class Programs:
    offline = True
    roles = ("hypothesizer", *WITNESS_ROLES)

    def __init__(self, directory, mode="research"):
        require(mode == "research", "Only research studies are supported")
        self.directory = Path(directory).resolve(strict=True)
        self.scripts = {r: self.directory / (r + ".py") for r in WITNESS_ROLES}
        self.scripts["hypothesizer"] = hypothesis_program(self.directory)
        self.fingerprints = {r: digest(p.read_bytes()) for r, p in self.scripts.items()}
        require(len(set(self.fingerprints.values())) == len(self.roles),
                "Supply different programs for hypothesis, challenge, construction and review")

    def settings(self):
        return {"backend": "custom", "models": [p.name for p in self.scripts.values()] + ["unused"],
                "roles": {**{r: p.name for r, p in self.scripts.items()},
                          "director": "unused", "planner": "unused"},
                "limits": {"max_tokens": 0, "max_subagents": 48, "max_retries": 1,
                           "max_meta_depth": 0, "max_depth": 0, "max_subdivisions": 0}}

    @staticmethod
    def arguments(role, ctx):
        arg = {"data": ctx["goal"]["data"]}
        if ctx.get("phase") == "evidence":
            return {"phase": "evidence", "goal": ctx["goal"], "evidence": ctx["evidence"]}
        if "web" in ctx:
            arg["web"] = ctx["web"]
        if role == "hypothesizer":
            arg.update(goal=ctx["goal"], failures=ctx["failures"], number=ctx["number"])
        elif role == "reviewer":
            # Blind to the upstream explanation, verdict, accusations and predicate.
            arg["answer"] = ctx["answer"]
        else:
            arg["contract"] = ctx["contract"]
        if "hypothesis" in ctx and role != "reviewer":
            arg.update(hypothesis=ctx["hypothesis"], test=ctx["test"])
        if role == "builder":
            arg["previous"] = ctx["previous"]
        if role in ("builder", "hypothesizer") and "strategy" in ctx:
            arg["strategy"] = ctx["strategy"]
        if role == "hypothesizer" and "tree" in ctx:
            arg["tree"] = ctx["tree"]
        if role != "reviewer" and "inbox" in ctx:
            arg["inbox"] = ctx["inbox"]
        return arg

    def ask(self, role, model, ctx):
        program = self.scripts[role]
        require(digest(program.read_bytes()) == self.fingerprints[role], "Study program changed during execution")
        arg = self.arguments(role, ctx)
        try:
            proc = subprocess.run([sys.executable, "-I", "-B", str(program)],
                                  input=encode(arg).encode(), cwd=self.directory,
                                  capture_output=True, timeout=90)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"{role} exceeded 90 seconds") from exc
        if proc.returncode:
            raise RuntimeError(f"{role} failed: {proc.stderr.decode('utf-8', 'replace')[-400:]}")
        reply = json.loads(proc.stdout)
        if role == "adversary":
            require(type(reply) is dict and reply.get("probes"), "An audit needs at least one concrete challenge")
        return reply

class Researchers(Programs):
    """Local v1 programs receive the same problem and verification contexts as model roles."""

    roles = ("researcher", "verifier")

    def __init__(self, directory):
        self.directory = Path(directory).resolve(strict=True)
        self.scripts = {role: self.directory / (role + ".py") for role in self.roles}
        self.fingerprints = {k: digest(p.read_bytes()) for k, p in self.scripts.items()}
        require(len(set(self.fingerprints.values())) == 2, "Use distinct researcher and verifier programs")

    def settings(self):
        names = {k: p.name for k, p in self.scripts.items()}
        return {"roles": names, "models": list(names.values()), "limits": {"max_tokens": 0}}

    @staticmethod
    def arguments(role, ctx):
        return ctx


class Census(Researchers):
    """Use the published construction and exhaustive enumeration in two isolated processes."""

    def __init__(self, directory):
        self.directory = Path(directory).resolve(strict=True)
        self.scripts = {"researcher": self.directory / "builder.py", "verifier": self.directory / "reviewer.py"}
        self.fingerprints = {k: digest(p.read_bytes()) for k, p in self.scripts.items()}

    @staticmethod
    def arguments(role, ctx):
        inputs = {"data": ctx["goal"]["data"]}
        if role == "verifier":
            inputs["answer"] = ctx["candidate"]["answer"]
        return inputs

    def ask(self, role, model, ctx):
        result = super().ask(role, model, ctx)
        if role == "researcher":
            result["hypothesis"] = "Exactly one pair of regions reaches half of the national population."
            result["test"] = "Count all qualifying pairs by independent enumeration."
            result["check"] = "answer['qualifying_pairs'] == 1"
        return result
