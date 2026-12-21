"""Run one frozen engine in a fresh interpreter. Invoked by run.py."""

import asyncio
from contextlib import nullcontext
import json
from pathlib import Path
import sys

engine, inputs, destination, suite = sys.argv[1:]
sys.path[:0] = [engine, str(Path(__file__).resolve().parent)]

from importlib.util import find_spec
from marr import __version__

# This historical evaluation exercises the original role protocol across releases.
if find_spec("marr.legacy"):
    from marr.legacy import Research
else:
    from marr.engine import Research
from marr.replay import replay
from marr.study import Programs
from marr.tree import check_tree, entries
from metro import Metro, project
from analysis import BUDGETS, MASKS

OUT = Path(destination)
PROBLEMS = Path(inputs)
CANDIDATE = __version__ == "0.6.0"


class WithoutHolds(Research):
    """Local B ablation. Preserve the hard call cap. The fixed planner ignores capacity hints."""

    def delegation(self, node, scope, branches, meta=False, before_rule=False, tasks=None):
        return nullcontext()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def measure(name, case, problem, agent, cap, policy, factors="", seeds=()):
    path = OUT / name
    if policy == "study":
        settings = agent.settings()
    else:
        settings = {"mode": "research", "limits": {"max_parallel": 1, "max_depth": 1,
                    "max_meta_depth": 0, "max_subdivisions": 2, "max_hypotheses": 1,
                    "max_retries": 1, "max_tokens": 0, "max_subagents": cap}}
    settings["limits"]["max_subagents"] = cap
    settings["trace"] = "metadata"
    kwargs = {}
    if "A" in factors:
        kwargs["regressions"] = [p / "regressions.json" for p in seeds]
    if "C" in factors:
        kwargs["reuse"] = seeds
    engine_class = WithoutHolds if policy == "matrix" and "B" not in factors else Research
    run = engine_class(settings, agents=agent, output=path, **kwargs)
    result = asyncio.run(run.run(problem))
    status, root, usage = result["status"], result["root"], result["usage"]
    if status == "error" or any(n["status"] == "error" or n["reason"].startswith("Invalid proposal")
                                for _, _, n, _ in entries(root)):
        raise RuntimeError(f"{name}: {root['reason']}")
    calls = usage["subagents"]
    events = result["events"]
    if (calls > cap or calls != sum(e["phase"] == "agent" for e in events)
            or usage["api_calls"] != 0 or usage["total_tokens"] != 0):
        raise RuntimeError(f"{name}: accounting mismatch")
    if policy in ("leaf", "direct") and usage["subdivisions"]:
        raise RuntimeError(f"{name}: one-solver control delegated")
    if (status == "verified" and "E" in factors
            and root["claims"]["hypothesis"] not in ("test_failed", "test_passed")):
        raise RuntimeError(f"{name}: missing prediction verdict")
    certificates = 0
    if status in ("verified", "conditional"):
        checked = replay(problem, path)
        certificates = len(checked["certificates"])
        if checked["status"] != status or not certificates:
            raise RuntimeError(f"{name}: invalid replay")
    else:
        check_tree(result, path)
    if policy == "seed" and (status != "conditional" or not result["regressions"]
                             or root["contract"] != agent.source["contract"]):
        raise RuntimeError(f"{name}: invalid warm-up")
    row = {"name": name, "case": case, "version": __version__, "policy": policy,
           "factors": factors, "cap": cap, "status": status, "calls": calls,
           "certificates": certificates, "tokens": usage["total_tokens"],
           "prediction": root.get("claims", {}).get("hypothesis", "unavailable"),
           "sizes": [len(r) for r in root["answer"]] if "answer" in root and policy != "study" else None}
    for phase in ("strategy", "regression", "reuse", "counterexample", "reject"):
        row[phase] = sum(e["phase"] == phase for e in events)
    row["proof_reviews"] = sum(e["phase"] == "review" and e["stage"] == "proof"
                               and e["accepted"] for e in events)
    # Replay also verifies failed attempts. Only the accepted answer of each node needs a positive review.
    if certificates and row["proof_reviews"] != sum(1 for _ in entries(root)):
        raise RuntimeError(f"{name}: missing proof review")
    print(json.dumps(row), flush=True)
    return path


def metro():
    case = "metro-interchanges"
    folder = PROBLEMS / case
    source = read(folder / "problem.json")
    programs = Programs(folder)
    seeds = []
    if CANDIDATE:
        for t in source["data"]["requirements"]:
            agent = Metro(programs, source, "", "seed")
            seeds.append(measure(f"seed-{t}", case, project(source, t), agent, min(BUDGETS), "seed"))
    for cap in BUDGETS:
        if CANDIDATE:
            arms = [("matrix", mask) for mask in MASKS]
            # Same planner as the matrix, with permission to choose a leaf using the capacity hint.
            arms.extend([("adaptive", "ABCDE"), ("direct", "BE"), ("leaf", "BE"), ("leaf", "BDE")])
        else:
            arms = [("previous", ""), ("direct", "")]
        for policy, mask in arms:
            name = f"v{__version__}-{cap}-{policy}-{mask or 'off'}"
            agent = Metro(programs, source, mask, policy)
            measure(name, case, source, agent, cap, policy, mask, seeds)


def studies():
    for case in ("census-coverage", "metro-interchanges", "chile-clock-hours"):
        folder = PROBLEMS / case
        for mask in (("", "C") if CANDIDATE else ("",)):
            name = f"v{__version__}-{case}-{mask or 'off'}"
            measure(name, case, read(folder / "problem.json"), Programs(folder), 10, "study",
                    mask, [folder / "results"])


metro()
if suite == "full":
    studies()
