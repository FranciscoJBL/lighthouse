"""Offline checks against real inputs, the ledger, file system and report generator."""

import asyncio
import base64
import json
from pathlib import Path
import tempfile
import unittest

from marr.artifacts import Attachments, MAX_FILE, filename
from marr.engine import Research
from marr.kernel import Invalid
from marr.paper import manuscript, pull_request
from marr.proof import digest
from marr.replay import checked_findings, replay
from marr.study import Researchers

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "problems" / "census-coverage"


class FileTests(unittest.TestCase):
    def test_emit_text_and_exact_binary(self):
        store, node = Attachments(), {"artifacts": []}
        raw = (ROOT / "LICENSE").read_bytes()
        store.capture(node, "researcher-1", [{"name": "license.txt", "text": raw.decode()},
                                          {"name": "copy.bin", "base64": base64.b64encode(raw).decode()}])
        for record in node["artifacts"]:
            self.assertEqual(record["sha256"], digest(raw))
            self.assertEqual(store.files["artifacts/researcher-1/" + record["name"]], raw)

    def test_no_partial_write_or_collision(self):
        store, node = Attachments(), {"artifacts": []}
        valid = {"name": "README.md", "text": "MARR"}
        for invalid in [{"name": "readme.md", "text": ""}, {"name": "../other", "text": ""},
                        {"name": "bad", "base64": "!"}, {"name": "large", "text": "x" * (MAX_FILE + 1)},
                        {"name": "both", "text": "", "base64": ""}]:
            with self.assertRaises(ValueError):
                store.capture(node, "researcher-1", [valid, invalid])
            self.assertEqual((store.files, store.total, node["artifacts"]), ({}, 0, []))
        for name in ("", "/tmp/run", "a/b", "a\\b", ".git", "NUL.py", "x.", "a\x00", "COM1"):
            with self.assertRaises(Invalid):
                filename(name)


class PublishedStudies(unittest.TestCase):
    def test_replay_and_regenerate_the_three_original_manuscripts(self):
        studies = sorted((ROOT / "problems").glob("*/results/report.json"))
        self.assertGreaterEqual(len(studies), 3)
        for path in studies:
            if json.loads(path.read_text())["version"] != 2:
                continue
            directory = path.parent.parent
            with self.subTest(study=directory.name):
                problem = json.loads((directory / "problem.json").read_text())
                self.assertEqual(replay(problem, path.parent)["status"], "verified")
                self.assertEqual(manuscript(directory), (directory / "REPORT.md").read_text(encoding="utf-8"))
                self.assertIsNotNone(Researchers(directory).published)

    def test_an_old_study_cannot_be_submitted_as_a_new_one(self):
        with self.assertRaisesRegex(Invalid, "research record"):
            pull_request(PUBLISHED, "FranciscoJBL/marr", "a"*40)

    def test_edited_program_does_not_get_the_published_adapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ("builder.py", "reviewer.py", "problem.json"):
                (directory / name).write_bytes((PUBLISHED / name).read_bytes())
            builder = directory / "builder.py"
            builder.write_bytes(builder.read_bytes() + b"\n")
            with self.assertRaisesRegex(Invalid, "Published program changed"):
                Researchers(directory)

    def test_a_partial_v1_pair_never_falls_back_to_an_archived_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for name in ("builder.py", "reviewer.py", "problem.json"):
                (directory / name).write_bytes((PUBLISHED / name).read_bytes())
            (directory / "researcher.py").write_bytes((PUBLISHED / "builder.py").read_bytes())
            with self.assertRaisesRegex(Invalid, "both"):
                Researchers(directory)


class LocalStudy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.out = self.directory / "results"
        self.question = dict(problem="Find the floor of the square root.",
                             success="Show that the next integer has a larger square than n.", data={"n": 18274},
                             contract=dict(kind="python", format="An integer",
                                           predicate="0 <= answer and answer*answer <= data['n'] < (answer+1)*(answer+1)"))
        (self.directory / "problem.json").write_text(json.dumps(self.question))
        self.author = self.directory / "researcher.py"
        self.verifier = self.directory / "verifier.py"
        self.author.write_text("""import json, math, sys
n = json.load(sys.stdin)["goal"]["data"]["n"]
root = math.isqrt(n)
print(json.dumps(dict(answer=root, evidence=[root*root, (root+1)**2])))
""")
        self.verifier.write_text("""import json, sys
ctx = json.load(sys.stdin)
n = ctx["goal"]["data"]["n"]
x = 0
while (x+1)**2 <= n:
    x += 1
print(json.dumps(dict(accept=x == ctx["candidate"]["answer"], reason=f"Enumeration found {x}.")))
""")

    def solve(self, **options):
        agents = Researchers(self.directory)
        engine = Research(agents.settings(), agents=agents, output=self.out, **options)
        return asyncio.run(engine.run(self.question))

    def test_current_programs_receive_full_decision_context(self):
        report = self.solve()
        self.assertEqual(report["version"], 5)
        self.assertEqual(report["status"], "solved")
        self.assertEqual(replay(self.question, self.out)["answer"], 135)
        self.assertEqual(report["settings"]["programs"]["verifier"], digest(self.verifier.read_bytes()))

    def test_identical_programs_are_rejected(self):
        self.verifier.write_bytes(self.author.read_bytes())
        with self.assertRaisesRegex(Invalid, "distinct"):
            Researchers(self.directory)

    def test_program_fingerprint_is_checked_before_each_invocation(self):
        agents = Researchers(self.directory)
        self.author.write_bytes(self.author.read_bytes() + b"\n")
        with self.assertRaisesRegex(Invalid, "changed"):
            agents.ask("researcher", self.author.name, {"goal": self.question})

    def test_replay_rejects_stale_task_reports(self):
        self.solve()
        (self.out / "tasks/REPORT.md").write_text("Changed")
        with self.assertRaisesRegex(Invalid, "Stale"):
            checked_findings(self.out)

    def test_replay_rejects_additional_files(self):
        self.solve()
        (self.out / "tasks/extra").write_text("Untracked")
        with self.assertRaisesRegex(Invalid, "Unexpected"):
            checked_findings(self.out)

    def test_replay_rejects_linked_evidence(self):
        report = self.solve()
        resource = self.out / "knowledge" / report["root"]["candidate"]["evidence"]
        target = self.directory / "source"
        resource.rename(target)
        try:
            resource.symlink_to(target)
        except OSError:
            self.skipTest("Links unavailable on this platform")
        with self.assertRaisesRegex(Invalid, "Linked"):
            checked_findings(self.out)
