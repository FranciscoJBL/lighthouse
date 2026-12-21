# Finding a way to check a claim

A verification method must distinguish a satisfactory result from a relevant failure. MARR lets the missing method become the question. Keep the original success criterion fixed. A director can offer a check directly. When the gap persists, the same research loop can investigate how to close it. A formalization task uses positive and negative calibration cases. A recovered method also faces challenge and independent review against the original target.

For example, a route through a network shows that travel is possible. A shorter route would defeat a claim of optimality. A useful check therefore needs evidence of a lower bound as well as a route. Finding that certificate format can help future work even when there is no accepted answer to the current question.

## Inspect a run

```sh
python -m marr findings RUN_DIR
```

This offline command checks the archive, rebuilds certificates and reruns recorded checks. Its exit code indicates whether inspection succeeded. Read `root_status` for the outcome of the research. Use `marr replay PROBLEM_JSON RUN_DIR` to check a successful root against your own copy of the question.

New runs write `findings.json` alongside `report.json`. The index covers earlier trials and descendants of incomplete tasks. Follow each relative `report` path for the evidence and each node ID into the run record.

| Entry | What the reader can conclude | What remains open |
| --- | --- | --- |
| Reviewed method | A proposed rule passed challenge and contract review for the recorded target. `rejected_example` records a definite rejection or a passed calibration with a negative case. | Coverage beyond the cases, the reviewer's judgment and the original answer |
| Witness | A completed task has an executable certificate and a recorded proof review. The index identifies whether the criterion was pinned or proposed. | The parent claim and any scientific assumptions outside the check |
| Unverified candidate | The task report can preserve it for inspection. It is excluded from the witness index. | All pending verification and review |

The target fingerprint covers the exact problem, success criterion, data, level and nested context. The obligation fingerprint also covers the executable rule and format. A method records the verified dependencies and reported assumptions available at review. A witness records its own dependencies at completion. References retain the source run digest and node. Digests identify content. They cannot authenticate authorship or reproduce a reviewer's reasoning.

## Use earlier work

Only import an archive you have inspected. Supply these flags on a separately authorized run. The two imports are independent.

| Flag | Match | Work still required |
| --- | --- | --- |
| `--reuse-methods RUN_DIR` | Same target and a reviewed method with a demonstrated rejection | Recheck counterexamples, challenge the proposed rule and review it independently. Establish the answer separately. |
| `--reuse RUN_DIR` | Same target, method and format | Compile, verify and independently review the witness in the new run. |

The first eligible match in import order is considered. A pinned input or a fresh explicit contract takes precedence over an imported method. A study always has a pinned input. A reused proposal stays conditional. A compilation failure, timeout or exception cannot demonstrate a rejection. Inspect the negative example for scientific relevance. Import historical counterexamples separately with `--regressions-from`.

A damaged index, inconsistent review record or altered certificate stops import before any role call. Older successful archives retain their original replay path. Partial import requires an indexed run. The command never executes study programs or attachments from the archive.

## Executable methods

Every contract has a `kind` and a nonempty `format`. A level-zero `python` contract also has a restricted boolean `predicate` on `data` and `answer`. Authors can request the grammar with `{"read":"formats"}`. Higher levels use `calibration` contracts containing 2 to 24 cases with `data`, `answer` and boolean `expected`. Both outcomes must occur. Nested calibration can test methods as answers.

The second installed method is `{"kind":"shortest_path","format":"Route and integer lower bound"}`. Its scope is a finite directed graph with nonnegative integer weights.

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
