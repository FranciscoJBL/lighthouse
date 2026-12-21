"""Real finite computations exercise v1 without provider traffic."""

import asyncio
import json
from math import comb, isqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from marr.config import Exhausted
from marr.coordination import fingerprint
from marr.engine import Research
from marr.kernel import Invalid, encode
from marr.paper import manuscript, pull_request
from marr.replay import checked_findings, replay


PRIME = dict(problem="Is the input prime?", success="Establish whether it has a proper divisor.",
             data={"n": 18274})
DIVISOR = dict(kind="claim", format="Boolean with a proper factor",
               predicate="answer['value'] == 0 and 1 < answer['evidence']['factor'] < data['n'] "
                         "and data['n'] % answer['evidence']['factor'] == 0")


class Factorization:
    offline = True

    def __init__(self, discover=False, enumerate_to=None):
        self.discover = discover
        self.enumerate_to = enumerate_to

    def ask(self, role, model, ctx):
        n = ctx["goal"]["data"]["n"]
        if role == "verifier":
            if self.enumerate_to is not None and isqrt(n) > self.enumerate_to:
                raise Exhausted("Trial division exceeds authorized work")
            divisors = [d for d in range(2, isqrt(n)+1) if n % d == 0]
            c = ctx["candidate"]
            if ctx["level"]:
                return dict(accept=bool(divisors) and c["answer"] == DIVISOR,
                            reason="A nontrivial divisor proves compositeness by definition.")
            return dict(accept=c["answer"] is False and c["evidence"]["factor"] in divisors,
                        reason=f"Independent trial division up to {isqrt(n)} found {divisors}.")
        if ctx["level"]:
            cases = [dict(data={"n": n}, answer={"value": 0, "evidence": {"factor": d}, "refs": []},
                          expected=1 < d < n and n % d == 0) for d in (2, 1, n-1)]
            return dict(answer=DIVISOR, evidence=cases,
                        contract=dict(kind="calibration", format="Divisibility check", cases=cases))
        if n <= 2 or n % 2:
            return {"dead_end": "Parity gives no proper divisor."}
        result = dict(answer=False, evidence={"factor": 2, "quotient": n//2},
                      artifacts=[dict(name="product.txt", text=f"2 * {n//2} = {n}")])
        if self.discover:
            result.update(need=[dict(purpose="validation", why="Check a proper factor certificate.")])
        elif "contract" not in ctx:
            result.update(contract=DIVISOR)
        return result


class FactorCertificate(Factorization):
    """Keep the computed factors while adapting a Python type guard to the kernel."""

    def ask(self, role, model, ctx):
        if role == "verifier":
            return super().ask(role, model, ctx)
        if "repair" in ctx:
            rule = ctx["rejected"]["contract"]
            return dict(contract=dict(rule, predicate=rule["predicate"].replace(
                "isinstance(answer['value'], int)", "isint(answer['value'])")))
        result = super().ask(role, model, ctx)
        result["evidence"]["multiples"] = [2*i for i in range(1200)]
        result["contract"] = dict(DIVISOR, predicate="isinstance(answer['value'], int) and " + DIVISOR["predicate"])
        return result


class Triangular:
    """Sum the first n positive integers. Check the series in slices and the sum by pairing."""
    offline = True

    def ask(self, role, model, ctx):
        n = ctx["goal"]["data"]["n"]
        if role == "researcher":
            terms = list(range(1, n+1))
            return dict(answer=sum(terms), evidence=terms,
                        contract=dict(kind="python", format="Triangular number",
                                      predicate="2 * answer == data['n'] * (data['n']+1)"))
        candidate = ctx["candidate"]
        part = ctx.get("resource")
        if not part:
            return dict(read=candidate["evidence_id"], note="Check the ordered series.")
        start, end = part["offset"], part["next_offset"]
        if start:
            assert ctx["previous_resources"][0]["next_offset"] == start
        assert ctx["note"] == "Check the ordered series."
        expected = encode(list(range(1, n+1)))
        if part["text"] != expected[start:end] or part["size"] != len(expected):
            return dict(accept=False, reason="Incorrect terms.")
        if end < len(expected):
            return dict(read=part["id"], offset=end)
        return dict(accept=candidate["answer"] == n*(n+1)//2, reason="Checked terms and paired endpoints.")


class CompactWitness(Factorization):
    """Move a large factor table outside a claim and keep the original decision."""
    def ask(self, role, model, ctx):
        if role == "verifier":
            return super().ask(role, model, ctx)
        if "repair" in ctx:
            return dict(evidence={"factor": 2}, refs=[ctx["candidate"]["evidence_id"]])
        result = super().ask(role, model, ctx)
        result["evidence"]["table"] = "\n".join(f"{n} {n%2}" for n in range(4096))
        return result


class Challenge(Factorization):
    """Challenge a one-sided verdict with the trivial factor and seek an adequate test."""

    def ask(self, role, model, ctx):
        if ctx["level"]:
            if role == "researcher":
                self.target = ctx["target_candidate"]
            return super().ask(role, model, ctx)
        if role == "verifier":
            from marr.decisions import lower
            from marr.kernel import verify
            test = verify(dict(level=0, data=ctx["goal"]["data"], contract=lower(ctx["contract"], 0),
                               answer=dict(value=0, evidence={"factor": 1}, refs=[])))
            if test["accepted"]:
                return dict(accept=False, invalid_method=True, reason="The trivial factor 1 also passes.")
            return super().ask(role, model, ctx)
        if "rejected" in ctx:
            return dict(need=[dict(purpose="validation", why="Exclude trivial factors.")])
        result = super().ask(role, model, ctx)
        result["contract"] = dict(DIVISOR, predicate="answer['value'] == 0")
        return result


class Fibonacci:
    offline = True

    @staticmethod
    def problem(n):
        return dict(problem="Compute Fibonacci F(n) with F(0)=0 and F(1)=1.",
                    success="Give the exact integer.", data={"n": n})

    def ask(self, role, model, ctx):
        n = ctx["goal"]["data"]["n"]
        if role == "verifier":
            total = sum(comb(n-k-1, k) for k in range((n+1)//2))
            return dict(accept=ctx["candidate"]["answer"] == total,
                        reason=f"Counting tilings of length {n-1} by binomial coefficients gives {total}.")
        if n < 2:
            return dict(answer=n, evidence="Initial condition",
                        contract=dict(kind="python", format="Integer", predicate="answer == data['n']"))
        if not ctx["dependencies"]:
            return dict(need=[dict(self.problem(i), why=f"Recurrence needs F({i}).") for i in (n-1, n-2)])
        terms = [child["answer"] for child in ctx["dependencies"]]
        return dict(answer=sum(terms), evidence=terms, refs=[c["references"][0] for c in ctx["dependencies"]],
                    contract=dict(kind="claim", format="Sum of predecessors",
                                  predicate="answer['value'] == sum(answer['evidence'])"))


class SquareRoot:
    offline = True

    def ask(self, role, model, ctx):
        n = ctx["goal"]["data"]["n"]
        if role == "verifier":
            c = ctx["candidate"]
            if "resource" not in ctx:
                return dict(read=c["evidence_id"])
            factors = json.loads(ctx["resource"]["text"])
            return dict(accept=c["answer"] == isqrt(n) and factors[-1] == n,
                        reason="Integer square root checked independently against the input.")
        prior = ctx.get("candidate", {}).get("answer", n)
        x = (prior + n//prior)//2
        return dict(hypothesis="The integer square root is even.", check="answer % 2 == 0",
                    answer=x, evidence=list(range(n+1)),
                    contract=dict(kind="python", format="Floor of square root",
                                  predicate="answer * answer <= data['n'] < (answer+1) * (answer+1)"))


class OddFactors(Factorization):
    """Try parity before investing in an odd divisor search."""

    def ask(self, role, model, ctx):
        if role == "verifier" or ctx["id"] != "R":
            return super().ask(role, model, ctx)
        if not ctx["dependencies"]:
            return dict(need=[dict(problem="Can parity establish compositeness?", success="Give a factor of two.",
                                   why="Look for a short certificate.")])
        n = ctx["goal"]["data"]["n"]
        for factor in range(3, isqrt(n)+1, 2):
            if n % factor == 0:
                return dict(answer=False, evidence={"factor": factor}, contract=DIVISOR)
        return dict(dead_end="No proper odd divisor found.")


class Division:
    """Euclidean division with a scalar remainder normalized when the transport requires it."""
    offline = True

    def ask(self, role, model, ctx):
        data = ctx["goal"]["data"]
        if role == "verifier":
            q = ctx["candidate"]["answer"]
            r = ctx["candidate"]["evidence"]["remainder"]
            product = q * data["divisor"]
            return dict(accept=product+r == data["n"] and 0 <= r < data["divisor"],
                        reason=f"Reconstruction gives {product}+{r} with a bounded remainder.")
        if "repair" in ctx:
            return {**ctx["rejected"], "evidence": {"remainder": ctx["rejected"]["evidence"]}}
        quotient, remainder = divmod(data["n"], data["divisor"])
        return dict(answer=quotient, evidence=remainder)


class Bounds:
    """Find the maximal integer under a square bound and test uniqueness."""
    offline = True

    def ask(self, role, model, ctx):
        n = ctx["goal"]["data"]["n"]
        if role == "verifier":
            from marr.kernel import verify
            witness = ctx["candidate"]["answer"]
            predecessor = witness - 1
            verdict = verify(dict(contract=ctx["contract"], level=0, data={"n": n}, answer=predecessor))
            if verdict["accepted"]:
                return dict(accept=False, reason=f"{predecessor} also passes. Check maximality.",
                            counterexample=predecessor, invalid_method=True)
            return dict(accept=isqrt(n) == witness, reason="Independent integer square root and predecessor check.")
        if any(event["phase"] == "review" for event in ctx["recent"]):
            predicate = "answer >= 0 and answer * answer <= data['n'] < (answer+1) * (answer+1)"
        else:
            predicate = "answer >= 0 and answer * answer <= data['n']"
        value = max(i for i in range(n+1) if i*i <= n)
        return dict(answer=value, evidence=[value*value, (value+1)**2],
                    contract=dict(kind="python", format="Integer", predicate=predicate))


class Problems(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.path = self.dir / "results"

    def solve(self, agents, problem=PRIME, output=None, **kw):
        return asyncio.run(Research(agents=agents, output=output or self.path, **kw).run(problem))

    def test_direct_negative_no_hypothesis_or_director(self):
        result = self.solve(Factorization())
        self.assertEqual(result["status"], "solved")
        self.assertEqual(result["usage"]["subagents"], 2)
        self.assertEqual(result["root"]["hypotheses"], [])
        self.assertIs(replay(PRIME, self.path)["answer"], False)
        self.assertEqual(result["usage"]["total_tokens"], 0)
        self.assertEqual(result["usage"]["agents"], 2)
        blob = self.path / "knowledge" / result["root"]["candidate"]["evidence"]
        blob.write_bytes(b"{}")
        with self.assertRaisesRegex(Invalid, "Changed evidence"):
            replay(PRIME, self.path)

    def test_validation_is_a_problem_and_method_can_be_reused(self):
        r = self.solve(Factorization(discover=True))
        self.assertEqual(r["status"], "solved")
        self.assertEqual(r["root"]["origin"], "dependency")
        self.assertEqual(r["usage"]["subagents"], 4)
        self.assertEqual(len(checked_findings(self.path)[1]["methods"]), 1)
        second = self.dir / "second"
        again = self.solve(Factorization(), output=second, reuse_methods=[self.path], reuse=[self.path])
        self.assertEqual(again["usage"]["subagents"], 1)
        self.assertEqual(again["root"]["origin"], "import")
        self.assertIs(replay(PRIME, second)["answer"], False)

    def test_contract_only_repair_preserves_large_evidence_and_artifacts(self):
        r = self.solve(FactorCertificate())
        self.assertIs(replay(PRIME, self.path)["answer"], False)
        self.assertEqual(r["usage"]["subagents"], 3)
        self.assertEqual(len(r["root"]["artifacts"]), 1)
        self.assertIn("isinstance", r["root"]["history"][1]["reason"])
        expected = dict(factor=2, quotient=9137, multiples=[2*i for i in range(1200)])
        self.assertEqual(r["root"]["candidate"]["evidence"], fingerprint(expected))
        self.assertGreater((self.path / "knowledge" / r["root"]["candidate"]["evidence"]).stat().st_size, 4096)

    def test_reads_keep_recent_context_and_the_complete_original(self):
        problem = dict(problem="Sum the first n positive integers.", success="Give the exact sum.", data={"n": 1500})
        r = self.solve(Triangular(), problem, settings={"limits": {"evidence_bytes": 1024}})
        self.assertEqual(replay(problem, self.path)["answer"], 1500*1501//2)
        self.assertGreater(r["usage"]["subagents"], 4)
        blob = self.path / "knowledge" / r["root"]["candidate"]["evidence"]
        self.assertEqual(json.loads(blob.read_text()), list(range(1, 1501)))

    def test_oversized_witness_can_be_compacted_without_resending_the_verdict(self):
        r = self.solve(CompactWitness())
        self.assertIs(replay(PRIME, self.path)["answer"], False)
        self.assertEqual(r["usage"]["repairs"], 1)
        self.assertIn("16384", r["root"]["history"][1]["reason"])
        ref, = r["root"]["candidate"]["refs"]
        self.assertGreater((self.path / "knowledge" / ref).stat().st_size, 16384)
        self.assertEqual(r["root"]["contract"], DIVISOR)

    def test_challenged_check_becomes_a_dependency_without_resolving_the_parent_again(self):
        agents = Challenge()
        r = self.solve(agents)
        self.assertIs(replay(PRIME, self.path)["answer"], False)
        self.assertEqual(agents.target["evidence"]["factor"], 2)
        first, second = r["root"]["attempts"]
        self.assertTrue(first["passed"])
        self.assertFalse(first["review"]["accept"])
        self.assertTrue(second["review"]["accept"])
        self.assertEqual(first["candidate"], second["candidate"])
        self.assertEqual(r["root"]["origin"], "dependency")
        self.assertEqual(r["usage"]["subagents"], 6)

    def test_shared_problems_are_validated_once(self):
        r = self.solve(Fibonacci(), Fibonacci.problem(8))
        self.assertEqual(len(r["problems"]), 9)
        self.assertTrue(any(len(n["parents"]) > 1 for n in r["problems"].values()))
        self.assertEqual(len(checked_findings(self.path)[1]["witnesses"]), 9)
        self.assertEqual(replay(Fibonacci.problem(8), self.path)["answer"], 21)

    def test_pause_and_resume_without_repeating_a_paid_stage(self):
        r = self.solve(Factorization(enumerate_to=5))
        self.assertEqual(r["status"], "paused")
        self.assertEqual(r["root"]["next"], "verifying")
        self.assertFalse(checked_findings(self.path)[1]["witnesses"])
        out = self.dir / "resumed"
        result = self.solve(Factorization(), output=out, resume=self.path)
        self.assertEqual(result["round"], 2)
        self.assertEqual(result["usage"]["subagents"], 1)
        self.assertEqual(result["previous"][0]["digest"], r["digest"])
        self.assertIs(replay(PRIME, out)["answer"], False)
        self.assertEqual(checked_findings(self.path)[0]["status"], "paused")

    def test_dead_end_is_local_to_a_method(self):
        problem = dict(PRIME, data={"n": 91})
        r = self.solve(Factorization(), problem)
        self.assertEqual(r["status"], "dead_end")
        self.assertNotIn("answer", r["root"])
        self.assertFalse(checked_findings(self.path)[1]["witnesses"])

    def test_failed_child_does_not_become_a_premise_or_end_the_parent(self):
        p = dict(PRIME, data={"n": 91})
        r = self.solve(OddFactors(), p)
        self.assertEqual(r["problems"]["P1"]["status"], "dead_end")
        self.assertEqual(r["findings"]["witnesses"][0]["dependencies"], [])
        self.assertIs(replay(p, self.path)["answer"], False)

    def test_cycle_prevention_does_not_attach_a_partial_batch(self):
        engine = Research(agents=Fibonacci())
        asyncio.run(engine.run(Fibonacci.problem(2)))
        root = engine.nodes["R"]
        before = set(engine.nodes)
        with self.assertRaisesRegex(Invalid, "Circular"):
            engine.attach(root, [dict(Fibonacci.problem(5), why="Alternative recurrence."),
                                 dict(root["goal"], why="The requested term itself.")])
        self.assertEqual(set(engine.nodes), before)

    def test_numerical_refinement_until_valid_and_read_evidence(self):
        p = dict(problem="Compute the floor of the square root.", success="Exact integer", data={"n": 529})
        r = self.solve(SquareRoot(), p)
        self.assertEqual(replay(p, self.path)["answer"], 23)
        self.assertEqual(r["root"]["hypotheses"][-1]["outcome"], "test_failed")
        attempts = r["root"]["attempts"]
        self.assertGreater(len(attempts), 3)
        self.assertTrue(all(not a["passed"] and "review" not in a for a in attempts[:-1]))
        self.assertEqual(r["usage"]["subagents"], len(attempts)+2)

    def test_correction_returns_to_the_author(self):
        p = dict(problem="Compute the integer quotient.", success="Establish Euclidean division.",
                 data={"n": 18274, "divisor": 11},
                 contract=dict(kind="python", format="Quotient", predicate="answer == data['n']//data['divisor']"))
        r = self.solve(Division(), p)
        self.assertEqual(replay(p, self.path)["answer"], 18274//11)
        calls = r["usage"]["local_calls"]
        self.assertEqual(r["usage"]["repairs"], 1)
        self.assertTrue(calls[1]["repair"])
        self.assertEqual(calls[0]["agent_id"], calls[1]["agent_id"])
        self.assertNotEqual(calls[1]["agent_id"], calls[2]["agent_id"])

    def test_false_positive_withdraws_method_and_checks_regression(self):
        p = dict(problem="Find the greatest integer with square at most n.", success="Prove maximality.",
                 data={"n": 78})
        r = self.solve(Bounds(), p)
        self.assertEqual(replay(p, self.path)["answer"], isqrt(78))
        self.assertEqual(r["regressions"][0]["answer"], isqrt(78)-1)
        self.assertEqual([a["review"]["accept"] for a in r["root"]["attempts"]], [False, True])

    def test_checkpoint_cannot_promote_a_pending_decision(self):
        r = self.solve(Factorization(enumerate_to=5))
        r["root"]["next"] = "solved"
        del r["digest"]
        r["digest"] = fingerprint(r)
        (self.path / "report.json").write_text(encode(r))
        with self.assertRaisesRegex(Invalid, "pending decision"):
            self.solve(Factorization(), output=self.dir / "new", resume=self.path)

    def test_zero_authority_does_not_dispatch(self):
        settings = dict(backend="plan", models=["codex"], limits={"max_tokens": 0},
                        plan_budget={"tokens_only": True})
        r = self.solve(None, settings=settings)
        self.assertEqual(r["status"], "paused")
        self.assertEqual(r["usage"]["subagents"], 0)
        self.assertEqual(checked_findings(self.path)[0]["status"], "paused")
        for key in ("max_retries", "max_depth", "max_subagents", "max_meta_depth",
                    "max_hypotheses", "max_subdivisions", "max_repairs"):
            with self.assertRaises(Invalid):
                Research({"limits": {key: 1}}, Factorization())

    def test_paper_and_review_link_to_subcases(self):
        directory = self.dir / "factorization"
        self.solve(Factorization(discover=True), output=directory / "results")
        (directory / "problem.json").write_text(encode(PRIME))
        (directory / "analysis.md").write_text(
            "# Parity\n\n## Abstract\nTest compositeness.\n\n## Method\nDivide by two.\n\n"
            "## Results\n18274 = 2 × 9137.\n\n## Limitations\nOnly even inputs above two.\n\n"
            "## Sources\nInteger arithmetic.\n")
        (directory / "REPORT.md").write_text(manuscript(directory))
        body = pull_request(directory, "FranciscoJBL/marr", "a"*40)
        self.assertIn("subcases/P1/REPORT.md", body)
        self.assertIn("product.txt", body)
        self.assertIn("marr replay", body)
