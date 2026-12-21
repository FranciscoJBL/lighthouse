"""Validate direct and calibrated methods against real Santiago Metro data."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from marr.config import config
from marr.decisions import guidance
from marr.engine import Research
from marr.kernel import Invalid
from marr.meter import Ledger
from marr.plans import tokens
from marr.proof import Compiler, Verifier
from marr.replay import replay

SOURCE = json.loads((Path(__file__).resolve().parents[1] / "problems/metro-interchanges/problem.json").read_text())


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
                if role == "researcher":
                    return {"hypothesis": "The lines connect in two transfers.",
                            "test": "Compute the minimum on the published interchange graph.",
                            "answer": self.answer, "evidence": "Breadth-first layers give the potentials."}
                if role != "verifier":
                    raise AssertionError(role)
                vertices = range(data["vertices"])
                costs = [[0 if i == j else float("inf") for j in vertices] for i in vertices]
                for i, j, w in data["edges"]:
                    costs[i][j] = min(costs[i][j], w)
                for k in vertices:
                    for i in vertices:
                        for j in vertices:
                            costs[i][j] = min(costs[i][j], costs[i][k] + costs[k][j])
                return {"accept": ctx["candidate"]["answer"]["distance"] == costs[start][end],
                        "reason": f"Floyd-Warshall gives a distance of {costs[start][end]}."}

        goal = dict(problem="How many transfers from line 4A to line 1?",
                    success="Exhibit a shortest route on the supplied graph.", data=self.data, contract=self.method)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "route"
            engine = Research({"limits": {"max_tokens": 0}}, agents=Transfers(), output=path)
            result = asyncio.run(engine.run(goal))
            self.assertEqual(result["status"], "solved", result["root"]["reason"])
            self.assertEqual(result["usage"]["subagents"], 2)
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
        self.assertIn("potential", guidance("researcher", {"contract": self.method}))
        self.assertNotIn("potential", guidance("researcher", {"contract": SOURCE["contract"]}))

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
    def test_breakdowns_never_inflate_the_total(self):
        ledger = Ledger(config({"backend": "plan", "models": ["codex"], "limits": {"max_tokens": 32000}, "plan_budget": {"percent": 1}}))

        def record(provider, **metrics):
            ticket = ledger.reserve({"max_completion_tokens": 100})
            return ledger.settle(ticket, provider, "researcher", tokens(metrics, provider))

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
