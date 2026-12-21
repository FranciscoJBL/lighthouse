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
from marr.kernel import Invalid
from marr.observe import PRIVATE, clean
from marr.study import Census
from marr.onboarding import resource
from marr.watch import Server, page


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "study"
        self.source = json.loads((resource("census") / "problem.json").read_text())

    def investigate(self, mode="full"):
        agents = Census(resource("census"))
        cfg = dict(agents.settings(), trace=mode)
        return asyncio.run(Research(cfg, agents=agents, output=self.out).run(self.source))

    def messages(self):
        trace = (self.out / PRIVATE / "trace.jsonl").read_text().splitlines()
        return [event for event in map(json.loads, trace) if event["type"] == "message"]

    def test_trace_matches_decisions_and_independent_identities(self):
        self.investigate()
        records = self.messages()
        self.assertEqual([e["number"] for e in records], [1, 2, 3, 4])
        self.assertEqual([e["kind"] for e in records], ["request", "reply"] * 2)
        self.assertEqual([e["agent_id"] for e in records], ["researcher-1"]*2 + ["verifier"]*2)
        self.assertEqual(records[0]["receiver"], records[1]["sender"])
        self.assertEqual(records[1]["body"]["answer"], records[2]["body"]["candidate"]["answer"])

    def test_prediction_and_problem_have_separate_verdicts(self):
        self.investigate()
        nodes = json.loads((self.out / "tree.json").read_text())["nodes"]
        self.assertEqual(nodes["R"]["status"], "solved")
        self.assertEqual(nodes["R.H1"]["status"], "test_passed")
        self.assertEqual(nodes["R.H1"]["parent"], "R")

    def test_metadata_mode_and_redaction(self):
        data = {"api_key": "private", "Authorization": "private", "thinking": "private",
                "artifacts": [{"name": "out.csv", "text": "private"}]}
        self.assertNotIn("private", json.dumps(clean(data)))
        self.investigate("metadata")
        self.assertTrue(self.messages())
        self.assertTrue(all(item["body"] is None for item in self.messages()))
        with self.assertRaises(Invalid):
            config({"trace": "debug"})

    def test_inline_script_boundary(self):
        hostile = "</script><script>throw 1</script>"
        body = page(json.dumps({"message": hostile}))
        self.assertNotIn(hostile, body)
        self.assertIn("\\u003c/script", body)

    def test_subject_cannot_self_certify(self):
        with self.assertRaises(Invalid):
            goal(dict(self.source, known_solution={"confidence": "high"}))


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
            self.assertEqual(result["status"], "paused")
            self.assertTrue((out / PRIVATE / "monitor.html").is_file())
            self.assertEqual(json.loads((out / "tree.json").read_text())["status"], "paused")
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
