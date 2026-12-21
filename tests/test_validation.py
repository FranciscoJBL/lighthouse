"""Exercise method discovery and partial replay on the published Santiago Metro data."""

import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from marr.chat import instructions
from marr.config import Exhausted, config
from marr.engine import Research
from marr.kernel import Invalid
from marr.meter import Ledger
from marr.plans import tokens
from marr.proof import Compiler, Verifier
from marr.replay import checked_findings, replay
from tests.test_proportional import CalibratedCover, CoverResearch, SOURCE, TARGET


class ArchiveTests(unittest.TestCase):
    def investigate(self, goal, agent, *, reuse=(), methods=(), **limits):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name) / "run"
        run = Research({"limits": {"max_tokens": 0, "max_depth": 1, **limits}}, output=folder,
                       agents=agent, reuse=reuse, reuse_methods=methods)
        result = asyncio.run(run.run(goal))
        self.assertEqual(result["usage"]["api_calls"], 0)
        self.assertNotEqual(result["status"], "error", result["root"]["reason"])
        return result, folder

    def test_method_survives_missing_proof_review(self):
        partial, folder = self.investigate(TARGET, CoverResearch("projection"), max_subagents=6)
        self.assertEqual(partial["status"], "exhausted")
        self.assertIn("unverified_candidate", partial["root"])
        with self.assertRaises(Invalid):
            replay(TARGET, folder)
        output = subprocess.check_output([sys.executable, "-m", "marr", "findings", str(folder)])
        index = json.loads(output)
        self.assertEqual((index["root_status"], index["witnesses"]), ("exhausted", []))
        method, = index["methods"]
        self.assertTrue(method["rejected_example"])
        self.assertEqual(method["status"], "reviewed")
        with self.assertRaisesRegex(Invalid, "no replayable witnesses"):
            Research(agents=CoverResearch(), reuse=[folder])
        result, path = self.investigate(TARGET, CoverResearch(), methods=[folder])
        self.assertEqual(replay(TARGET, path)["status"], "conditional")
        self.assertEqual(result["root"]["origin"], "reuse_method")
        self.assertEqual(result["root"]["method_source"]["node"], method["node"])
        self.assertEqual((result["usage"]["reused_methods"], result["usage"]["reused"]), (1, 0))
        self.assertEqual([e["role"] for e in result["events"] if e["phase"] == "agent"],
                         ["hypothesizer", "adversary", "reviewer", "reviewer"])
        other = dict(TARGET, success=TARGET["success"] + " Use the same line ordering.")
        changed, _ = self.investigate(other, CoverResearch(), methods=[folder])
        self.assertEqual(changed["usage"]["reused_methods"], 0)
        pinned = dict(TARGET, contract=SOURCE["contract"])
        fixed, _ = self.investigate(pinned, CoverResearch(), methods=[folder])
        self.assertEqual(fixed["root"]["origin"], "input")
        for event in partial["events"]:
            if event.get("stage") == "contract":
                event["accepted"] = False
        (folder / "report.json").write_text(json.dumps(partial))
        with self.assertRaisesRegex(Invalid, "independent method review"):
            checked_findings(folder)

    def test_rejected_parent_retains_only_checked_subcases(self):
        weak = dict(SOURCE, contract=dict(SOURCE["contract"], predicate="islist(answer)"))
        result, folder = self.investigate(weak, CoverResearch("matrix"))
        self.assertEqual(result["status"], "unverifiable")
        _, index = checked_findings(folder)
        children = result["root"]["children"]
        self.assertEqual([row["node"] for row in index["witnesses"]], [c["id"] for c in children])
        self.assertEqual(len(children), 2)
        followup, path = self.investigate(TARGET, CoverResearch(), reuse=[folder])
        self.assertEqual(followup["usage"]["reused"], 1)
        self.assertEqual(followup["root"]["reuse"]["node"], children[0]["id"])
        self.assertEqual(replay(TARGET, path)["status"], "conditional")
        proof = folder / children[0]["attempts"][-1]["file"]
        proof.write_bytes(proof.read_bytes() + b"\n")
        with self.assertRaisesRegex(Invalid, "changed proof"):
            Research(agents=CoverResearch(), reuse=[folder])

    def test_calibration_is_a_separate_dependency_of_the_method(self):
        result, folder = self.investigate(TARGET, CalibratedCover(), max_retries=0, max_subagents=14)
        self.assertEqual(result["root"]["origin"], "meta")
        self.assertEqual(result["status"], "conditional")
        budget = next(e for e in result["events"] if e["phase"] == "budget")
        self.assertEqual((budget["finish"], budget["per_child"]), (1, 9))
        self.assertEqual(replay(TARGET, folder)["status"], "conditional")
        _, index = checked_findings(folder)
        recovered = index["methods"][0]
        self.assertEqual(recovered["dependencies"], [recovered["calibration"]])
        self.assertEqual(recovered["calibration"], result["root"]["meta"]["id"])
        self.assertTrue(recovered["rejected_example"])
        (folder / "findings.json").write_text("{}")
        with self.assertRaisesRegex(Invalid, "altered findings"):
            checked_findings(folder)


class PathTests(unittest.TestCase):
    def setUp(self):
        # A vertex is a Metro line. Each interchange permits a transfer in either direction.
        lines = SOURCE["data"]["lines"]
        edges = [[a, b, 1] for u, v in SOURCE["data"]["edges"] for a, b in ((u, v), (v, u))]
        start, end = lines.index("4A"), lines.index("1")
        routes, queue = {start: [start]}, [start]
        for u in queue:
            for a, b, _ in edges:
                if a == u and b not in routes:
                    routes[b] = routes[u] + [b]
                    queue.append(b)
        self.data = dict(vertices=len(lines), edges=edges, starts=[start], ends=[end])
        self.answer = dict(distance=len(routes[end]) - 1, path=routes[end],
                           potential=[len(routes[i]) - 1 for i in range(len(lines))])
        self.method = dict(kind="shortest_path", format="Fewest line transfers with lower bound")
        self.bad = dict(self.answer, potential=[0] * len(lines))

    def check(self, answer, *, spec=None, data=None, level=0):
        proof = dict(level=level, contract=spec or self.method, data=data or self.data, answer=answer)
        code = Compiler().build(proof)
        return Verifier().check(proof, code)

    def test_direct_path_replays_without_an_extra_phase(self):
        # Review the breadth-first result with independent all-pairs distance relaxation.
        class Transfers:
            offline = True

            def ask(_, role, model, ctx):
                data = ctx["goal"]["data"]
                start, end = data["starts"][0], data["ends"][0]
                if role == "hypothesizer":
                    return {"hypothesis": "The lines connect in two transfers.",
                            "test": "Compute the minimum on the published interchange graph.",
                            "answer": self.answer, "evidence": "Breadth-first layers give the potentials."}
                if role == "adversary":
                    if any((u, v) == (start, end) for u, v, _ in data["edges"]):
                        return {"probes": []}
                    shortcut = dict(distance=1, path=[start, end], potential=[int(i == end)
                                    for i in range(data["vertices"])])
                    return {"probes": [{"answer": shortcut, "reason": "No direct interchange exists."}]}
                if role != "reviewer":
                    raise AssertionError(role)
                vertices = range(data["vertices"])
                costs = [[0 if i == j else float("inf") for j in vertices] for i in vertices]
                for i, j, w in data["edges"]:
                    costs[i][j] = min(costs[i][j], w)
                for k in vertices:
                    for i in vertices:
                        for j in vertices:
                            costs[i][j] = min(costs[i][j], costs[i][k] + costs[k][j])
                return {"accept": ctx["answer"]["distance"] == costs[start][end],
                        "reason": f"Floyd-Warshall gives a distance of {costs[start][end]}."}

        goal = dict(problem="How many transfers from line 4A to line 1?",
                    success="Exhibit a shortest route on the supplied graph.", data=self.data, contract=self.method)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "route"
            engine = Research({"limits": {"max_subagents": 3, "max_tokens": 0}}, agents=Transfers(), output=path)
            result = asyncio.run(engine.run(goal))
            self.assertEqual(result["status"], "verified", result["root"]["reason"])
            self.assertEqual(result["usage"]["subagents"], 3)
            self.assertEqual(replay(goal, path)["answer"], self.answer)
            self.assertEqual(result["findings"]["methods"], [])

    def test_both_bounds_are_required(self):
        self.assertTrue(self.check(self.answer)[0])
        self.assertFalse(self.check(self.bad)[0])
        self.assertFalse(self.check(dict(self.answer, path=self.answer["path"][1:]))[0])
        # Adding a faster parallel connection invalidates the old lower bound.
        u, v = self.answer["path"][:2]
        faster = dict(self.data, edges=self.data["edges"] + [[u, v, 0]])
        self.assertFalse(self.check(self.answer, data=faster)[0])
        self.assertFalse(self.check(self.answer, data=dict(self.data, ends=[u, *self.data["ends"]]))[0])
        with self.assertRaises(Invalid):
            self.check(self.answer, spec=dict(self.method, command="python"))
        with self.assertRaisesRegex(Invalid, "Unknown validation method"):
            self.check(self.answer, spec=dict(self.method, kind="./validator.py"))
        self.assertIn("potential", instructions("builder", {"contract": self.method}))
        self.assertNotIn("potential", instructions("builder", {"contract": SOURCE["contract"]}))

    def test_calibration_and_nested_calibration(self):
        cases = [dict(data=self.data, answer=a, expected=b) for a, b in ((self.answer, True), (self.bad, False))]
        calibration = dict(kind="calibration", format="Transfer certificate", cases=cases)
        self.assertTrue(self.check(self.method, spec=calibration, level=1)[0])
        nested = dict(calibration, cases=[dict(data=self.data, answer=self.method, expected=True),
                                          dict(data=self.data, answer=dict(kind="python", format="Any route",
                                                                          predicate="islist(answer['path'])"), expected=False)])
        self.assertTrue(self.check(calibration, spec=nested, level=2)[0])
        cases[-1]["data"] = dict(self.data, vertices=0)
        ok, reason = self.check(self.method, spec=calibration, level=1)
        self.assertFalse(ok)
        self.assertIn("Invalid vertex count", reason)


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.run_state = Research(json.loads((Path(__file__).resolve().parents[1] / "config/chat.json").read_text()))
        self.node = dict(id="R.H1", level=0, goal=TARGET, obstacle="Cover requires a lower bound",
                         hypothesis="Incidence suffices", test="Check coverage", children=[],
                         unverified_candidate=dict(answer=[], explanation="Check coverage"))

    def test_only_outstanding_work_reduces_capacity(self):
        run, node = self.run_state, self.node
        ready = run.capacity(run.scope, node, meta=True)
        self.assertEqual(ready["finish"], 1)
        node["unverified_candidate"]["explanation"] += TARGET["success"]
        large = run.capacity(run.scope, node, meta=True)
        self.assertGreater(large["parent_tokens"], ready["parent_tokens"])
        run.ledger.limit = large["parent_tokens"] + large["opening_tokens"] - 1
        self.assertEqual(run.capacity(run.scope, node, meta=True)["affordable"], 0)
        run.ledger.limit += 1
        self.assertEqual(run.capacity(run.scope, node, meta=True)["affordable"], 1)
        run.monitor.pending[node["id"]] = {"builder": ["Update the argument"]}
        self.assertGreater(run.capacity(run.scope, node, meta=True)["finish"], 1)
        run.monitor.pending.clear()
        node["requires_synthesis"] = True
        self.assertGreater(run.capacity(run.scope, node, meta=True)["finish"], 1)

    def test_group_must_fit_before_launch(self):
        run, node = self.run_state, self.node
        run.started = time.monotonic()
        run.monitor.start()
        run.emit(node, "start", TARGET["problem"], level=0, task="R", parent=None, trial=1, why=None)
        cap = run.capacity(run.scope, node)
        run.ledger.limit = cap["parent_tokens"] + 2 * cap["opening_tokens"]
        self.assertEqual(run.capacity(run.scope, node)["affordable"], 2)
        tasks = [(TARGET, TARGET["success"], {})] * 2
        with self.assertRaises(Exhausted):
            with run.delegation(node, run.scope, [run.scope.descend(False, {}) for _ in tasks], tasks=tasks):
                self.fail("Insufficient capacity for the actual child inputs")
        self.assertEqual(run.monitor.nodes[node["id"]]["budget"]["affordable"], 0)
        self.assertEqual((run.ledger.held, run.scope.held, run.ledger.calls), (0, 0, []))

    def test_one_sibling_cannot_spend_another_opening(self):
        run = self.run_state
        ledger = run.ledger
        body = run.agents.prepare("hypothesizer", "local-model", dict(goal=TARGET))
        amount = sum(ledger.envelope(body))
        a, b = [run.scope.descend(False, {}) for _ in range(2)]
        ledger.limit = amount * 3
        with ledger.protect(amount, {a: amount, b: amount}):
            ticket = ledger.reserve(body, a)
            with self.assertRaises(Exhausted):
                ledger.reserve(body, a)
            self.assertEqual(ledger.available(b), amount)
            ledger.settle(ticket, "local-model", "hypothesizer", {"prompt_tokens": 17, "completion_tokens": 4})
            self.assertLess(ledger.available(a), amount)
        self.assertEqual((ledger.held, ledger.reserved, ledger.openings), (0, 0, {}))

    def test_breakdowns_never_inflate_the_total(self):
        ledger = Ledger(config({"backend": "plan", "models": ["codex"], "plan_budget": {"percent": 1}}))

        def record(provider, **metrics):
            ticket = ledger.reserve({"max_completion_tokens": 100})
            return ledger.settle(ticket, provider, "builder", tokens(metrics, provider))

        first = record("codex", input_tokens=24763, output_tokens=122, cached_input_tokens=24448,
                       reasoning_output_tokens=84, cache_write_input_tokens=110)
        self.assertEqual(first["uncached_input_tokens"], 315)
        self.assertEqual(first["nonreasoning_output_tokens"], 38)
        self.assertEqual(ledger.spent, 24885)
        record("claude", input_tokens=17, output_tokens=4, cache_read_input_tokens=5, cache_creation_input_tokens=8)
        usage = ledger.summary()
        self.assertEqual((usage["input_tokens"], usage["cache_write_tokens"], usage["total_tokens"]), (24793, 118, 24919))
        self.assertIsNone(usage["reasoning_tokens"])
        self.assertIsNone(usage["nonreasoning_output_tokens"])
        record("codex", input_tokens=17, output_tokens=4, reasoning_output_tokens=5)
        self.assertTrue(ledger.blocked)
        self.assertIsNone(ledger.summary()["total_tokens"])
        self.assertEqual(ledger.summary()["known_tokens"], 24919)
