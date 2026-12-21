# MARR · Multi-Agent Recursive Research

**A problem is the unit of research.** Give MARR a question, what would count as an answer and a budget. A researcher can solve it directly. If the researcher cannot establish a necessary fact or find a way to check the answer, that gap can become a problem of its own.

MARR 1.0 uses two roles. The researcher owns the problem and its dependencies. An executable check runs before an independent verifier decides whether the evidence answers the question. A negative answer has the same standing as a positive one. Hypotheses are optional.

**Python 3.11+ · MIT · Standard-library core**

[Architecture](docs/architecture.md) · [Protocol](docs/protocol.md) · [Validation](docs/validation.md) · [Monitor](docs/observability.md) · [Budget](docs/subscriptions.md) · [Contribute](CONTRIBUTING.md) · [Studies](problems/README.md)

## Try it offline

From a trusted checkout, run the included Chilean census study.

```sh
python -m marr demo --out runs/census
python -m marr replay runs/census/problem.json runs/census
```

Two local programs compute and independently check regional population coverage. Open `runs/census/report.html` for the result or `runs/census/.marr/monitor.html` to inspect the decisions. The demo makes zero model calls. Running `python -m marr` also starts it.

Install with `python -m pip install .` in a virtual environment to use the `marr` command anywhere. Install the shared instructions for Codex, Claude Code and Gemini CLI in a trusted project with `marr skill --install .`. Gemini can coordinate local work or an approved API. Native subscription accounting covers Codex and Claude Code.

## Ask a question

Run `marr run` interactively or provide JSON.

```json
{
  "problem": "Is 18274 prime?",
  "success": "Establish primality or exhibit a proper divisor.",
  "data": {"n": 18274}
}
```

The researcher can return `false`, the factor 2, the product 2 × 9137 and a check for a proper divisor in one decision. A separate verifier examines the passing result. No intermediate problem is necessary.

Before sending data to a provider, review the [account setup](docs/subscriptions.md). This command deliberately pauses with zero spending authority and exit code 5. Use a fresh directory each time.

```sh
marr run --goal "Is 18274 prime?" --success "Give a proof either way" \
  --provider codex --max-tokens 0 --plan-percent 0 --out runs/first
marr findings runs/first
```

To resume, inspect the previous record and explicitly authorize a new allowance. The following shell variables stand for ceilings you have approved.

```sh
marr run --resume runs/first --out runs/second --provider codex \
  --max-tokens "$TOKENS" --plan-percent "$POINTS"
```

Use `--provider claude` for Claude Code. If quota readings are unavailable, only an explicit `--tokens-only` permits working without percentage tracking. A CLI call can exceed the remaining allowance. MARR retains the reply and blocks further spending. Use provider controls for hard billing limits.

For a chat endpoint, adapt [config/chat.json](config/chat.json) privately and use `marr run problem.json --config provider.json`. For trusted local programs use `marr study DIRECTORY` with [two separate implementations](docs/protocol.md#local-programs). Inspect all code and dependencies before execution.

## Read a result

Researchers see the restricted predicate syntax when proposing a method. A failed check can be repaired without regenerating the candidate. MARR delivers relevant evidence within the available budget and keeps larger material readable by reference. See [evidence delivery](docs/protocol.md#correction-and-retrieval) and [what a certificate proves](docs/validation.md#choosing-the-scope-of-a-check).

Use `marr watch runs/first` before or during a run for a private live view. Open a card to inspect evidence, decisions, hypotheses and messages. Shared problems have multiple incoming links. Each problem has one report and its own attachments.

| Result | Meaning | Exit |
| --- | --- | --- |
| `solved` | The executable check passed and the verifier accepted the answer for the stated criterion. Inspect its origin and assumptions. | 0 |
| `known` | Retrieved literature passed the separate consensus review. | 2 |
| `dead_end` | The current approach has stopped. Other approaches may still succeed. | 3 |
| `paused` | Inspect the reason, completed findings and pending decision before continuing. | 5 |

Use `marr replay PROBLEM_JSON RESULTS` for a solved question. Use `marr findings RESULTS` to recheck a partial archive. A replay establishes the recorded computation. Human review still matters for the question, data, chosen test and interpretation.

## Upgrade to 1.0

- Keep `problem`, `success`, optional `data` and optional `contract`. Model roles are now `researcher` and `verifier`. Use `from marr.engine import Research` for the Python entry point.
- Set `limits.max_tokens` explicitly for model work. Keep resource limits for agent identities, concurrency, output and timeouts. Remove trial, repair, role-call, hypothesis, depth and subdivision ceilings. See the [migration table](docs/protocol.md#configuration).
- All new investigations use the two-role engine and archive format 5. Resume requires a v1 archive. The three published examples can be recomputed from their original inputs with `marr study`. Their answers are independently checked under the current protocol.
- Use `marr replay` and `marr findings` to inspect archives in formats 2–4. For exact historical execution, check out the revision that produced the archive. The [original evaluation](evaluation/README.md) is pinned to its own versions.
- Keep private `.marr/` and older `.lighthouse/` traces out of contributions. Review every exported file. Submit one investigation per `research/<slug>` branch with a human-readable PR.

## Development

Run `python -m unittest discover -s tests -v`. The suite exercises the compiler, separate verification subprocess, local computations, budget ledger, shared dependencies, checkpoint integrity and historical replay. See the [coordination principles](docs/coordination.md) and [contribution guide](CONTRIBUTING.md).
