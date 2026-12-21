"""Execute explicitly selected, trusted research code in separate interpreter processes."""

import json
from pathlib import Path
import subprocess
import sys

from .config import ROLES
from .kernel import encode, require
from .proof import digest


# Only these published problem + program pairs use the original stdin schema.
# Each canonical input digest maps to (builder/reviewer digest, archived hypothesis digest).
# The latter identifies historical manuscripts without shipping the retired programs.
PUBLISHED = {
    # census-coverage
    "c600e94782f470090c184d88bc3f41b3f85687f870566ef8bd8eaa8cd21aaf8e": (
        "9b3ce5dde36d7bff779cdc9929e8bc726000a1383f46913f9aeb86021d7738c4",
        "f57718f0669181aa673514433987167dd5a9622c87da3659bd12cfcfb3659634",
    ),
    # metro-interchanges
    "ffc8e14add6d6f34fd73a250d375e1f0e7ea5cb01b2c5640cfdd510f0feeef67": (
        "6a56c6041e299e83cfd266f6939e99207878f2f37033513e5023b5882878aff1",
        "39db29acb6ff5039ed07a707b2543b3f27557e43e6f19b863d6b74acbb2dfcab",
    ),
    # chile-clock-hours
    "aec18e2f6e199d6d9a3b9c03a47c6d4cb22e15be3a19292996566d77ded71c88": (
        "bf8e886a9ac9f6762761bb2357141c902c6bce0756867ddcaf5c10a031c76b19",
        "2e9d958e16cab7a53dc7195a7af1a23b2d7854b1140d297ca85a0dfcd059c4df",
    ),
}


def published_identity(directory):
    data = json.loads((directory / "problem.json").read_text(encoding="utf-8"))
    return PUBLISHED.get(digest(encode(data).encode()))


class Researchers:
    """Execute two separate trusted programs, using one protocol for all research."""

    offline = True

    def __init__(self, directory):
        self.directory = Path(directory).resolve(strict=True)
        self.scripts = {role: self.directory / (role + ".py") for role in ROLES}
        self.published = None
        if not any(path.exists() for path in self.scripts.values()):
            self.published = published_identity(self.directory)
            require(self.published, "Supply researcher.py and verifier.py for a new study")
            self.scripts = {"researcher": self.directory / "builder.py", "verifier": self.directory / "reviewer.py"}
        require(all(path.is_file() for path in self.scripts.values()), "Provide both researcher.py and verifier.py")
        self.fingerprints = {k: digest(p.read_bytes()) for k, p in self.scripts.items()}
        require(len(set(self.fingerprints.values())) == 2, "Use distinct researcher and verifier programs")
        if self.published:
            pair = "".join(self.fingerprints[role] for role in ROLES)
            require(digest(pair.encode()) == self.published[0], "Published program changed. Use the current study protocol.")

    def settings(self):
        names = {k: p.name for k, p in self.scripts.items()}
        return {"roles": names, "models": list(names.values()), "limits": {"max_tokens": 0}}

    def arguments(self, role, ctx):
        if not self.published:
            return ctx
        # The active protocol sends a pinned contract separately from the goal.
        source = {**ctx["goal"], "contract": ctx.get("contract")}
        require(PUBLISHED.get(digest(encode(source).encode())) == self.published,
                "Published programs can only check their original question")
        inputs = {"data": ctx["goal"]["data"]}
        if role == "verifier":
            inputs["answer"] = ctx["candidate"]["answer"]
        return inputs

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
        return json.loads(proc.stdout)


class Census(Researchers):
    """The optional pair-count prediction used by the offline demo."""

    def ask(self, role, model, ctx):
        result = super().ask(role, model, ctx)
        if role == "researcher":
            result["hypothesis"] = "Exactly one pair of regions reaches half of the national population."
            result["test"] = "Count all qualifying pairs by independent enumeration."
            result["check"] = "answer['qualifying_pairs'] == 1"
        return result
