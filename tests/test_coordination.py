"""Archive reuse, scope and provenance with executable census findings."""

import asyncio
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from marr.coordination import Knowledge, fingerprint, obligation, target_id
from marr.engine import Research
from marr.kernel import Invalid, encode
from marr.onboarding import resource
from marr.replay import checked_findings, replay
from marr.study import Researchers


CENSUS = resource("census")
QUESTION = json.loads((CENSUS / "problem.json").read_text())


class Certificates(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / "results"

    def solve(self, question=QUESTION, **options):
        programs = Researchers(CENSUS)
        engine = Research(programs.settings(), agents=programs, output=self.out, **options)
        return asyncio.run(engine.run(question))

    def test_published_archive_skips_only_construction(self):
        result = self.solve(reuse=[CENSUS / "results"])
        self.assertEqual(result["usage"]["reused"], 1)
        self.assertEqual([c["role"] for c in result["usage"]["local_calls"]], ["verifier"])
        self.assertIn(result["root"]["reuse"]["run"], result["imports"])
        self.assertEqual(replay(QUESTION, self.out)["answer"], result["root"]["answer"])

    def test_new_problem_has_its_own_scope(self):
        knowledge = Knowledge()
        knowledge.load([CENSUS / "results"], [], [])
        original = dict(level=0, goal=QUESTION, contract=QUESTION["contract"])
        changed = dict(original, goal=dict(QUESTION, success=QUESTION["success"] + " Report all ties."))
        self.assertIn(obligation(original), knowledge.certificates)
        self.assertNotIn(obligation(changed), knowledge.certificates)
        with self.assertRaisesRegex(Invalid, "original question"):
            Researchers(CENSUS).arguments("researcher", changed)

    def test_rule_changes_keep_scoped_counterexamples_but_change_obligation(self):
        node = dict(goal=QUESTION, level=0, contract=QUESTION["contract"])
        changed = dict(node, contract=dict(QUESTION["contract"], format="Revised representation"))
        self.assertEqual(target_id(node), target_id(changed))
        self.assertNotEqual(obligation(node), obligation(changed))

    def test_altered_source_cannot_be_imported(self):
        path = self.base / "archive"
        shutil.copytree(CENSUS / "results", path)
        certificate = next((path / "proofs").glob("*.py"))
        certificate.write_bytes(certificate.read_bytes() + b"\n")
        with self.assertRaises(Invalid):
            self.solve(reuse=[path])
        self.assertFalse(self.out.exists())

    def test_detached_review_cannot_be_reattached_with_a_new_digest(self):
        result = self.solve()
        result["root"]["attempts"][0]["review"]["binding"] = fingerprint(QUESTION)
        del result["digest"]
        result["digest"] = fingerprint(result)
        (self.out / "report.json").write_text(encode(result))
        with self.assertRaisesRegex(Invalid, "Review detached"):
            replay(QUESTION, self.out)

    def test_replay_checks_the_findings_inventory(self):
        self.solve()
        (self.out / "findings.json").write_text("{}")
        with self.assertRaisesRegex(Invalid, "Changed findings"):
            checked_findings(self.out)

    def test_bad_regression_digest_is_rejected(self):
        knowledge = Knowledge()
        node = dict(goal=QUESTION, level=0)
        answer = json.loads((CENSUS / "results/report.json").read_text())["root"]["audits"][-1]["probes"][0]["answer"]
        case = knowledge.record(dict(node, id="R"), answer, "Boundary case from the census audit")
        row = knowledge.negatives[case]
        path = self.base / "negatives.json"
        path.write_text(encode([dict(row, answer=QUESTION["data"])]))
        with self.assertRaisesRegex(Invalid, "Invalid regression"):
            Knowledge().load([], [path], [])

    def test_unknown_dispute_cannot_waive_a_regression(self):
        with self.assertRaisesRegex(Invalid, "Dispute"):
            Knowledge().load([], [], [fingerprint(QUESTION)])
