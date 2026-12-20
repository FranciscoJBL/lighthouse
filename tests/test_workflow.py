"""Offline checks against real inputs, the ledger, file system and report generator."""

import asyncio
import base64
import json
from pathlib import Path
import tempfile
import unittest

from lighthouse.artifacts import Attachments, MAX_FILE, filename
from lighthouse.chat import Chat
from lighthouse.config import Limits, Scope, config
from lighthouse.engine import Research, Stop, feedback, normalized, propose, reconsider, trial_id
from lighthouse.kernel import Invalid
from lighthouse.paper import manuscript, pull_request
from lighthouse.proof import digest
from lighthouse.study import Programs
from lighthouse.tree import check_tree, task_index, write_tree


ROOT = Path(__file__).resolve().parents[1]


class HypothesisProtocol(unittest.TestCase):
    def test_compatibility_and_model_policy(self):
        self.assertEqual(config({})["mode"], "research")
        with self.assertRaises(Invalid):
            config({"mode": "build"})
        with self.assertRaises(Invalid):
            config({"mode": "invalid"})
        cfg = {"mode": "research", "backend": "chat", "models": ["solver", "judge"],
               "distinct_reviewer_model": True, "roles": {"reviewer": "judge"}}
        self.assertEqual(config(cfg)["roles"]["hypothesizer"], "solver")
        with self.assertRaises(Invalid):
            config({**cfg, "roles": {"hypothesizer": "judge", "reviewer": "judge"}})

    def test_a_new_question_needs_its_own_hypothesis_program(self):
        study = ROOT / "problems/census-coverage"
        with self.assertRaises(Invalid):
            Programs(study, "build")
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads((study / "problem.json").read_text(encoding="utf-8"))
            data["problem"] += " Which pairs exceed two thirds?"
            (Path(tmp) / "problem.json").write_text(json.dumps(data))
            with self.assertRaisesRegex(Invalid, "hypothesizer.py"):
                Programs(tmp)

    def test_legacy_study_can_be_read_but_not_submitted_as_new_research(self):
        study = ROOT / "problems/census-coverage"
        self.assertEqual(manuscript(study), (study / "REPORT.md").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(Invalid, "hypothesis history"):
            pull_request(study, "FranciscoJBL/lighthouse", digest((study / "problem.json").read_bytes())[:40])

    def test_hypotheses_and_retries_are_distinct(self):
        for bad in (0, True, 21, -1):
            with self.assertRaises(Invalid):
                Limits.parse({"max_hypotheses": bad})
        parent = Scope(config({"limits": {"max_hypotheses": 2, "max_retries": 0}})["limits"])
        child = parent.descend(False, {"max_hypotheses": 15})
        meta = child.descend(True, {"max_hypotheses": 1})
        self.assertEqual(child.cap["max_hypotheses"], 2)
        self.assertEqual(meta.cap["max_hypotheses"], 1)
        self.assertEqual(meta.cap["max_retries"], 0)
        self.assertEqual(trial_id("R", 1), "R.H1")
        self.assertEqual(trial_id("R.H2.M", 2), "R.H2.M.H2")
        self.assertEqual(normalized("Coverage  by\nLINE"), normalized("coverage by line"))

    def test_reconsideration_respects_failure_and_cap(self):
        scope = Scope(config({"limits": {"max_hypotheses": 2}})["limits"])
        for status in ("failed", "unverifiable"):
            failure = Stop(status, "No accepted answer")
            self.assertTrue(reconsider(failure, 1, scope))
            self.assertFalse(reconsider(failure, 2, scope))
        for status in ("error", "exhausted"):
            self.assertFalse(reconsider(Stop(status, status), 1, scope))
        self.assertFalse(reconsider(Stop("unverifiable", "Pinned rule", retry=False), 1, scope))

    def test_distinct_proposal_and_test_required(self):
        proposal = {"hypothesis": "Source files contain only ASCII.", "test": "Find a byte above 127."}
        node = {}
        propose(node, proposal, [])
        with self.assertRaisesRegex(Stop, "Repeated"):
            propose({}, dict(proposal, hypothesis=proposal["hypothesis"].upper() + "  "), [node])
        with self.assertRaises(Invalid):
            propose({}, {"hypothesis": proposal["hypothesis"]}, [node])

    def test_roles_receive_separate_instructions(self):
        cfg = config(json.loads((ROOT / "config/chat.json").read_text()))
        client = Chat(cfg)
        prompts = {k: client.prepare(k, v, {})["messages"][0]["content"]
                   for k, v in cfg["roles"].items()}
        self.assertEqual(len(set(prompts.values())), len(prompts))
        self.assertIn("failures", prompts["hypothesizer"])


class FileTests(unittest.TestCase):
    def test_emit_text_and_exact_binary(self):
        store, node = Attachments(), {"artifacts": []}
        raw = (ROOT / "LICENSE").read_bytes()
        store.capture(node, "builder-1", [{"name": "license.txt", "text": raw.decode()},
                                          {"name": "copy.bin", "base64": base64.b64encode(raw).decode()}])
        for record in node["artifacts"]:
            self.assertEqual(record["sha256"], digest(raw))
            self.assertEqual(store.files["artifacts/builder-1/" + record["name"]], raw)

    def test_no_partial_write_or_collision(self):
        store, node = Attachments(), {"artifacts": []}
        valid = {"name": "README.md", "text": "Lighthouse"}
        for invalid in [{"name": "readme.md", "text": ""}, {"name": "../other", "text": ""},
                        {"name": "bad", "base64": "!"}, {"name": "large", "text": "x" * (MAX_FILE + 1)},
                        {"name": "both", "text": "", "base64": ""}]:
            with self.assertRaises(ValueError):
                store.capture(node, "builder-1", [valid, invalid])
            self.assertEqual((store.files, store.total, node["artifacts"]), ({}, 0, []))
        for name in ("", "/tmp/run", "a/b", "a\\b", ".git", "NUL.py", "x.", "a\x00", "COM1"):
            with self.assertRaises(Invalid):
                filename(name)


class BudgetBoundary(unittest.TestCase):
    """Exercise a deliberate zero-token run without a provider or simulated replies."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "budget-check"
        self.path.mkdir()
        self.out = self.path / "results"
        self.cfg = json.loads((ROOT / "config/chat.json").read_text())
        self.cfg["limits"]["max_tokens"] = 0
        self.goal = {"problem": "Can a model request pass the zero-token admission rule?",
                     "success": "Inspect the ledger before sending a request."}
        self.run_record = asyncio.run(Research(self.cfg, output=self.out).run(self.goal))

    def test_no_hypothesis_can_bypass_budget(self):
        r = self.run_record
        self.assertEqual(r["status"], "exhausted")
        self.assertEqual(r["usage"]["api_calls"], 0)
        self.assertEqual(r["root"]["prior"], [])
        self.assertEqual(r["root"]["id"], "R.H1")
        self.assertIn("Token budget", feedback(r["root"])["reason"])
        self.assertIn("tasks/REPORT.md", task_index(r))
        check_tree(r, self.out)

    def test_extra_files_and_stale_reports(self):
        extra = self.out / "tasks/extra"
        extra.write_bytes(b"")
        with self.assertRaises(Invalid):
            check_tree(self.run_record, self.out)
        extra.unlink()
        (self.out / "tasks/REPORT.md").write_text("Edited")
        with self.assertRaises(Invalid):
            check_tree(self.run_record, self.out)

    def test_reject_changed_files_and_links(self):
        store = Attachments()
        store.capture(self.run_record["root"], "builder-1", [{"name": "LICENSE", "text": (ROOT / "LICENSE").read_text()}])
        copy = self.path / "archive"
        write_tree(self.run_record, copy, store.files)
        check_tree(self.run_record, copy)
        attachment = copy / "tasks/artifacts/builder-1/LICENSE"
        attachment.write_text("edited")
        with self.assertRaises(Invalid):
            check_tree(self.run_record, copy)
        attachment.unlink()
        try:
            attachment.symlink_to(ROOT / "LICENSE")
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(Invalid):
            check_tree(self.run_record, copy)

    def test_negative_report_does_not_claim_success(self):
        (self.path / "problem.json").write_text(json.dumps(self.goal))
        (self.path / "analysis.md").write_text(
            "# Admission check\n\n## Abstract\n\nThe ledger stopped the request.\n\n"
            "## Method\n\nSet max_tokens to zero.\n\n## Results\n\nNo dispatch.\n\n"
            "## Limitations\n\nLocal admission only.\n\n## Sources\n\nLighthouse ledger.\n")
        report = manuscript(self.path)
        self.assertIn("No answer was certified", report)
        (self.path / "REPORT.md").write_text(report)
        revision = digest((ROOT / "LICENSE").read_bytes())[:40]
        body = pull_request(self.path, "FranciscoJBL/lighthouse", revision)
        self.assertIn("Research · exhausted", body)
        self.assertIn(f"/{revision}/problems/budget-check/results/tasks/REPORT.md", body)
        self.assertNotIn("lighthouse replay", body)
