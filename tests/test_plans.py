"""Budget arithmetic, wire format validation and offline CLI integration. No model calls."""

import asyncio
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from marr.config import Exhausted, config
from marr.legacy import Research
from marr.kernel import Invalid
from marr.meter import Ledger
from marr.onboarding import install_skill, resource
from marr.plans import Plan, command, decode, tokens
from marr.quota import Allowance, claude_windows, codex_windows, read_claude, save_claude, window

ROOT = Path(__file__).resolve().parents[1]
PLAN = {"backend": "plan", "models": ["codex", "claude"], "roles": {"reviewer": "claude"},
        "plan_budget": {"percent": 2}}


class Windows(unittest.TestCase):
    def test_shared_threshold_with_overlapping_windows(self):
        budget = Allowance(2)
        budget.observe("codex", {"p": window(35, 800), "s": window(10, 900)}, 200)
        budget.observe("codex", {"p": window(36, 800), "s": window(10.5, 900)}, 201)
        self.assertEqual(budget.spent(), 1)
        budget.observe("claude", {"weekly": window(20, 1000)}, 202)
        budget.observe("claude", {"weekly": window(20.8, 1000)}, 203)
        self.assertEqual(budget.spent(), 1.8)
        budget.observe("codex", {"p": window(36, 800), "s": window(11.2, 900)}, 204, after=True)
        self.assertEqual(budget.spent(), 2)
        with self.assertRaises(Exhausted):
            budget.check()

    def test_loss_of_a_window_never_replenishes_a_budget(self):
        for reading in ({}, {"p": window(2, 800)}, {"p": window(12, 900)}, {"p": window(100, 800)}):
            budget = Allowance(20)
            budget.observe("codex", {"p": window(10, 800)}, 200)
            with self.assertRaises(Exhausted):
                budget.observe("codex", reading, 205)
            with self.assertRaises(Exhausted):
                budget.check()

    def test_expired_and_invalid_windows(self):
        with self.assertRaises(Exhausted):
            Allowance(1).observe("claude", {"weekly": window(2, 200)}, 200)
        for used in (None, True, -1, 101, float("nan"), float("inf")):
            with self.assertRaises(Invalid):
                window(used, 100)

    def test_wire_units_and_multiple_buckets(self):
        # Field names and units from the Codex app-server and Claude Code status line contracts.
        rate = {"usedPercent": 25, "resetsAt": 1730947200}
        data = {"rateLimits": {"primary": rate}, "rateLimitsByLimitId": {"other": {"secondary": rate}}}
        self.assertEqual(set(codex_windows(data)), {"codex.primary", "other.secondary"})
        self.assertEqual(codex_windows(data)["codex.primary"]["percent"], 25)
        self.assertEqual(claude_windows({"context_window": {"used_percentage": 90}}), {})
        self.assertEqual(claude_windows({"rate_limits": {"five_hour": {
            "used_percentage": 23.5, "resets_at": 800}}})["five_hour"], window(23.5, 800))

    def test_minimal_private_snapshot_and_freshness(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "account.json"
            windows = save_claude({"workspace": "private", "rate_limits": {"seven_day": {
                "used_percentage": 41.2, "resets_at": 900}}}, path, 100)
            self.assertNotIn("private", path.read_text())
            self.assertEqual(read_claude(path, 101), windows)
            with self.assertRaises(Exhausted):
                read_claude(path, 401)
            with self.assertRaises(Exhausted):
                read_claude(path, 110, since=105)
            newer = {"seven_day": window(42, 900)}
            self.assertEqual(read_claude(path, 120, last=(115, newer)), newer)

    def test_cli_units_and_untrusted_text(self):
        usage = {"input_tokens": 24763, "output_tokens": 122, "cached_input_tokens": 24448}
        self.assertEqual(tokens(usage, "codex")["prompt_tokens"], 24763)
        other = tokens({"input_tokens": 17, "output_tokens": 4, "cache_read_input_tokens": 5,
                        "cache_creation_input_tokens": 8}, "claude")
        self.assertEqual(other["prompt_tokens"], 30)
        self.assertEqual(decode("codex", json.dumps({"usage": usage})), (None, None, {}))
        self.assertEqual(decode("claude", json.dumps({"type": "rate_limit_event",
                         "rate_limit_info": {"rateLimitType": "five_hour", "utilization": .235,
                                             "resetsAt": 900}}))[2]["five_hour"], window(23.5, 900))

    def test_no_api_fallback_or_implicit_plan(self):
        for change in ({"plan_budget": {}}, {"plan_budget": {"percent": True}},
                       {"plan_budget": {"calls_only": True}}, {"endpoint": "http://localhost"},
                       {"models": ["codex", "claude", "external"]}, {"limits": {"max_parallel": 2}}):
            with self.assertRaises(Invalid):
                config({**PLAN, **change})
        self.assertEqual(config(PLAN)["limits"]["max_parallel"], 1)
        self.assertIn("--ephemeral", command("codex"))
        self.assertIn("--no-session-persistence", command("claude"))

    def test_settlement_keeps_aggregate_and_task_separate(self):
        import time
        plan = Plan(config(PLAN))
        now = int(time.time())
        plan.budget.observe("claude", {"five_hour": window(50, now + 600)}, now)
        plan.before = plan.budget.spent()
        row = {"model": "claude"}
        plan.settle(row, {"updates": {"five_hour": window(52, now + 600)}}, "R.H1")
        self.assertEqual(row["task"], "R.H1")
        self.assertEqual(row["plan_points"], 2)
        usage = {"calls": [row], "blocked": False}
        plan.summary(usage)
        self.assertEqual(usage["subscription"]["points"], 2)
        self.assertIsNone(usage["cost_usd"])
        self.assertTrue(usage["blocked"])
        with self.assertRaises(Exhausted):
            plan.admit("codex")

    def test_calls_only_requires_explicit_bound_and_keeps_usage_unknown(self):
        with self.assertRaisesRegex(Invalid, "max_subagents"):
            config({**PLAN, "plan_budget": {"calls_only": True}, "limits": {"max_agents": 3}})
        cfg = config({**PLAN, "plan_budget": {"calls_only": True}, "limits": {"max_subagents": 3}})
        self.assertEqual(config(cfg)["limits"]["max_parallel"], 1)
        usage = Ledger(cfg).summary()
        Plan(cfg).summary(usage)
        self.assertIsNone(usage["subscription"]["points"])
        self.assertEqual(cfg["trace"], "metadata")

    def test_cli_token_overrun_blocks_next_call(self):
        meter = Ledger(config({**PLAN, "limits": {"max_tokens": 500}}))
        ticket = meter.reserve({"max_completion_tokens": 60})
        meter.settle(ticket, "codex", "builder-1", tokens({"input_tokens": 490, "output_tokens": 25}, "codex"))
        self.assertEqual(meter.summary()["total_tokens"], 515)
        with self.assertRaises(Exhausted):
            meter.reserve({"max_completion_tokens": 10})

    def test_insufficient_limits_block_before_authentication(self):
        for model in PLAN["models"]:
            for limit in ({"plan_budget": {"percent": 0}}, {"limits": {"max_tokens": 0}},
                          {"limits": {"max_subagents": 0}}, {"limits": {"max_agents": 0}},
                          {"limits": {"max_agents": 2}}):
                engine = Research({**PLAN, **limit, "roles": {"hypothesizer": model}})
                result = asyncio.run(engine.run(json.loads((resource("census") / "problem.json").read_text())))
                self.assertEqual(result["status"], "exhausted")
                self.assertEqual(result["usage"]["plan_calls"], 0)
                self.assertEqual(result["usage"]["agents"], 0)
                self.assertIsNone(result["usage"]["subscription"]["points"])


class FirstRun(unittest.TestCase):
    def test_installs_identical_project_skills_and_preserves_edits(self):
        with TemporaryDirectory() as folder:
            paths = [Path(p) for p in install_skill(folder)["workspace_skills"]]
            install_skill(folder)
            self.assertEqual(paths[0].read_bytes(), paths[1].read_bytes())
            self.assertIn("name: marr\n", paths[0].read_text(encoding="utf-8"))
            self.assertEqual([p.relative_to(folder).as_posix() for p in paths],
                             [".agents/skills/marr/SKILL.md", ".claude/skills/marr/SKILL.md"])
            for path in paths:
                self.assertEqual(path.read_bytes(), (ROOT / path.relative_to(folder)).read_bytes())
            paths[1].write_text("local edit")
            with self.assertRaises(Invalid):
                install_skill(folder)
            self.assertEqual(paths[1].read_text(), "local edit")

    def test_demo_replays_real_census_and_keeps_the_input(self):
        with TemporaryDirectory() as folder:
            run = Path(folder) / "proof"
            proc = subprocess.run([sys.executable, "-m", "marr", "demo", "--quiet", "--out", run],
                                  check=True, cwd=ROOT, capture_output=True)
            result = json.loads(proc.stdout)
            self.assertTrue(result["replayed"])
            self.assertEqual(Path(result["monitor"]), run / ".marr/monitor.html")
            for field in ("report", "monitor"):
                self.assertIn("<title>MARR · ", Path(result[field]).read_text(encoding="utf-8"))
            self.assertTrue(result["hypothesis"])
            self.assertEqual(result["claims"]["hypothesis"], "test_passed")
            self.assertEqual(result["usage"]["total_tokens"], 0)
            self.assertEqual(json.loads((run / "problem.json").read_text()),
                             json.loads((resource("census") / "problem.json").read_text()))

    def test_retired_mode_cannot_start_a_run(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "output"
            config_file = Path(folder) / "config.json"
            config_file.write_text(json.dumps({**PLAN, "mode": "build", "plan_budget": {"percent": 0}}))
            study = resource("census")
            for args, message in [
                (["study", study, "--mode", "build"], b"invalid choice"),
                (["run", study / "problem.json", "--mode", "build"], b"invalid choice"),
                (["run", study / "problem.json", "--mode", "research", "--config", config_file],
                 b"Only research runs are supported"),
            ]:
                proc = subprocess.run([sys.executable, "-m", "marr", *args, "--out", output],
                                      input=b"", cwd=ROOT, capture_output=True)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn(message, proc.stderr)
                self.assertFalse(output.exists())

    def test_noninteractive_budget_is_required(self):
        for provider in ("claude", "codex"):
            proc = subprocess.run([sys.executable, "-m", "marr", "run", "--goal", "Inspect admission",
                                   "--success", "No role dispatch", "--provider", provider],
                                  input=b"", cwd=ROOT, capture_output=True)
            self.assertEqual(proc.returncode, 6)
            self.assertIn(b"--plan-percent", proc.stderr)
