"""Exercise the public two-role policy and its CLI on published inputs."""

import asyncio
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from marr.config import config
from marr.engine import Research
from marr.kernel import Invalid
from marr.onboarding import resource
from marr.replay import replay
from marr.study import Researchers


CENSUS = resource("census")
QUESTION = json.loads((CENSUS / "problem.json").read_text())


class AgentPolicy(unittest.TestCase):
    def test_only_researcher_and_verifier_receive_models(self):
        models = ["one", "two"]
        cfg = config(dict(backend="chat", models=models, roles={"verifier": "two"},
                          limits={"max_tokens": 0}, distinct_reviewer_model=True))
        self.assertEqual(cfg["roles"], {"researcher": "one", "verifier": "two"})
        with self.assertRaisesRegex(Invalid, "distinct"):
            config({**cfg, "roles": {}})
        for role in ("director", "planner", "builder", "reviewer", "adversary", "hypothesizer"):
            with self.subTest(role=role), self.assertRaisesRegex(Invalid, "Unknown role"):
                config({**cfg, "roles": {role: "one"}})

    def test_separate_subscription_models_must_be_explicit(self):
        cfg = dict(backend="plan", models=["codex", "claude"], roles={"verifier": "claude"},
                   limits={"max_tokens": 0}, plan_budget={"percent": 0}, distinct_reviewer_model=True)
        with self.assertRaisesRegex(Invalid, "Pin model IDs"):
            config(cfg)

    def test_a_single_identity_cannot_approve_its_own_work(self):
        agents = Researchers(CENSUS)
        result = asyncio.run(Research({"limits": {"max_agents": 1}}, agents=agents).run(QUESTION))
        self.assertEqual(result["status"], "paused")
        self.assertEqual(result["usage"]["subagents"], 0)

    def test_reviewer_can_run_with_serial_dispatch(self):
        agents = Researchers(CENSUS)
        settings = {**agents.settings(), "limits": {"max_agents": 2, "max_parallel": 1}}
        result = asyncio.run(Research(settings, agents=agents).run(QUESTION))
        self.assertEqual(result["status"], "solved")
        calls = result["usage"]["local_calls"]
        self.assertEqual([c["role"] for c in calls], ["researcher", "verifier"])
        self.assertEqual(len({c["agent_id"] for c in calls}), 2)

    def test_study_cli_uses_two_roles_for_the_published_census(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "fresh"
            run = subprocess.run([sys.executable, "-m", "marr", "study", CENSUS, "--max-agents", "2",
                                  "--out", out], check=True, capture_output=True)
            summary = json.loads(run.stdout)
            self.assertEqual(summary["status"], "solved")
            self.assertEqual(summary["usage"]["agents"], 2)
            self.assertEqual(summary["usage"]["subagents"], 2)
            self.assertEqual(replay(QUESTION, out)["answer"], replay(QUESTION, CENSUS / "results")["answer"])
            self.assertEqual(summary["hypotheses"], [])
            self.assertNotIn("stop_kind", summary)

    def test_old_budget_flags_cannot_start_a_run(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "result"
            for flag in ("--max-subagents", "--max-hypotheses", "--max-depth", "--max-repairs"):
                proc = subprocess.run([sys.executable, "-m", "marr", "study", CENSUS, flag, "1", "--out", out],
                                      capture_output=True)
                self.assertEqual(proc.returncode, 2)
                self.assertIn(flag, proc.stderr.decode())
                self.assertFalse(out.exists())
