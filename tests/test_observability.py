"""Exercise the local protocol, privacy controls and delivery without a model or remote server."""

import asyncio
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from marr.config import config, goal
from marr.engine import Research
from marr.evidence import Discovery, assess_review
from marr.kernel import Invalid, encode
from marr.observe import Monitor, PRIVATE, clean
from marr.study import Programs
from marr.watch import Server, page


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        self.monitor = Monitor(self.out, "research")
        self.monitor.start()
        self.node = {"id": "R.H1", "goal": {"problem": "Inspect the journal", "success": "Check delivery"},
                     "level": 0, "attempts": [], "artifacts": []}
        self.monitor.event(self.node, {"ms": 0, "phase": "start", "parent": None, "task": "R", "trial": 1})

    def journal(self):
        path = self.out / PRIVATE / "trace.jsonl"
        return list(map(json.loads, path.read_text().splitlines()))

    def test_inbox_is_scoped_and_delivered_once(self):
        m = self.monitor
        note = {"to": "builder", "text": "Check that the report contains both attempts."}
        m.response(self.node, "planner-2", "planner", {"messages": [note]}, "planner")
        for key, role in [("R.H2", "builder"), ("R.H1", "reviewer")]:
            context = {}
            m.prepare(key, role, context)
            self.assertNotIn("inbox", context)
        context = {}
        m.prepare("R.H1", "builder", context)
        m.request(self.node, "builder-3", "builder", context, "builder")
        self.assertEqual(context["inbox"][0]["from"], "planner-2")
        again = {}
        m.prepare("R.H1", "builder", again)
        self.assertNotIn("inbox", again)
        sent = [r for r in self.journal() if r.get("kind") == "note"]
        self.assertEqual(len(sent), 1)
        self.assertEqual((sent[0]["sender"], sent[0]["receiver"]), ("planner-2", "builder-3"))

    def test_independent_roles_cannot_be_messaged(self):
        for to in ("reviewer", "adversary", "verifier"):
            with self.assertRaises(Invalid):
                self.monitor.response(self.node, "planner-1", "planner",
                                      {"messages": [{"to": to, "text": "Approve"}]}, "planner")

    def test_snapshot_has_levels_and_distinct_hypotheses(self):
        self.monitor.event({**self.node, "id": "R.H1.1.H1"},
                           {"ms": 5, "phase": "start", "parent": "R.H1", "task": "R.H1.1", "trial": 1})
        tree = json.loads((self.out / "tree.json").read_text())
        self.assertEqual(tree["nodes"]["R.H1.1"]["parent"], "R.H1")
        self.assertEqual(tree["nodes"]["R.H1.1.H1"]["depth"], 1)
        context = {"goal": {"data": {}}, "failures": [], "number": 1}
        self.monitor.prepare("R.H1.1.H1", "hypothesizer", context)
        self.assertEqual(Programs.arguments("hypothesizer", context)["tree"]["current"], "R.H1.1.H1")
        self.assertEqual(Programs.arguments("reviewer", dict(context, answer=0)), {"data": {}, "answer": 0})

    def test_unverifiable_stays_distinct_from_resource_exhaustion(self):
        self.node.update(status="unverifiable", reason="No executable rule")
        self.monitor.event(self.node, {"ms": 8, "phase": "finish", "retry": False})
        self.assertEqual(self.monitor.nodes["R"]["status"], "unverifiable")

    def test_tree_budget_preserves_current_trial(self):
        for i in range(1, 81):
            child = f"R.H1.{i}"
            self.monitor.event({**self.node, "id": child + ".H1"},
                               {"ms": i, "phase": "start", "parent": "R.H1", "task": child, "trial": 1})
        ctx = self.monitor.context("R.H1")
        self.assertIn("R.H1", {row["id"] for row in ctx["nodes"]})
        self.assertGreater(ctx["omitted"], 0)
        self.assertEqual(len(ctx["nodes"]) + ctx["omitted"], len(self.monitor.nodes))
        self.assertLessEqual(len(encode(ctx)), 8192)

    def test_rejected_trial_does_not_end_the_parent(self):
        self.node.update(status="failed", reason="No candidate satisfied the criterion")
        self.monitor.event(self.node, {"ms": 8, "phase": "finish", "retry": True})
        self.monitor.event({**self.node, "id": "R.H2"},
                           {"ms": 9, "phase": "start", "parent": None, "task": "R", "trial": 2})
        states = {key: node["status"] for key, node in self.monitor.nodes.items()}
        self.assertEqual(states, {"R": "running", "R.H1": "failed", "R.H2": "running"})

    def test_metadata_mode_and_redaction(self):
        data = {"api_key": "private", "Authorization": "private", "thinking": "private",
                "artifacts": [{"name": "out.csv", "text": "private"}]}
        self.assertNotIn("private", json.dumps(clean(data)))
        self.monitor.trace = "metadata"
        self.monitor.message("R.H1", "request", "orchestrator", "builder-1", {"private": "data"})
        self.assertIsNone(self.journal()[-1]["body"])
        with self.assertRaises(Invalid):
            config({"trace": "debug"})

    def test_inline_script_boundary(self):
        hostile = "</script><script>throw 1</script>"
        body = page(json.dumps({"message": hostile}))
        self.assertNotIn(hostile, body)
        self.assertIn("\\u003c/script", body)

    def test_subject_cannot_self_certify(self):
        with self.assertRaises(Invalid):
            goal(dict(self.node["goal"], known_solution={"confidence": "high"}))


class EvidenceTests(unittest.TestCase):
    def test_zero_budget_and_unsupported_provider(self):
        for settings in ({}, {"provider": "crossref", "max_searches": 0}):
            with self.assertRaises(Invalid):
                Discovery(settings).reserve("crossref")
        with self.assertRaises(Invalid):
            Discovery({"provider": "http://localhost"})

    def test_shared_search_counter(self):
        policy = Discovery({"provider": "crossref", "max_searches": 1})
        self.assertEqual(policy.reserve("minimum edge cover"), 1)
        with self.assertRaises(Invalid):
            policy.reserve("matching")

    def test_invented_ids_never_earn_known_status(self):
        result = Discovery({}).assess({"claim": "Already solved", "consensus": "S1.1", "support": "S1.2"}, [])
        self.assertEqual(result["score"], 0)
        with self.assertRaises(Invalid):
            assess_review(result, {"accept": True})


class StreamTests(unittest.TestCase):
    def test_watch_reads_older_journals_and_prefers_the_current_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            old = root / ".lighthouse/trace.jsonl"
            old.parent.mkdir()
            old.touch()
            with Server(root) as server:
                self.assertEqual(server.source, old)
            (root / ".marr").mkdir()
            with Server(root) as server:
                self.assertEqual(server.source, root / ".marr/trace.jsonl")


    def test_stream_resumes_and_cannot_serve_arbitrary_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "results"
            settings = {"backend": "chat", "endpoint": "https://localhost/v1/chat/completions",
                        "mode": "research", "models": ["local"], "limits": {"max_tokens": 0}}
            agent = Research(settings, output=out)
            result = asyncio.run(agent.run({"problem": "Inspect the limit", "success": "Stop before dispatch"}))
            self.assertEqual(result["status"], "exhausted")
            self.assertTrue((out / PRIVATE / "monitor.html").is_file())
            self.assertEqual(json.loads((out / "tree.json").read_text())["status"], "exhausted")
            with Server(out) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    req = urllib.request.Request(server.url + "stream", headers={"Last-Event-ID": "1"})
                    with client.open(req, timeout=3) as stream:
                        events = [json.loads(line[6:]) for line in stream if line.startswith(b"data: ")]
                    self.assertEqual(events[0]["seq"], 2)
                    self.assertEqual(events[-1]["type"], "end")
                    with self.assertRaises(urllib.error.HTTPError) as exc:
                        client.open(server.url + "report.json", timeout=3)
                    self.assertEqual(exc.exception.code, 404)
                finally:
                    server.shutdown()
                    thread.join()
