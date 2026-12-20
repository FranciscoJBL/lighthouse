"""Exercise the real kernel, compiler, verifier, accounting, and configuration code."""

import asyncio
import unittest
from lighthouse.config import Limits, Scope, config, Exhausted
from lighthouse.engine import Research
from lighthouse.kernel import Invalid, contract, verify
from lighthouse.meter import Ledger
from lighthouse.proof import Compiler, Verifier


def predicate(expr):
    return {"kind": "python", "format": "integer", "predicate": expr}


def proof(expr, x):
    return {"contract": predicate(expr), "level": 0, "data": {}, "answer": x}


class KernelTests(unittest.TestCase):
    def test_exact_arithmetic_and_quantifiers(self):
        for n in range(101):
            self.assertTrue(verify(proof("2 * sum(range(answer+1)) == answer * (answer+1)", n))["accepted"])

    def test_false_result_is_not_compilation_failure(self):
        p = proof("answer < 0", 0)
        code = Compiler().build(p)
        self.assertFalse(Verifier().check(p, code)[0])

    def test_wrong_certificate_cannot_run(self):
        p = proof("answer >= 0", 0)
        code = Compiler().build(p)
        self.assertTrue(Verifier().check(p, code)[0])
        self.assertFalse(Verifier().check(p, code + b"\n")[0])

    def test_non_boolean_result(self):
        self.assertFalse(verify(proof("answer", 1))["accepted"])

    def test_invalid_values(self):
        for x in [True, 1.5, None, 2**4096]:
            self.assertFalse(verify(proof("answer == answer", x))["accepted"])

    def test_disallowed_syntax(self):
        for expr in ["True", "answer.__class__", "open(answer)", "answer**3 == 8", "answer or unknown"]:
            with self.assertRaises(Invalid):
                contract(predicate(expr), 0)

    def test_program_step_cap(self):
        self.assertFalse(verify(proof("all(x>=0 for x in range(answer))", 100000))["accepted"])

    def test_calibration_rejects_an_error_instead_of_false(self):
        cases = [{"data": {}, "answer": n, "expected": bool(n)} for n in (1, 0)]
        c = {"kind": "calibration", "format": "predicate", "cases": cases}
        for expr, expected in [("answer != 0", True), ("1//answer == 1", False)]:
            self.assertEqual(verify({"contract": c, "level": 1, "data": {}, "answer": predicate(expr)})["accepted"], expected)

    def test_calibration_needs_two_signs(self):
        cases = [{"data": {}, "answer": n, "expected": True} for n in (1, 2)]
        with self.assertRaises(Invalid):
            contract({"kind": "calibration", "format": "predicate", "cases": cases}, 1)


class AccountingTests(unittest.TestCase):
    def test_limit_validation(self):
        for value in (-1, True, "10"):
            with self.assertRaises(Invalid):
                Limits.parse({"max_tokens": value})

    def test_zero_admission_precedes_dispatch(self):
        job = Research({"backend": "chat", "endpoint": "https://localhost/v1/chat/completions",
                        "models": ["local"], "limits": {"max_tokens": 0}})
        result = asyncio.run(job.run({"problem": "Read the token budget.", "success": "Block dispatch."}))
        self.assertEqual(result["status"], "exhausted")
        self.assertEqual(result["usage"]["api_calls"], 0)

    def test_no_default_provider(self):
        with self.assertRaises(Invalid):
            Research()

    def test_shared_quota(self):
        parent = Scope(config({"limits": {"max_subagents": 2}})["limits"])
        left, right = parent.descend(False, {}), parent.descend(False, {"max_subagents": 100})
        left.reserve("max_subagents")
        right.reserve("max_subagents")
        with self.assertRaises(Exhausted):
            left.reserve("max_subagents")

    def test_reservations_and_cache_rates(self):
        m = Ledger(config({"limits": {"max_tokens": 1000},
                           "prices": {"local": {"input": 2, "cached": 0.5, "output": 6}}}))
        req = {"max_completion_tokens": 400}
        ticket = m.reserve(req)
        with self.assertRaises(Exhausted):
            m.reserve(req)
        m.settle(ticket, "local", "a", {"prompt_tokens": 100, "completion_tokens": 20,
                                      "prompt_tokens_details": {"cached_tokens": 40}})
        self.assertEqual(m.summary()["cost_usd"], "0.000260000000")
        self.assertEqual(m.summary()["total_tokens"], 120)

    def test_unknown_usage_stops_dispatch(self):
        m = Ledger(config({}))
        req = {"max_completion_tokens": 400}
        m.settle(m.reserve(req), "local", "b", None)
        with self.assertRaises(Exhausted):
            m.reserve(req)
        self.assertIsNone(m.summary()["cost_usd"])

    def test_role_policy(self):
        with self.assertRaises(Invalid):
            config({"backend": "chat", "models": ["one"], "distinct_reviewer_model": True})
        with self.assertRaises(Invalid):
            config({"models": ["one"], "roles": {"adversary": "two"}})
