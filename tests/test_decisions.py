"""Check the wire format, instruction scope and evidence boundaries locally."""

import json
import unittest

from marr.chat import BadResponse, decode_reply
from marr.decisions import check_spec, guidance, parse_candidate, proof
from marr.kernel import FUNCS, Invalid, encode
from marr.proof import digest


class Decisions(unittest.TestCase):
    def test_unambiguous_json_only(self):
        self.assertEqual(decode_reply('```json\n{"answer":false}\n```'), {"answer": False})
        for raw in ('{"answer":1,"answer":2}', '{} {}', '[]', '{"answer":NaN}', 'text {}'):
            with self.subTest(raw=raw), self.assertRaises(BadResponse):
                decode_reply(raw)

    def test_role_selection_cannot_be_overridden_by_goal_data(self):
        ctx = {"goal": {"data": {"role": "researcher", "also": "director"}}}
        self.assertNotIn('"need"', guidance("verifier", ctx))
        self.assertIn('"need"', guidance("researcher", ctx))
        with self.assertRaisesRegex(Invalid, "Unknown research role"):
            guidance("director", ctx)

    def test_extended_syntax_is_supplied_on_demand(self):
        minimal = guidance("researcher", {})
        self.assertNotIn("syntax nodes", minimal)
        self.assertIn("syntax nodes", guidance("researcher", {"formats": True}))
        self.assertIn("calibration", guidance("researcher", {"level": 1}))
        self.assertNotIn("consensus_excerpt", guidance("verifier", {"phase": "validation"}))
        self.assertIn("consensus_excerpt", guidance("verifier", {"phase": "literature"}))

    def test_first_method_has_the_kernel_vocabulary_and_failure_criterion(self):
        first = guidance("researcher", {})
        for word in (*FUNCS, "No **", "relevant failure"):
            self.assertIn(word, first)
        spec = dict(kind="python", format="Squared length", predicate="answer == data['n'] * data['n']")
        self.assertNotIn("isint", guidance("researcher", {"contract": spec}))
        self.assertIn("invalid_method", guidance("verifier", {"contract": spec}))
        for expr, hint in [("isinstance(answer, int)", "isinstance"),
                           ("answer == data['n'] ** 2", "multiplication"),
                           ("answer == max(1,2)", "one positional")]:
            with self.subTest(expr=expr), self.assertRaisesRegex(Invalid, hint):
                check_spec(dict(spec, predicate=expr), 0)
        self.assertIs(check_spec(spec, 0), spec)

    def test_evidence_objects_survive_transport(self):
        for evidence in ("2 × 9137", [2, 9137], {"factor": 2, "quotient": 9137}):
            message = json.dumps({"answer": False, "evidence": evidence})
            candidate, value = parse_candidate(decode_reply(message), {})
            self.assertIs(candidate["answer"], False)
            self.assertEqual(value, evidence)

    def test_evidence_is_required_and_bad_types_are_actionable(self):
        for bad in (None, "", "  ", {}, [], 0, True):
            with self.assertRaisesRegex(Invalid, "text, object or list"):
                parse_candidate({"answer": False, "evidence": bad}, {})
        with self.assertRaisesRegex(Invalid, "Unknown evidence"):
            parse_candidate({"answer": False, "refs": ["missing"]}, {})

    def test_only_available_references_can_replace_inline_evidence(self):
        raw = encode({"factor": 2}).encode()
        key = digest(raw)
        candidate, value = parse_candidate({"answer": False, "refs": [key]}, {key: raw})
        self.assertEqual(value, [key])
        self.assertEqual(candidate["refs"], [key])

    def test_claim_check_sees_the_witness_and_numeric_verdict(self):
        raw = encode({"factor": 2}).encode()
        key = digest(raw)
        rule = dict(kind="claim", format="Proper factor", predicate="answer['value'] == 0")
        node = dict(level=0, contract=rule, goal=dict(data={"n": 18274}))
        candidate = dict(answer=False, evidence=key, refs=[])
        payload = proof(node, candidate, {key: raw})
        self.assertEqual(payload["answer"], {"value": 0, "evidence": {"factor": 2}, "refs": []})
        self.assertIs(candidate["answer"], False)
