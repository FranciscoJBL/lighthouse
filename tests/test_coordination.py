"""Use the shipped census programs, real certificates and the actual verifier."""

import asyncio
import copy
import json
import shutil
import tempfile
import time
import unittest
from itertools import accumulate
from pathlib import Path

from lighthouse.config import Exhausted, Scope, config
from lighthouse.coordination import Alternatives, Knowledge, claims, obligation, target_id
from lighthouse.engine import Research
from lighthouse.kernel import Invalid
from lighthouse.meter import Ledger
from lighthouse.replay import replay
from lighthouse.study import Programs


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "problems/census-coverage"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ResourceTests(unittest.TestCase):
    def test_peers_cannot_take_each_others_minimum_or_the_parent_review(self):
        root = Scope(config({"limits": {"max_subagents": 18}})["limits"])
        left, right = [root.descend(False, {}) for _ in range(2)]
        with root.delegation([left, right], 2, 7):
            self.assertEqual(left.remaining()["max_subagents"], 9)
            left.reserve("max_subagents", 9)
            with self.assertRaises(Exhausted):
                left.reserve("max_subagents")
            self.assertEqual(right.remaining()["max_subagents"], 7)
            right.reserve("max_subagents", 7)
        self.assertEqual(root.remaining()["max_subagents"], 2)

    def test_nested_failure_releases_only_the_unspent_reservations(self):
        root = Scope(config({"limits": {"max_subagents": 22}})["limits"])
        left, right = [root.descend(False, {}) for _ in range(2)]
        with root.delegation([left, right], 2, 6):
            nested = left.descend(True, {})
            with self.assertRaises(Exhausted):
                with left.delegation([nested], 3, 8):
                    nested.reserve("max_subagents", 8)
                    right.reserve("max_subagents", 6)
                    nested.reserve("max_subagents", 4)
            self.assertEqual(left.remaining()["max_subagents"], 6)
        self.assertEqual(root.remaining()["max_subagents"], 8)

    def test_unaffordable_or_locally_capped_plan_starts_no_work(self):
        root = Scope(config({})["limits"])
        root.reserve("max_subagents", 5)  # Hypothesis, director, challenge, review and planner
        jobs = [root.descend(False, {}) for _ in range(6)]
        for children in (jobs, [root.descend(False, {"max_subagents": 6})]):
            with self.assertRaises(Exhausted):
                with root.delegation(children, 2, 7):
                    self.fail("Entered an unaffordable branch")
        self.assertEqual(root.remaining()["max_subagents"], 43)
        self.assertEqual(root.held, 0)

    def test_planner_budget_includes_its_own_invocation(self):
        cfg = read(ROOT / "config/chat.json")
        run = Research(cfg)
        run.scope.reserve("max_subagents", 4)
        node = {"level": 0, "goal": read(STUDY / "problem.json")}
        plan = run.capacity(run.scope, node, planning=True)
        self.assertEqual((plan["per_child"], plan["finish"], plan["affordable"]), (7, 2, 5))
        self.assertGreater(plan["parent_tokens"], 0)
        self.assertEqual(run.capacity(run.scope, node, meta=True)["per_child"], 9)

    def test_protected_token_capacity_is_not_spent(self):
        ledger = Ledger(config({"limits": {"max_tokens": 1000}}))
        with ledger.protect(800):
            with self.assertRaises(Exhausted):
                ledger.reserve({"max_completion_tokens": 1})
        self.assertEqual(ledger.available(), 1000)
        self.assertEqual(ledger.summary()["total_tokens"], 0)


class CertificateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.problem = read(STUDY / "problem.json")
        self.programs = Programs(STUDY)

    def execute(self, name, problem=None, **kwargs):
        run = Research(self.programs.settings(), agents=self.programs, output=self.root / name, **kwargs)
        return asyncio.run(run.run(problem or self.problem))

    def test_real_archive_saves_construction_but_runs_adversary_and_reviewer(self):
        out = self.execute("reused", reuse=[STUDY / "results"])
        self.assertEqual(out["status"], "verified")
        self.assertEqual(out["usage"]["reused"], 1)
        self.assertEqual([e["role"] for e in out["events"] if e["phase"] == "agent"],
                         ["hypothesizer", "adversary", "reviewer"])
        self.assertEqual(out["root"]["reuse"]["run"], out["imports"][0])
        self.assertEqual(replay(self.problem, self.root / "reused")["answer"], out["root"]["answer"])
        tree = read(self.root / "reused/tree.json")
        self.assertEqual(tree["nodes"]["R"]["reuse"], out["root"]["reuse"])
        more = self.execute("again", reuse=[self.root / "reused"])
        self.assertEqual(more["usage"]["reused"], 1)

    def test_match_requires_identical_data_goal_and_rule(self):
        source = read(STUDY / "results/report.json")["root"]
        for field in ("problem", "success", "data", "contract"):
            edited = copy.deepcopy(source)
            if field == "contract":
                edited["contract"]["format"] += " (sorted)"
            elif field == "data":
                edited["goal"]["data"]["names"].reverse()
            else:
                edited["goal"][field] += " (check)"
            self.assertNotEqual(obligation(edited), obligation(source))
        self.problem["success"] += " Use the supplied population snapshot."
        result = self.execute("different", reuse=[STUDY / "results"])
        self.assertEqual(result["usage"]["reused"], 0)
        self.assertEqual(result["usage"]["subagents"], 4)

    def test_concurrent_consumers_share_only_the_certified_witness(self):
        engine = Research(self.programs.settings(), agents=self.programs)
        engine.started = time.monotonic()
        engine.monitor.start()

        async def concurrent():
            return await asyncio.gather(*(engine.solve(self.problem, name, 0, engine.scope, ())
                                          for name in ("A", "B")))
        rows = asyncio.run(concurrent())
        producer, consumer = sorted(rows, key=lambda n: "reuse" in n)
        self.assertEqual(consumer["reuse"]["node"], producer["id"])
        self.assertEqual(consumer["answer"], producer["answer"])
        calls = [e["role"] for e in engine.events if e["phase"] == "agent"]
        self.assertEqual(calls.count("builder"), 1)
        self.assertEqual(calls.count("reviewer"), 2)
        self.assertEqual(calls.count("adversary"), 2)

    def test_repair_can_use_a_strategy_from_another_role(self):
        class RegionalShares(Programs):
            def ask(self, role, model, ctx):
                result = super().ask(role, model, ctx)
                if role == "adversary":
                    result["alternative"] = {"strategy": "Compare exact integer proportions.",
                                             "test": "Inspect thresholds near a rounding boundary."}
                if role == "builder" and "strategy" not in ctx:
                    data, answer = ctx["goal"]["data"], result["answer"]
                    totals = accumulate(data["n"][i] for i in answer["rank"])
                    percentages = [round(100 * n / data["total"]) for n in totals]
                    answer["counts"] = [next(i + 1 for i, p in enumerate(percentages) if p >= target)
                                        for target in data["targets"]]
                    result["explanation"] = "Use cumulative shares rounded to whole percentages."
                return result

        self.programs = RegionalShares(STUDY)
        result = self.execute("repair")
        first, second = result["root"]["attempts"]
        self.assertEqual(first["stage"], "verify")
        self.assertFalse(first["accepted"])
        self.assertTrue(second["accepted"])
        self.assertEqual(second["strategy"]["sender"], "adversary-2")
        self.assertEqual(result["usage"]["subagents"], 5)
        replay(self.problem, self.root / "repair")

    def test_replay_rejects_changed_scope_or_regression_inventory(self):
        result = self.execute("scope")
        folder = self.root / "scope"
        (folder / "regressions.json").write_text("[{}]")
        with self.assertRaisesRegex(Invalid, "regression inventory"):
            replay(self.problem, folder)
        (folder / "regressions.json").write_text("[]")
        self.assertEqual(result["root"]["claims"]["hypothesis"], "test_passed")
        result["root"]["claims"]["hypothesis"] = "test_failed"
        (folder / "report.json").write_text(json.dumps(result))
        with self.assertRaisesRegex(Invalid, "Claim scope"):
            replay(self.problem, folder)

    def test_tampered_archive_is_never_imported(self):
        source = self.root / "archive"
        shutil.copytree(STUDY / "results", source)
        next((source / "proofs").glob("*.py")).write_text("raise SystemExit(0)")
        with self.assertRaises(Invalid):
            self.execute("rejected", reuse=[source])
        self.assertFalse((self.root / "rejected").exists())

    def test_real_false_positive_becomes_a_scoped_regression(self):
        weak = copy.deepcopy(self.problem)
        weak["contract"]["predicate"] = "islist(answer['rank'])"
        failed = self.execute("first", weak)
        self.assertEqual(failed["status"], "unverifiable")
        cases = self.root / "first/regressions.json"
        case, = read(cases)
        self.assertEqual(case["target"], target_id(failed["root"]))
        repeat = self.execute("repeat", weak, regressions=[cases])
        self.assertEqual(repeat["status"], "unverifiable")
        self.assertEqual(repeat["usage"]["subagents"], 1)
        self.assertEqual([e["role"] for e in repeat["events"] if e["phase"] == "agent"], ["hypothesizer"])
        self.assertEqual(repeat["root"]["audits"][0]["probes"][0]["regression"], case["id"])
        disputed = self.execute("dispute", weak, regressions=[cases], dispute=[case["id"]])
        self.assertEqual(disputed["status"], "unverifiable")
        self.assertEqual(disputed["usage"]["subagents"], 2)
        fixed = self.execute("fixed", regressions=[cases])
        self.assertEqual(fixed["status"], "verified")
        self.assertFalse(fixed["root"]["audits"][0]["probes"][0]["passed"])
        replay(self.problem, self.root / "fixed")
        changed = copy.deepcopy(weak)
        changed["data"]["names"].reverse()
        self.assertNotEqual(target_id({"goal": changed, "level": 0}), case["target"])

    def test_misclassified_witness_can_be_challenged(self):
        node = read(STUDY / "results/report.json")["root"]
        memory = Knowledge()
        ident = memory.record(node, node["answer"], "Re-examine the subset counts")
        cases = self.root / "regressions.json"
        cases.write_text(json.dumps(list(memory.negatives.values())))
        out = self.execute("appeal", regressions=[cases], dispute=[ident])
        self.assertEqual(out["status"], "verified")
        self.assertEqual(out["regressions"], [])
        self.assertTrue(any(e["phase"] == "overturned" for e in out["events"]))
        replay(self.problem, self.root / "appeal")

    def test_bad_regression_digest_is_rejected(self):
        node = read(STUDY / "results/report.json")["root"]
        memory = Knowledge()
        ident = memory.record(node, node["answer"], "Inspect scope")
        memory.negatives[ident]["answer"] = []
        cases = self.root / "regressions.json"
        cases.write_text(json.dumps(list(memory.negatives.values())))
        with self.assertRaises(Invalid):
            self.execute("bad", regressions=[cases])


class StrategyTests(unittest.TestCase):
    def test_testable_proposals_are_once_only_and_task_scoped(self):
        queue = Alternatives()
        row = {"strategy": "Enumerate subsets", "test": "Compare all threshold counts"}
        node = {"id": "R.H1"}
        sent = queue.offer("R", node, "adversary-2", row)
        self.assertIsNone(queue.offer("R", node, "director-1", dict(row, strategy="enumerate  SUBSETS")))
        self.assertIsNone(queue.take("R.H1.1"))
        self.assertEqual(queue.take("R"), sent)
        self.assertIsNone(queue.take("R"))
        with self.assertRaises(Invalid):
            queue.offer("R", node, "builder-3", {"strategy": "Try again"})

    def test_hypothesis_never_inherits_the_witness_verdict(self):
        n = read(STUDY / "results/report.json")["root"]
        n["hypothesis"] = "Several pairs reach the target"
        self.assertEqual(claims(n)["hypothesis"], "untested")
        n["check"] = "answer['qualifying_pairs'] > 1"
        self.assertEqual(claims(n)["hypothesis"], "test_failed")
        self.assertEqual(claims(n)["solution"], "verified")
        n["check"] = "answer['qualifying_pairs'] > 0"
        self.assertEqual(claims(n)["hypothesis"], "test_passed")
        n["check"] = "answer['unknown'] > 0"
        self.assertEqual(claims(n)["hypothesis"], "inconclusive")
        n["origin"] = "director"
        self.assertEqual(claims(n)["solution"], "conditional")
