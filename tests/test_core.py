"""Exercise the real kernel, compiler, verifier, accounting, and configuration code."""

import asyncio
import unittest
from marr.config import Limits, config, Exhausted
from marr.engine import Research
from marr.kernel import Invalid, contract, verify
from marr.meter import Ledger
from marr.proof import Compiler, Verifier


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
        self.assertEqual(result["status"], "paused")
        self.assertEqual(result["usage"]["api_calls"], 0)

    def test_no_default_provider(self):
        with self.assertRaises(Invalid):
            Research()

    def test_concurrent_reservations_use_one_allowance(self):
        ledger = Ledger(config({"limits": {"max_tokens": 1000}}))
        request = {"max_completion_tokens": 100}
        first, second = ledger.reserve(request), ledger.reserve(request)
        with self.assertRaises(Exhausted):
            ledger.reserve(request)
        ledger.settle(first, "local", "researcher-1", {"prompt_tokens": 12, "completion_tokens": 10})
        self.assertEqual(ledger.available(), ledger.limit - 22 - sum(second))
        ledger.reserve(request)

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
            config({"backend": "chat", "models": ["one"], "limits": {"max_tokens": 0}, "distinct_reviewer_model": True})
        with self.assertRaises(Invalid):
            config({"models": ["one"], "roles": {"verifier": "two"}})
