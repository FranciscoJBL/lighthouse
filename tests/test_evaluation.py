"""Exercise the evaluation policies with the original Metro input and local programs."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.analysis import MASKS, contrasts
from evaluation.metro import BOUND, challenge, greedy, project
from marr.engine import Research
from marr.kernel import verify
from marr.replay import replay
from marr.study import Researchers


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

    def test_compare_greedy_cover_to_independently_checked_minimum(self):
        sizes = list(map(len, greedy(SOURCE["data"])))
        with tempfile.TemporaryDirectory() as tmp:
            programs = Researchers(DIRECTORY)
            path = Path(tmp) / "metro"
            engine = Research(programs.settings(), agents=programs, output=path)
            result = asyncio.run(engine.run(SOURCE))
            self.assertEqual(result["usage"]["api_calls"], 0)
            optimum = list(map(len, replay(SOURCE, path)["answer"]))
            self.assertEqual(sizes[0], optimum[0])
            self.assertGreater(sizes[1], optimum[1])
