"""Exercise the evaluation policies with the original Metro input and local programs."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.analysis import MASKS, contrasts
from evaluation.metro import BOUND, Metro, challenge, greedy, project
from lighthouse.engine import Research
from lighthouse.kernel import verify
from lighthouse.replay import replay
from lighthouse.study import Programs


DIRECTORY = Path(__file__).resolve().parents[1] / "problems" / "metro-interchanges"
SOURCE = json.loads((DIRECTORY / "problem.json").read_text(encoding="utf-8"))


class EvaluationTests(unittest.TestCase):
    def test_distinguish_incomplete_blocks_from_zero_effect(self):
        self.assertEqual(len(set(MASKS)), 2 ** 5)
        with self.assertRaises(ValueError):
            contrasts([])

    def test_projection_and_counterexample(self):
        for target in SOURCE["data"]["requirements"]:
            data = project(SOURCE, target)["data"]
            self.assertEqual(data["edges"], SOURCE["data"]["edges"])
            probe = challenge(data)["probes"][0]["answer"]
            payload = dict(data=data, answer=probe, level=0)
            self.assertTrue(verify(dict(payload, contract=BOUND))["accepted"])
            self.assertFalse(verify(dict(payload, contract=SOURCE["contract"]))["accepted"])

    def test_retry_and_direct_solver(self):
        sizes = list(map(len, greedy(SOURCE["data"])))
        with tempfile.TemporaryDirectory() as tmp:
            for policy, mask in (("direct", "B"), ("leaf", "BD")):
                agent = Metro(Programs(DIRECTORY), SOURCE, mask, policy)
                cfg = {"limits": {"max_tokens": 0, "max_subagents": 18,
                       "max_retries": 1, "max_hypotheses": 1}}
                path = Path(tmp) / policy
                result = asyncio.run(Research(cfg, agents=agent, output=path).run(SOURCE))
                self.assertEqual(result["usage"]["api_calls"], 0)
                if policy == "leaf" and result["version"] == 3:
                    # 0.5 has no proposal routing. Both greedy tie orders miss the double cover.
                    self.assertEqual(result["status"], "failed")
                    continue
                self.assertEqual(result["status"], "verified")
                optimum = list(map(len, replay(SOURCE, path)["answer"]))
                self.assertEqual(sizes[0], optimum[0])
                self.assertGreater(sizes[1], optimum[1])
                if policy == "leaf":
                    self.assertEqual(len(result["root"]["attempts"]), 2)

    def test_every_real_subproblem_starts_with_a_hypothesis(self):
        agent = Metro(Programs(DIRECTORY), SOURCE, "BDE", "matrix")
        cfg = {"limits": {"max_tokens": 0, "max_hypotheses": 1, "max_retries": 1}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "split"
            result = asyncio.run(Research(cfg, agents=agent, output=path).run(SOURCE))
            self.assertEqual(replay(SOURCE, path)["status"], "verified")
            self.assertEqual(result["root"]["claims"]["hypothesis"], "test_failed")
            first = {}
            for e in result["events"]:
                if e["phase"] == "agent":
                    first.setdefault(e["node"], e["role"])
            self.assertEqual(first, {k: "hypothesizer" for k in ("R.H1", "R.H1.1.H1", "R.H1.2.H1")})
