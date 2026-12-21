# Finding a way to check a claim

A validation method answers a question about evidence. How would a program distinguish a valid answer from a plausible failure? The investigator can supply that method directly or ask another problem to find one. A method problem can ask for its own validation. The same researcher and verifier protocol applies at each level.

A calibration tests a proposed method on positive cases and relevant negatives. Exceptions are inconclusive. Passing examples alone cannot prove the method captures the original question. The independent verifier must judge scope, assumptions and false positives. Each accepted method survives as a finding even if the parent never finishes.

## Inspect a run

```sh
marr findings RESULTS
marr replay PROBLEM_JSON RESULTS
marr pin PROBLEM_JSON RESULTS NEW_PROBLEM_JSON
```

Findings include completed witnesses and reviewed method problems across the graph. Replay requires a solved root. Pin exports a rule for human review before a separate run. Each solution records how its rule was obtained. An input rule is fixed. A proposed, imported or dependency-derived rule warrants particular scrutiny. A solved status reports the passing computation and independent acceptance within that scope.

## Use earlier work

- `--resume RESULTS` restores a paused or abandoned investigation under a fresh allowance. The previous archive stays intact.
- `--reuse RESULTS` imports replayed witnesses for matching problems and methods. Each use receives a new check and independent decision. V1 inputs include original evidence by digest.
- `--reuse-methods RESULTS` offers reviewed methods from matching method problems. It cannot change a pinned rule.
- `--regressions-from RESULTS/regressions.json` rechecks known false positives. Inspect the records first. Use `--dispute ID` to request independent reconsideration of a specific imported judgment. An unresolved negative blocks the proposed method.

## Executable methods

Every contract has a `kind` and a nonempty `format`. A level-zero `python` contract also has a restricted boolean `predicate` on `data` and `answer`. The author sees a compact grammar when proposing a new method. Detailed limits, adapters and witness types are available through `{"read":"formats"}`. For instance, write `isint(answer) and answer * answer == data['area']` to test an integer square root of an exact square. The predicate language has `isint` and multiplication. It excludes `isinstance` and exponentiation. Higher levels use `calibration` contracts containing 2 to 24 cases with `data`, `answer` and boolean `expected`. Both outcomes must occur. Nested calibration can test methods as answers.

For a compact answer with a separate witness use `claim`. MARR passes the checker a bounded object containing `value`, `evidence` and `refs`. See the [factor example](protocol.md#researcher). Large files can support independent review by reference. A predicate that checks only a reference cannot establish the contents of that file. The frozen certificate format admits levels 0 through 12, with separate syntax, payload and computation bounds. Ordinary problem nesting is independent of these limits.

### Choosing the scope of a check

Ask which relevant failure could pass. For a minimum, a feasible route excludes impossibility but still allows a longer route. A matching lower bound rules out a shorter route. An arithmetic comparison with the proposed number alone explains neither. A fixed instance can have a sound proof without accepting altered inputs. A syntactic requirement to mention `data` would miss that distinction.

If the answer is sound but its test is inadequate, reject with `invalid_method` and explain the gap. Repair the contract directly or investigate validation as a dependency. MARR enforces execution and separate review. The verifier still judges mathematical relevance. A passing execution cannot settle that judgment.

### Sizing the evidence

The [delivery window](protocol.md#correction-and-retrieval) governs communication. The 16 KiB default can carry a modest source file in one decision while keeping large collections out of routine prompts. Tune it for the model and allowance. These are separate boundaries.

| Boundary | Scope | When it is reached |
| --- | --- | --- |
| Working window or admission headroom | Supporting bytes in the current decision | Keep the reference and fetch a range if needed. |
| Agent reply | 512000 encoded JSON bytes | Split supporting files across decisions and reuse their IDs. |
| Trusted interpreter | 16384 characters per witness string, 8192 predicate characters, 1200 syntax nodes, 300000 evaluation steps | Supply a compact witness or investigate a different proof. |
| Contract and certificate | 160000 and 512000 encoded bytes respectively | Keep the material needed for executable checks in the certificate and preserve supplementary material by reference. |

A 100 KiB trace may be valuable for review. Keep it as an artifact and pass a small witness to the predicate. A digest identifies a file. The predicate can establish facts about its contents only through actual checked data.

### Finite directed graphs

The graph method is `{"kind":"shortest_path","format":"Route and integer lower bound"}`. Its scope is a finite directed graph with nonnegative integer weights.

| Field | Meaning |
| --- | --- |
| `data.vertices` | Number of vertices from 1 through 100,000, indexed from zero |
| `data.edges` | List of triples `[u, v, weight]`. Parallel arcs use the smallest weight. |
| `data.starts`, `data.ends` | Nonempty lists of admissible origins and destinations |
| `answer.distance`, `answer.path` | Total cost and a nonempty list of vertices connecting an origin to a destination |
| `answer.potential` | One integer per vertex giving a lower bound |

The path must cost exactly the reported distance. The potential must be at most zero at every origin and at least the claimed distance at every destination. Each edge may increase the potential by at most its cost. Summing along any admissible path shows it must cost at least the claimed distance. Together these checks establish optimality on the supplied graph. They cannot establish that the graph matches a real network.

The [integration tests](../tests/test_validation.py) compute minimum transfers on the published Santiago Metro line graph. They check a route against an invalid bound and a changed network, then exercise nested calibration. Separate coverage tests recover a reviewed method after budget exhaustion and two checked subcases after a weak parent rule fails.

## Extending the trusted checker

The installed [registry](../marr/validation.py) maps a fixed name to a description, `validate(spec)` and `check(machine, spec, data, answer)`. Validate structure, bound the work and return a boolean for a definite verdict. Raise `Invalid` for malformed input or an inconclusive check. Test positive and negative cases, errors, calibration and replay. A new adapter requires a reviewed package change. An agent can propose an implementation as an inert artifact.

The compiler embeds trusted local source only. The verifier regenerates the bytes before running the isolated process. A contract cannot supply a command, module path or executable attachment. Python-only certificates retain the original kernel bytes. Changes to embedded implementations can affect reproducibility, so preserve the exact MARR revision used for a study. The package ships no Lean toolchain or general simulator. Domain assumptions, measurement validity and external replication require separate evidence.
