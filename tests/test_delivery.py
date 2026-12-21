"""Exercise decision delivery and the real admission envelope without provider traffic."""

from copy import deepcopy
import json
import unittest

from marr.config import config
from marr.delivery import deliver, page, unpack
from marr.engine import Research
from marr.kernel import Invalid, encode
from marr.meter import Ledger
from marr.proof import digest


class Delivery(unittest.TestCase):
    def setUp(self):
        self.engine = Research(dict(backend="plan", models=["codex"], plan_budget={"tokens_only": True},
                                    limits={"max_tokens": 100000}))
        self.client = self.engine.round.agents
        self.ledger = self.engine.round.ledger
        data = {"values": list(range(1500)), "unit": "µm"}
        self.raw = encode(data).encode()
        self.key = digest(self.raw)
        self.engine.blobs[self.key] = self.raw
        self.ctx = dict(dependencies=[], phase="validation",
                        candidate=self.engine.evidence_view(dict(answer=sum(data["values"]), evidence=self.key)))

    def cost(self, ctx):
        return sum(Ledger.envelope(self.client.prepare("verifier", "codex", ctx)))

    def fit(self, ctx, window=16384):
        deliver(ctx, self.engine.blobs, self.engine.nodes, window,
                lambda: self.cost(ctx) <= self.ledger.available())

    def test_whole_witness_at_exact_admission_boundary(self):
        full = deepcopy(self.ctx)
        full["candidate"]["evidence"] = json.loads(self.raw)
        self.ledger.limit = self.cost(full)
        actual = deepcopy(self.ctx)
        self.fit(actual)
        self.assertEqual(actual, full)
        self.ledger.reserved = 1
        actual = deepcopy(self.ctx)
        self.fit(actual)
        self.assertEqual(actual, self.ctx)
        self.assertLessEqual(self.cost(actual), self.ledger.available())
        self.assertEqual(self.ledger.reserved, 1)

    def test_window_shared_across_dependency_answers_and_evidence(self):
        self.engine.nodes["P1"] = dict(answer=list(range(350)))
        self.ctx["dependencies"] = [dict(id="P1", answer={"read": "P1"})]
        actual = deepcopy(self.ctx)
        self.fit(actual, len(self.raw))
        self.assertEqual(actual["dependencies"], self.ctx["dependencies"])
        self.fit(self.ctx)
        self.assertEqual(self.ctx["dependencies"][0]["answer"], self.engine.nodes["P1"]["answer"])

    def test_explicit_page_shrinks_before_reservation_without_skipping_bytes(self):
        self.ctx["resource"] = self.engine.resource(self.key, 0)
        self.ledger.limit = self.cost(self.ctx) - 1
        self.fit(self.ctx)
        part = self.ctx["resource"]
        self.assertLessEqual(self.cost(self.ctx), self.ledger.limit)
        self.assertGreater(part["next_offset"], 0)
        self.assertLess(part["next_offset"], len(self.raw))
        tail = self.engine.resource(self.key, part["next_offset"])
        self.assertEqual(unpack(part) + unpack(tail), self.raw)
        self.assertEqual(self.ctx["candidate"]["evidence"]["read"], self.key)

    def test_legacy_pending_tail_recovers_prefix_if_it_fits(self):
        self.ctx["resource"] = dict(id=self.key, offset=4096, size=len(self.raw), text=self.raw[4096:].decode())
        self.fit(self.ctx)
        self.assertEqual(unpack(self.ctx["previous_resources"][0]) + unpack(self.ctx["resource"]), self.raw)

    def test_binary_slices_and_invalid_lengths(self):
        raw = "µm".encode()
        key = digest(raw)
        self.engine.blobs[key] = raw
        first = self.engine.resource(key, 0, 1)
        self.assertIn("base64", first)
        self.assertEqual(unpack(first) + unpack(self.engine.resource(key, first["next_offset"])), raw)
        for length in (0, True, -1):
            with self.assertRaises(Invalid):
                self.engine.resource(key, 0, length)
        for bad in (0, True, 512001):
            with self.assertRaises(Invalid):
                config({"limits": {"evidence_bytes": bad}})

    def test_recent_pages_share_the_window(self):
        self.ctx.update(resource=page(self.key, 40, len(self.raw), self.raw[40:60]),
                        previous_resources=[page(self.key, i, len(self.raw), self.raw[i:i+20]) for i in (20, 0)])
        self.fit(self.ctx, 40)
        self.assertEqual([p["offset"] for p in self.ctx["previous_resources"]], [20])
        self.assertEqual(self.ctx["resource"]["next_offset"], 60)
