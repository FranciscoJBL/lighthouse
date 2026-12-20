# Lighthouse

Lighthouse builds verifiable deliverables and investigates questions through successive hypotheses. Both modes keep the question, executable criterion, proposed answer and review decision separate. A reader can recheck an archived certificate without calling a model.

**Python 3.11+ · MIT · Standard-library core**

[Architecture](docs/architecture.md) · [Live monitor](docs/observability.md) · [Submit a study](CONTRIBUTING.md) · [Research proposals](https://github.com/FranciscoJBL/lighthouse/pulls?q=is%3Apr+is%3Aopen) · [Accepted studies](problems/README.md)

## First run

From a trusted checkout with Python 3.11 or later, run one command.

```sh
python -m lighthouse
```

The built-in demo computes the Chilean census result, runs independent checks and replays the certificate. It prints the leading pair of regions and links to a local HTML report and monitor. No API key or model call is needed.

To use the command from any directory, install the package in an active virtual environment.

```sh
python -m pip install .
lighthouse
```

Without a checkout, use `python -m pip install git+https://github.com/FranciscoJBL/lighthouse.git` for the current main branch. A full clone is still needed for repository evaluation and contributions.

For your own task, run **`lighthouse run`** or **`lighthouse run --mode research`**. Answer the prompts for the problem, success criterion, authorized provider and budget. You can pass those fields explicitly. The orchestrator chooses the plan, dependencies and local limits within the shared ceilings.

### Use a subscription

Read [plan setup and measurement limits](docs/subscriptions.md) before sending private data or spending quota. Inspect your local CLI with `lighthouse quota codex` or `lighthouse quota claude`. Claude Code needs a status line reading. This example tests the zero-spend boundary and exits with status 5.

```sh
lighthouse run --goal "Find a minimum cover" --success "Certify minimality" --provider codex --plan-percent 0
```

A positive limit uses percentage points of observed account change across the whole task tree. A running call can overshoot. For an explicit call-only policy use `--calls-only --max-subagents N`. There is no automatic fallback to API billing.

### Bring an assistant

The checkout includes one Lighthouse workflow for [Codex and Gemini CLI](.agents/skills/lighthouse/SKILL.md) and [Claude Code](.claude/skills/lighthouse/SKILL.md). In another trusted workspace run `lighthouse skill --install .` from its root to copy the same instructions. Existing edits are preserved. Ask the assistant to use Lighthouse to verify a goal under your budget. Gemini can coordinate local studies or an approved API. Subscription accounting currently covers Codex and Claude Code.

## How agents coordinate

Lighthouse favors [simple rules that leave room for different strategies](docs/coordination.md). A confirmed counterexample challenges later criteria. A parent protects its closing budget before delegating. Agents can suggest a competing method for an existing retry. Matching tasks share verified witnesses, with a fresh check and review at each use. A certificate applies to the encoded solution. The report gives predictions, prior literature and assumptions their own evidence.

To try reuse without a model, inspect the census programs in this checkout, then run the following from the repository root with a fresh destination.

```sh
D=problems/census-coverage
python -m lighthouse study "$D" --reuse "$D/results" --out runs/rechecked
python -m lighthouse replay "$D/problem.json" runs/rechecked
```

Inspect `usage.reused`, the source reference in `tree.json` and the local monitor. See [importing and disputing regressions](docs/coordination.md#a-a-confirmed-error-becomes-a-regression-test) before carrying a judgment across runs.

## Choose a mode

| Mode | Starting point | When a solution fails |
| --- | --- | --- |
| `build` (default) | Define a verifiable deliverable. | Repair the candidate under the same rule within the retry limit. |
| `research` | Propose a hypothesis and specify what would falsify it. | After local attempts fail, use the recorded diagnostics to propose a different hypothesis. |

Both take the same problem JSON. Set `mode` in your configuration or override it with `--mode`. The mode applies to the central problem, every subcase and every task that searches for a verification rule. The default of three proposals includes the first. One run shares a single budget. Changing a hypothesis cannot replenish it.

```sh
python -m lighthouse run problem.json --config provider.json --mode build --out runs/build
python -m lighthouse run problem.json --config provider.json --mode research --max-hypotheses 3 --out runs/search
```

A local `study` runs a fixed criterion and programs instead of a model planner. In research mode supply a fourth program, `hypothesizer.py`. See [the role and file protocol](docs/protocol.md) for inputs, artifacts and directory conventions.

## Watch the work

Start the viewer in one terminal and open the private URL it prints.

```sh
python -m lighthouse watch runs/current
```

In a second terminal, start a run in that same new directory. This example enables public literature search with a shared allowance of four queries. Omit `--web-config` to keep search off.

```sh
python -m lighthouse run problem.json --config provider.json --mode research --out runs/current --web-config config/web.json
```

Select a task or hypothesis to inspect its evidence. Select a sender and recipient to read their messages. Green indicates a known result that passed a separate evidence review. A star indicates a solution verified by Lighthouse. See [the monitoring guide](docs/observability.md) for the confidence policy, message protocol and search providers.

The `study` command supports the same viewer. Both commands produce `tree.json` and a private offline replay at `.lighthouse/monitor.html` inside the output directory. Keep the hidden directory local. Use `--trace metadata` to omit message bodies.

## Start with the evidence

Each question or construction lives on its own branch until human review. Check out the branch referenced in its pull request. Replace SLUG with the directory name.

```sh
python -m lighthouse replay problems/SLUG/problem.json problems/SLUG/results
python -m lighthouse paper problems/SLUG
python -m lighthouse pr problems/SLUG --repo OWNER/REPO
```

Replay rebuilds certificates from a restricted expression and data. It does not invoke the study's Python programs or a model. The second command binds an editorial narrative to checked evidence. The last prints the PR description for a committed submission with links to the central report, subcases and artifacts. It never publishes. Archived v0.3 studies retain their original replay and manuscript formats. To repeat the computation, first inspect the branch's source files and dependencies. The following command executes trusted Python programs and needs a fresh output directory.

```sh
python -m lighthouse study problems/SLUG --out runs/reproduction
```

Use a trusted checkout of the core when inspecting third-party inputs. Program execution is not sandboxed. A study may depend on external packages. The Python core can run directly from the repository or be installed with `python -m pip install .`.

## Contribute with a coding assistant

[AGENTS.md](AGENTS.md) is the shared rulebook for Codex, Claude Code and Gemini CLI. The latter two have small import files at the repository root. Human authors and reviewers use [CONTRIBUTING.md](CONTRIBUTING.md). You can prepare and check local contributions without configuring a paid API.

## Model-driven research

Use [the chat configuration](config/chat.json) as a starting point. Set the full endpoint and model allowlist. For Bearer authentication, put the name of an environment variable in `key_env`. Keep credentials outside the repository. The endpoint receives task text, data and relevant intermediate results.

```sh
python -m lighthouse run problem.json --config provider.json --out runs/research
```

Provide a JSON object containing `problem`, `success` and optional `data`. Use an optional `contract` with `kind` set to `python`, a witness description in `format` and a boolean expression in `predicate`. Omit the contract to request discovery. The [protocol](lighthouse/chat.py) defines the roles and response formats. The endpoint must accept non-streaming chat requests with `max_completion_tokens`, return JSON text in `choices[0].message.content` and report prompt and completion counts in `usage`. Set `distinct_reviewer_model` to true to require a separate reviewer model ID.

## Limits and billing

| Limit | Default | Unit |
|---|---:|---|
| max_tokens | 32,000 | Shared input and output allowance per API or plan run |
| max_output_tokens | 1,024 | Requested output ceiling per call |
| max_subagents | 48 | All role invocations including retries |
| max_subdivisions | 12 | Ordinary parent-child edges across the tree |
| max_depth | 5 | All edges from the root |
| max_meta_depth | 2 | Nested formalization steps |
| max_hypotheses | 3 | Total proposals per task in research mode, including the first |
| max_retries | 2 | Additional attempts per contract and per proof |
| max_parallel | 3 | Concurrent requests or certificate checks |
| verify_seconds | 5 | Timeout per verification process |
| request_seconds | 90 | HTTP socket timeout |

The [ledger](lighthouse/meter.py) reserves serialized request bytes plus 256 tokens for framing and the maximum completion. It then settles against provider usage. Requests in flight share the same allowance. A missing or inconsistent count stops new dispatch. Unknown token totals and charges are null. Zero tokens blocks HTTP before dispatch. Providers can exceed the framing assumption or ignore output ceilings. Use provider enforcement for strict monetary limits.

For estimated USD charges supply a top-level `prices` map keyed by model with numeric `input`, `output` and optional `cached` rates per million tokens. The cached rate defaults to the input rate. Unpriced calls have unknown cost. Study programs declare local computation. Their accounting excludes editorial work, subscriptions, external tools and any network activity outside the built-in client.

## Interpreting an exit code

| Code | State | What was established |
|---:|---|---|
| 0 | verified | A witness satisfied the pinned criterion and passed review |
| 2 | conditional | A witness passed a proposed criterion awaiting semantic approval |
| 3 | unverifiable | Formalization failed or a pinned criterion admitted a confirmed false positive |
| 4 | failed | The construction or review attempts ran out |
| 5 | exhausted | An operational limit prevented completion |
| 6 | error | A protocol, configuration or infrastructure problem interrupted the run |

Unsuccessful runs do not establish mathematical impossibility. A passing certificate applies only to the encoded statement and frozen input. Use `python -m lighthouse pin problem.json runs/research proposed.json` to export a discovered rule for inspection before a separate run.

## Development

Run `python -m unittest discover -s tests -v`. The tests exercise the real compiler, verification subprocess, interpreter, budget ledger and policy checks. Scientific replication belongs in a study branch. Read the [contribution process](CONTRIBUTING.md) for evidence and review requirements.

## Evaluate coordination locally

[Run the coordination benchmark](evaluation/README.md) to compare two pinned revisions, a single exact solver and all 32 combinations of five interventions under equal call ceilings. The [measured results](evaluation/RESULTS.md) include failures, warm-up costs and matched interactions. The benchmark runs local programs on published inputs and requires no model key.
