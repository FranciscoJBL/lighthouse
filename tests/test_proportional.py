"""Exercise the research protocol with the published Metro graph, DP and exhaustive audit."""

import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from evaluation.metro import BOUND, Metro, challenge, project
from marr.chat import BadResponse, decode_reply, instructions
from marr.config import Scope, config
from marr.engine import Research, meta_target
from marr.kernel import Invalid
from marr.observe import Monitor, clean
from marr.protocol import candidate, compact_goal, decision_fields, evidence_text, validate_reply
from marr.replay import replay
from marr.study import Programs
from marr.tree import check_tree


DIRECTORY = Path(__file__).resolve().parents[1] / "problems/metro-interchanges"
SOURCE = json.loads((DIRECTORY / "problem.json").read_text(encoding="utf-8"))
TARGET = project(SOURCE, SOURCE["data"]["requirements"][0])


class CoverResearch(Metro):
    """Compute minimum covers directly or split by multiplicity and assemble checked rows."""

    def __init__(self, policy="direct"):
        super().__init__(Programs(DIRECTORY), SOURCE, "BDE", policy)

    def ask(self, role, model, ctx):
        if role == "director" and self.policy == "projection":
            # Establish the domain of the reusable predicate from an actual witness.
            result = ctx.get("candidate")
            if not result:
                return {"obstacle": "Need a cover to compare with the incidence lower bound."}
            data = ctx["goal"]["data"]
            sizes = [len(row) for row in result["answer"]]
            bounds = [(r * len(data["lines"]) + 1) // 2 for r in data["requirements"]]
            if sizes != bounds:
                return {"obstacle": f"The incidence bounds {bounds} leave a gap to {sizes}."}
            return {"contract": self.source["contract"]}
        if role == "builder" and not ctx["children"]:
            cover = self.programs.ask(role, model, dict(ctx, contract=self.source["contract"]))
            if self.policy == "structured":
                cover["evidence"] = {"method": cover.pop("explanation"),
                                     "source": (DIRECTORY / "builder.py").read_text(encoding="utf-8"),
                                     "requirements": ctx["goal"]["data"]["requirements"]}
            return cover
        reply = super().ask(role, model, ctx)
        if role != "hypothesizer" or self.policy == "projection":
            return reply
        if ctx.get("can_delegate"):
            tasks = super().ask("planner", model, ctx)["tasks"]
            if tasks:
                return dict(reply, need=tasks)
        if ctx.get("can_answer"):
            cover = self.ask("builder", model, dict(ctx, children=[], previous=None))
            reply.update(answer=cover["answer"], evidence=cover.get("explanation", cover.get("evidence")))
        if self.policy == "structured" and ctx.get("also") == "director":
            # A standard Python type test is outside the restricted expression language.
            rule = self.source["contract"]
            reply["director"] = {"contract": dict(rule, predicate="isinstance(answer, list) and (" +
                                                  rule["predicate"] + ")")}
        if self.policy == "notes":
            # Forward the computed explanation, restricting recipients when the protocol objects.
            recipients = ("director", "planner", "builder", "reviewer")
            if "repair" in ctx:
                recipients = tuple(r for r in recipients if r != "reviewer")
            reply["messages"] = [{"to": r, "text": reply["evidence"]} for r in recipients]
        if self.policy == "expression" and ctx.get("also") == "director":
            # The raw predicate lacks the required contract wrapper.
            reply["director"] = {"contract": self.source["contract"]["predicate"]}
        return reply


class CalibratedCover(CoverResearch):
    """Derive calibration labels from a minimum cover and a size-matched near miss."""

    def ask(self, role, model, ctx):
        if ctx["level"] == 0:
            return super().ask(role, model, ctx)
        data = ctx["goal"]["data"]
        if role == "hypothesizer":
            cover = self.programs.ask("builder", model, dict(ctx, contract=BOUND, previous=None))
            miss = challenge(data)["probes"][0]
            cases = [{"data": data, "answer": cover["answer"], "expected": True},
                     {"data": data, "answer": miss["answer"], "expected": False}]
            return {"hypothesis": "Testing coverage in addition to size distinguishes equal-size covers.",
                    "test": miss["reason"], "director": {"contract": {
                        "kind": "calibration", "format": "A cover predicate", "cases": cases}},
                    "answer": self.source["contract"], "evidence": self.source["success"]}
        if role == "adversary":
            return {"probes": [{"answer": BOUND, "reason": "The bound alone omits line incidence."}]}
        if role == "reviewer":
            cases = ctx["contract"]["cases"]
            checks = [self.programs.ask(role, model, dict(ctx, answer=c["answer"])) for c in cases]
            ok = all(c["expected"] == v["accept"] for c, v in zip(cases, checks))
            if ctx["phase"] == "proof":
                ok = ok and ctx["answer"] == self.source["contract"]
            return {"accept": ok, "reason": " ".join(v["reason"] for v in checks)}
        raise AssertionError(f"Unexpected level-one responsibility {role}")


class ProportionalResearch(unittest.TestCase):
    def execute(self, problem=SOURCE, policy="direct", **limits):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "run"
        settings = {"limits": {"max_tokens": 0, **limits}}
        agent = CalibratedCover() if policy == "calibration" else CoverResearch(policy)
        result = asyncio.run(Research(settings, agents=agent, output=path).run(problem))
        self.assertEqual(result["usage"]["api_calls"], 0)
        self.assertNotEqual(result["status"], "error", result["root"]["reason"])
        check_tree(result, path)
        if result["status"] in ("verified", "conditional"):
            self.assertEqual(replay(problem, path)["answer"], result["root"]["answer"])
        trace = (path / ".marr/trace.jsonl").read_text(encoding="utf-8")
        requests = [r for r in map(json.loads, trace.splitlines()) if r.get("kind") == "request"]
        self.assertEqual(result["usage"]["subagents"], len(requests))
        return result, requests, path

    def test_spare_capacity_does_not_create_research(self):
        proofs = set()
        for depth, agents, calls in ((0, 3, 8), (2, 6, 30), (5, 20, 100), (10, 100, 500)):
            with self.subTest(depth=depth, agents=agents, calls=calls):
                result, requests, path = self.execute(max_depth=depth, max_agents=agents, max_subagents=calls)
                self.assertEqual(result["status"], "verified")
                self.assertEqual([r["phase"] for r in requests], ["hypothesizer", "adversary", "proof"])
                self.assertEqual(len({r["agent_id"] for r in requests}), 3)
                self.assertEqual(result["usage"]["subdivisions"], 0)
                node = result["root"]
                self.assertEqual(node["hypothesis_timing"], "co_proposed")
                self.assertNotIn("unverified_candidate", node)
                self.assertIn("exploratory", (path / "tasks/REPORT.md").read_text())
                proofs.add(node["attempts"][-1]["sha256"])
        self.assertEqual(len(proofs), 1)

    def test_a_missing_review_preserves_work_without_accepting_it(self):
        result, _, path = self.execute(max_subagents=2)
        root = result["root"]
        self.assertEqual((result["status"], root["stop_kind"]), ("exhausted", "budget"))
        self.assertNotIn("answer", root)
        self.assertIn("unverified_candidate", root)
        self.assertIn("Unverified candidate", (path / "report.html").read_text())
        self.assertIn("Unverified candidate", (path / "tasks/REPORT.md").read_text())
        self.assertEqual(root["claims"]["hypothesis"], "untested")

    def test_early_dependencies_preserve_the_immediate_question(self):
        result, requests, _ = self.execute(policy="matrix", max_depth=1)
        self.assertEqual(result["status"], "verified", result["root"]["reason"])
        root = result["root"]
        self.assertEqual(len(root["children"]), len(SOURCE["data"]["requirements"]))
        for child in root["children"]:
            self.assertEqual(child["claims"]["solution"], "conditional")
            child_requests = [r for r in requests if r["node"] == child["id"]]
            self.assertEqual(child_requests[0]["phase"], "hypothesizer")
            for request in child_requests:
                body = request["body"]
                if request["phase"] in ("hypothesizer", "director"):
                    self.assertEqual(body["parent"], dict(id=root["id"], hypothesis=root["hypothesis"],
                                                          test=root["test"], why=child["why"]))
                else:
                    self.assertNotIn("parent", body)
                    self.assertNotIn("candidate", body)
        self.assertEqual([r["phase"] for r in requests if r["node"] == root["id"]],
                         ["hypothesizer", "adversary", "builder", "proof"])

    def test_explore_before_formalization_and_keep_the_original_criterion(self):
        result, requests, _ = self.execute(TARGET, "projection", max_depth=0, max_retries=0)
        self.assertEqual(result["status"], "conditional", result["root"]["reason"])
        self.assertEqual([r["phase"] for r in requests], [
            "hypothesizer", "director", "explore", "director", "adversary", "contract", "proof"])
        self.assertEqual(requests[3]["body"]["candidate"]["answer"], result["root"]["answer"])
        self.assertEqual(result["root"]["goal"], TARGET)
        pending, _, _ = self.execute(TARGET, "projection", max_subagents=3)
        self.assertEqual(pending["status"], "exhausted")
        self.assertEqual(pending["root"]["unverified_candidate"]["answer"], result["root"]["answer"])

    def test_contract_repair_does_not_consume_a_trial_or_replace_the_candidate(self):
        repaired, requests, _ = self.execute(TARGET, "expression", max_depth=0)
        self.assertEqual(repaired["status"], "conditional", repaired["root"]["reason"])
        self.assertEqual(repaired["usage"]["repairs"], 1)
        self.assertFalse(repaired["root"]["prior"])
        self.assertEqual(requests[0]["agent_id"], requests[1]["agent_id"])
        self.assertEqual(requests[1]["phase"], "director")
        self.assertIn("format", requests[1]["body"]["repair"]["reason"])
        self.assertEqual(requests[1]["body"]["candidate"]["answer"], repaired["root"]["answer"])
        self.assertEqual([a["cleared"] for a in repaired["root"]["audits"]], [False, True])
        stopped, requests, _ = self.execute(TARGET, "expression", max_repairs=0)
        self.assertEqual(stopped["status"], "failed")
        self.assertEqual(stopped["root"]["stop_kind"], "invalid_contract")
        self.assertEqual(len(requests), 1)
        self.assertFalse(stopped["root"]["prior"])
        self.assertNotIn("answer", stopped["root"])
        self.assertIn("unverified_candidate", stopped["root"])
        capped, requests, _ = self.execute(TARGET, "expression", max_subagents=1)
        self.assertEqual(capped["status"], "exhausted")
        self.assertEqual(capped["usage"]["repairs"], 0)

    def test_structured_evidence_survives_direct_review_and_contract_repair(self):
        source = (DIRECTORY / "builder.py").read_text(encoding="utf-8")
        for problem, state in ((SOURCE, "verified"), (TARGET, "conditional")):
            with self.subTest(state=state):
                result, requests, _ = self.execute(problem, "structured", max_depth=0)
                self.assertEqual(result["status"], state, result["root"]["reason"])
                self.assertEqual(result["usage"]["repairs"], int(state == "conditional"))
                self.assertEqual(sum(r["phase"] == "hypothesizer" for r in requests), 1)
                explanation = result["root"]["explanation"]
                self.assertEqual(json.loads(explanation)["source"], source)
                self.assertEqual(requests[-1]["body"]["explanation"], explanation)
                if state == "conditional":
                    self.assertEqual(requests[1]["phase"], "director")
                    self.assertIn("isinstance", requests[1]["body"]["repair"]["reason"])
                    self.assertEqual(requests[1]["body"]["candidate"]["explanation"], explanation)
        stopped, _, _ = self.execute(TARGET, "structured", max_repairs=0)
        root = stopped["root"]
        self.assertEqual(root["stop_kind"], "invalid_contract")
        self.assertNotIn("answer", root)
        self.assertEqual(json.loads(root["unverified_candidate"]["explanation"])["source"], source)

    def test_structured_evidence_is_bounded_and_text_fields_remain_strict(self):
        rows = SOURCE["data"]["edges"]
        self.assertEqual(json.loads(evidence_text({"evidence": rows})), rows)
        record = candidate({"answer": rows, "evidence": {"rows": rows, "token": "private"}})
        journal = json.loads(clean(record)["explanation"])
        self.assertEqual(journal, {"rows": rows, "token": "[redacted]"})
        self.assertEqual(len(evidence_text({"evidence": ["x" * 11996]})), 12000)
        for value, message in ((None, "Received null"), (True, "Received boolean"),
                               (0, "Received number"), (" ", "Empty evidence"), ({}, "Empty evidence"),
                               ([], "Empty evidence"), (["x" * 11997], "12001 JSON characters")):
            with self.subTest(value=type(value)), self.assertRaisesRegex(Invalid, message):
                evidence_text({"evidence": value})
        with self.assertRaisesRegex(Invalid, "Missing evidence"):
            candidate({"answer": rows})
        with self.assertRaisesRegex(Invalid, "explanation to be a string. Received object"):
            candidate({"answer": rows, "explanation": SOURCE["data"]})
        validate_reply("builder", {"phase": "explore", "level": 0},
                       {"obstacle": TARGET["success"], "evidence": rows})
        rule = dict(BOUND, predicate="type(answer) is list and len(answer) <= 2**len(data['lines'])")
        with self.assertRaisesRegex(Invalid, "type.*islist.*Powers"):
            decision_fields({"contract": rule}, 0)

    def test_formalization_can_recurse_and_recover_the_original_candidate(self):
        pending, _, _ = self.execute(TARGET, "calibration", max_depth=0, max_retries=0, max_hypotheses=1)
        self.assertEqual(pending["status"], "failed")
        self.assertEqual(pending["root"]["stop_kind"], "formalization_failed")
        candidate = pending["root"]["unverified_candidate"]
        result, requests, _ = self.execute(TARGET, "calibration", max_depth=1, max_retries=0)
        root = result["root"]
        self.assertEqual(result["status"], "conditional", root["reason"])
        self.assertEqual(root["answer"], candidate["answer"])
        self.assertEqual(root["origin"], "meta")
        self.assertEqual(root["contract"], root["meta"]["answer"])
        sub = next(r for r in requests if r["node"] == root["meta"]["id"])
        self.assertEqual(sub["phase"], "hypothesizer")
        self.assertEqual(sub["body"]["parent"]["why"], root["obstacle"])
        self.assertEqual(sub["body"]["parent"]["hypothesis"], root["hypothesis"])

    def test_invalid_note_is_corrected_in_place_with_no_partial_delivery(self):
        result, requests, path = self.execute(policy="notes", max_depth=0, max_retries=0, max_hypotheses=1)
        self.assertEqual(result["status"], "verified", result["root"]["reason"])
        self.assertEqual(result["usage"]["repairs"], 1)
        self.assertEqual(requests[0]["agent_id"], requests[1]["agent_id"])
        self.assertEqual(requests[0]["node"], requests[1]["node"])
        self.assertIn("protected role", requests[1]["body"]["repair"]["reason"])
        self.assertEqual(requests[1]["body"]["number"], 1)
        self.assertEqual(result["usage"]["subdivisions"], 0)
        trace = (path / ".marr/trace.jsonl").read_text(encoding="utf-8")
        notes = [r for r in map(json.loads, trace.splitlines()) if r.get("kind") == "note"]
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["sender"], requests[1]["receiver"])
        self.assertTrue(notes[0]["receiver"].startswith("builder-"))

    def test_formats_are_scoped_and_cannot_weaken_reviewer_isolation(self):
        ctx = {"level": 0, "can_answer": True}
        self.assertNotIn("calibration", instructions("hypothesizer", ctx))
        self.assertNotIn("consensus", instructions("reviewer", {"phase": "proof"}))
        self.assertIn("predicate", instructions("hypothesizer", dict(ctx, formats=True)))
        for name in ("tree", "formats"):
            validate_reply("hypothesizer", ctx, {"read": name})
            with self.assertRaises(Invalid):
                validate_reply("reviewer", ctx, {"read": name})
            with self.assertRaises(Invalid):
                validate_reply("hypothesizer", dict(ctx, **{name: True}), {"read": name})
        original = meta_target(meta_target(TARGET, TARGET["success"]), TARGET["problem"])
        wire = compact_goal(original)
        self.assertEqual(wire["data"], TARGET["data"])
        self.assertNotIn("data", wire["target"])
        self.assertNotIn("data", wire["target"]["target"])
        self.assertEqual(original["target"]["target"], TARGET)

    def test_unambiguous_json_only_and_atomic_protocol_validation(self):
        text = json.dumps(SOURCE["contract"])
        fence = chr(96) * 3
        self.assertEqual(decode_reply(f"{fence}json\n{text}\n{fence}"), SOURCE["contract"])
        for raw in (text + text, '{"x":1,"x":2}', '{"x":NaN}', '{"x":1e999}', text[:-1]):
            with self.assertRaises(BadResponse):
                decode_reply(raw)
        monitor = Monitor(None, "research")
        notes = [{"to": role, "text": TARGET["success"]} for role in ("builder", "reviewer")]
        with self.assertRaises(Invalid):
            monitor.response({"id": "R.H1"}, "hypothesizer-1", "hypothesizer",
                             {"messages": notes}, "hypothesizer")
        self.assertFalse(monitor.pending)
        scope = Scope(config({})["limits"])
        before = scope.remaining()
        with self.assertRaises(Invalid):
            scope.narrow({"max_depth": 0, "max_retries": -1})
        self.assertEqual(scope.remaining(), before)
