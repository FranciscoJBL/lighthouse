"""Run the published Metro algorithms with separate and shared responsibilities."""

import asyncio
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from evaluation.metro import Metro, project
from marr.config import ROLES, assign_agents, config
from marr.legacy import Research
from marr.kernel import Invalid
from marr.replay import replay
from marr.study import Programs


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "problems/metro-interchanges"
SOURCE = json.loads((DIRECTORY / "problem.json").read_text(encoding="utf-8"))


class JointMetro(Metro):
    """Compose the actual algorithms when the protocol offers an adjacent responsibility."""

    def ask(self, role, model, ctx):
        reply = super().ask(role, model, ctx)
        if ctx.get("also") == "director":
            reply["director"] = super().ask("director", model, dict(ctx, feedback=None))
        if ctx.get("also") == "builder" and not reply["tasks"]:
            reply["builder"] = super().ask("builder", model, dict(ctx, children=[], previous=None))
        return reply


class AgentLimits(unittest.TestCase):
    def test_assignment_keeps_independent_decisions_and_model_pins(self):
        cfg = config({})
        self.assertEqual(cfg["limits"]["max_agents"], len(ROLES))
        for limit in (3, 4, 5, 6, 20, 100):
            owners = assign_agents(cfg["roles"], limit)
            self.assertEqual(len(set(owners.values())), 3)
            for role in ("adversary", "reviewer"):
                self.assertEqual(list(owners.values()).count(owners[role]), 1)
        for value in (True, -1, 3.5, "3", 10001):
            with self.assertRaisesRegex(Invalid, "max_agents"):
                config({"limits": {"max_agents": value}})
        models = dict(cfg["roles"], builder="other")
        owners = assign_agents(models, 3)
        self.assertNotEqual(owners["builder"], owners["planner"])
        result = asyncio.run(Research({"models": ["local", "other"], "roles": models,
                                       "limits": {"max_agents": 3}}, agents=self.solver()).run(SOURCE))
        self.assertEqual(result["status"], "exhausted")
        self.assertEqual(result["usage"]["subagents"], 0)

    def solver(self, policy="direct"):
        return JointMetro(Programs(DIRECTORY), SOURCE, "BDE", policy)

    def test_only_eligible_roles_receive_joint_instructions(self):
        engine = Research({"backend": "plan", "models": ["codex"], "plan_budget": {"percent": 0},
                           "limits": {"max_agents": 3}})
        node = {"id": "R.H1", "goal": project(SOURCE, SOURCE["data"]["requirements"][0])}
        for role in ROLES:
            other = engine.companion(node, role)
            self.assertEqual(other, {"hypothesizer": "director", "planner": "builder"}.get(role))
            if other:
                request = engine.agents.prepare(role, "codex", {"also": other})
                self.assertIn(f'"{other}":{{', request["messages"][0]["content"])
        node["goal"] = SOURCE
        self.assertIsNone(engine.companion(node, "hypothesizer"))
        engine.monitor.pending[node["id"]] = {"builder": [{"text": SOURCE["success"]}]}
        self.assertIsNone(engine.companion(node, "planner"))

    def execute(self, problem, agents, *, separate=False, **limits):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "run"
        settings = {"limits": {"max_tokens": 0, "max_hypotheses": 1, **limits}}
        if separate:
            settings.update(models=list(ROLES), roles={r: r for r in ROLES})
        result = asyncio.run(Research(settings, agents=agents, output=path).run(problem))
        if result["status"] in ("verified", "conditional"):
            self.assertEqual(replay(problem, path)["answer"], result["root"]["answer"])
        self.assertEqual(result["usage"]["api_calls"], 0)
        return result, path

    def test_fewer_calls_preserve_counterexample_repair_and_independent_review(self):
        task = project(SOURCE, SOURCE["data"]["requirements"][0])
        separate, _ = self.execute(task, self.solver(), separate=True)
        shared, path = self.execute(task, self.solver(), max_agents=3)
        self.assertEqual(shared["status"], "conditional")
        self.assertEqual(shared["root"]["answer"], separate["root"]["answer"])
        self.assertEqual(shared["root"]["attempts"][-1]["sha256"], separate["root"]["attempts"][-1]["sha256"])
        self.assertEqual(shared["usage"]["agents"], 3)
        self.assertEqual(shared["usage"]["subagents"], separate["usage"]["subagents"] - 2)
        self.assertEqual([e["role"] for e in shared["events"] if e["phase"] == "combined"],
                         ["director", "builder"])
        self.assertEqual([a["cleared"] for a in shared["root"]["audits"]], [False, True])
        self.assertEqual([e["stage"] for e in shared["events"] if e["phase"] == "review"],
                         ["challenge", "contract", "proof"])
        trace = [json.loads(line) for line in (path / ".marr/trace.jsonl").read_text().splitlines()]
        requests = [e for e in trace if e.get("kind") == "request"]
        self.assertEqual(len(requests), shared["usage"]["subagents"])
        self.assertEqual(len({e["agent_id"] for e in requests}), 3)
        self.assertTrue(any(e.get("kind") == "handoff" and e["sender"].startswith("planner-")
                            and e["phase"] == "proof" for e in trace))

    def test_retries_and_concurrent_children_share_the_roster(self):
        result, _ = self.execute(SOURCE, self.solver("matrix"), max_agents=3, max_parallel=3)
        self.assertEqual(result["status"], "verified")
        self.assertEqual(len(result["root"]["children"]), 2)
        calls = [e for e in result["events"] if e["phase"] == "agent"]
        self.assertEqual(len(calls), result["usage"]["subagents"])
        self.assertEqual(len({e["agent"] for e in calls}), len(calls))
        self.assertEqual(len({e["agent_id"] for e in calls}), 3)
        for event in calls:
            self.assertEqual(event["agent_id"], result["settings"]["role_agents"][event["role"]])
        self.assertTrue(any(len(c["attempts"]) > 1 for c in result["root"]["children"]))
        self.assertFalse(any(e["phase"] == "combined" and e["node"] == "R.H1" for e in result["events"]))

    def test_a_combined_candidate_cannot_spend_the_missing_review_call(self):
        result, _ = self.execute(SOURCE, self.solver(), max_agents=3, max_subagents=3)
        self.assertEqual(result["status"], "exhausted")
        self.assertEqual(result["usage"]["subagents"], 3)
        self.assertIn("max_subagents", result["root"]["reason"])
        self.assertNotIn("answer", result["root"])

    def test_legacy_provider_can_decline_both_combinations(self):
        agent = Metro(Programs(DIRECTORY), SOURCE, "BDE", "direct")
        result, _ = self.execute(SOURCE, agent, max_agents=3)
        self.assertEqual(result["status"], "verified")
        self.assertEqual((result["usage"]["agents"], result["usage"]["subagents"]), (3, 5))

    def test_study_cli_preserves_separate_programs(self):
        with tempfile.TemporaryDirectory() as tmp:
            for limit, status, count in [(3, 5, 0), (4, 0, 4)]:
                proc = subprocess.run([sys.executable, "-m", "marr", "study", "problems/census-coverage",
                                       "--max-agents", str(limit), "--out", str(Path(tmp) / str(limit))],
                                      cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(proc.returncode, status, proc.stderr)
                usage = json.loads(proc.stdout)["usage"]
                self.assertEqual(usage["agents"], count)
                self.assertEqual(usage["subagents"], count)
