# When does coordination pay for itself?

On the published [Santiago Metro graph](../problems/metro-interchanges/REPORT.md), a direct exact solver verified both targets in **five role calls**. With a ceiling of 18 calls, a planner that checked capacity first solved the same problem in six. A planner that always requested two children stopped after three calls with no solution. The direct solver used the best algorithm from the start. This is a strong control for a problem with an existing exact method.

The most useful observation is the interaction. With both child certificates and both prior counterexamples available, the split actually fit in 17 calls. The conservative admission rule still asked for room for 19. The fixed planner lost a feasible route. Checking the existing capacity signal let the other planner complete the work without a change to MARR.

[Every outcome and paired comparison](RESULTS.md) · [Solver policies](metro.py) · [Measurement](worker.py) · [Analysis](analysis.py)

This benchmark compares MARR 0.5.0 and 0.6.0. Its original roles, call ceilings and optional Build panel run only in those pinned versions. For current behavior see [the two-role research protocol](../docs/protocol.md).

## Reproduce the run

Use a trusted checkout and Python 3.11 or newer. The runner extracts the exact Git trees listed in [run.py](run.py) into a temporary directory, then starts a separate interpreter for each version. Review the pinned code and the original study programs before running them. Local program execution is unsandboxed. No model, network provider or API key is used by the benchmark.

The two revisions are [0.5.0](https://github.com/FranciscoJBL/marr/tree/b44c49481e3cec011a97d983c97c672755ea37eb) and [0.6.0](https://github.com/FranciscoJBL/marr/tree/9960e792d124c64d76412386d8a03e9e535b6538). Both use the same study tree from the first revision. A full clone of the main branch already contains the objects. Shallow clones may need the fetch command below.

```sh
git fetch https://github.com/FranciscoJBL/marr.git b44c49481e3cec011a97d983c97c672755ea37eb 9960e792d124c64d76412386d8a03e9e535b6538
python evaluation/run.py --out runs/metro
```

The default comparison needs only the standard library and Git. To reproduce the complete table including the clock study, use a fresh virtual environment with its [pinned dependencies](../problems/chile-clock-hours/requirements.txt).

```sh
python -m pip install -r problems/chile-clock-hours/requirements.txt
python evaluation/run.py --full --out runs/complete
git diff --no-index evaluation/RESULTS.md runs/complete/RESULTS.md
```

Use a new destination each time. Each directory holds the normal task reports, certificates and event history. The top level contains an incremental `rows.jsonl`, a machine-readable `results.json` with tree IDs and paired effects, and a generated `RESULTS.md`. A protocol error, budget breach, missing proof review or failed replay interrupts the comparison. Unsuccessful searches and exhausted runs remain in the denominator.

## What changes between runs?

All 96 factorial runs use the original pinned Metro graph and success criterion. Each requests two subcases, one per required coverage level. Every child starts with a necessary incidence bound. The adversary searches for a selection of that size missing coverage on a line. The published exhaustive reviewer checks the allegation. The director can refine the proposed child predicate to the complete rule on that target. The root predicate stays pinned throughout. Only verified roots count as successes.

All policies get the same ceilings of 18, 22 and 26 role calls, one concurrent slot, one research hypothesis per task, one repair per stage, two child slots, one level of delegation and zero model tokens. The three ceilings probe admission, partial savings and enough room to finish a cold repair. Calls are a unit of orchestration. Exhaustive search can cost more CPU than a planner invocation.

| Factor | Intervention | Comparison |
| --- | --- | --- |
| A | Import confirmed counterexamples from earlier child runs | Rediscover errors on this run. Both arms retain within-run memory. |
| B | Protect the parent and each sibling during delegation | A benchmark-only subclass removes the hold. All hard quotas still apply. The fixed planner ignores the hint in both arms. |
| C | Import the two exact child certificates | Construct from scratch. Every match still requires fresh checks and independent review. |
| D | Offer dynamic programming as the competing method on a retry | The greedy builder breaks ties in reverse order on its retry. Both arms start with the same greedy algorithm. |
| E | Supply the preconstruction prediction as an executable check | Record the same textual hypothesis. An untested prediction stays untested. |

For A and C the same two warm-ups solve only the individual targets. They cost 20 calls together and retain conditional provenance because their criteria were proposed. Their results are replayed before reuse. A consumer with both imports uses 17 calls after preparation, or **37 including preparation** on first use. A cold split with an alternative uses 26. The second consumer brings the warm path to 54 cumulative calls versus 52 cold. The third brings it to 71 versus 78 if each run follows the same policy and can finish. This arithmetic excludes archive replay time. A and C change available information, so the warm comparison measures repeat use.

In the fixed split the parent needs five calls in total. Two children need at least seven each, so the admission threshold is 19. With both imports each child can finish in six, including its initial rejected proposal and fresh review.

The direct control uses one exact construction program with the same hypothesis, challenge, planning and independent review requirements. The greedy leaf controls isolate the retry method without subdivision. The adaptive control permits the split only when the planner's reported capacity covers all targets. This is an explicit experimental policy. Any observed advantage here says nothing about whether a language model would choose it on its own.

## How to read the results

- **A and D can complement each other.** At 22 calls, with B and E enabled and no cached witness, prior errors alone left the builder stuck. An alternative alone ran out of calls. Together they completed the task in 22. Recording errors freed enough calls to change methods.
- **C and D can substitute for each other.** At 26 calls an exact imported answer bypasses construction. There is no retry left for a competing strategy to improve. A negative interaction here reflects overlapping benefits.
- **E measures a different outcome.** Greedy selection predicted four and nine stations. Verification established four and seven. A valid solution and a failed prediction coexist. The prediction test neither awards nor removes credit for solving the task.
- **Build is a separate check.** The optional panel repeats the three published studies using the original construction, challenge and review programs under a 10-call cap. Warm runs use existing public archives. Their original production costs are outside the panel.

For each budget, take the on-minus-off difference for a factor at each fixed setting of the other four factors, then average the 16 differences. For each pair, average the eight differences of those differences. Verification effects are percentage points over these specific settings. The cells are deterministic comparisons on one graph. They are neither independent problem samples nor an estimate of success on unseen questions.

## What to test next

Keep the engine unchanged for the next comparison. Give planners the existing capacity signal and check whether they choose a cheaper direct approach on new problems, including ones where decomposition is necessary. Compare against one solver with the same model, shared token ceiling, original criterion and independent review. Separate cold and warm starts, preselect held-out inputs and record every failure. Repeated model runs, actual token prices, latency and the effect of parallel scheduling remain unmeasured.
