# MARR · Multi-Agent Recursive Research

MARR investigates a question under a shared budget. A researcher can propose a hypothesis, a test and an answer in one reply. A missing piece can open its own investigation, including the question of how to verify the answer. Each result leaves a record of the evidence, failed attempts and independent reviews. A reader can replay an archived certificate without a model.

**Python 3.11+ · MIT · Standard-library core**

[Architecture](docs/architecture.md) · [Validation methods](docs/validation.md) · [Live monitor](docs/observability.md) · [Submit a study](CONTRIBUTING.md) · [Research proposals](https://github.com/FranciscoJBL/marr/pulls?q=is%3Apr+is%3Aopen) · [Accepted studies](problems/README.md)

## First run

From a trusted checkout with Python 3.11 or later, run one command.

```sh
python -m marr
```

The demo asks whether every pair of Chilean regions reaching half the census population includes the largest region. It tests that prediction, independently checks the answer and replays the certificate. It prints the verdict, the leading pair and links to a local HTML report and monitor. No API key or model call is needed.

To use the command from any directory, install the package in an active virtual environment.

```sh
python -m pip install .
marr
```

Without a checkout, use `python -m pip install git+https://github.com/FranciscoJBL/marr.git` for the current main branch. A full clone is still needed for repository evaluation and contributions.

For your own question, run **`marr run`**. Answer the prompts for the problem, success criterion, authorized provider and budget. You can pass those fields explicitly. The orchestrator chooses the plan, dependencies and local limits within the shared ceilings.

### Upgrading from Lighthouse

The distribution is now `marr-research`. Install from the renamed repository in a fresh virtual environment. Use `marr` or `python -m marr` for commands and `from marr.engine import Research` in Python. To update an existing checkout, run `git remote set-url origin https://github.com/FranciscoJBL/marr.git` if `origin` points to the upstream project.

- Run `marr skill --install .` in other workspaces. Review local changes before retiring any old skill copies.
- Update the [Claude Code status line](docs/subscriptions.md#claude-code) to `marr quota claude --capture`. Wait for a fresh reading before using a percentage budget.
- Replay old results directly. The viewer recognizes earlier `.lighthouse/` journals. New private traces go to `.marr/`. Keep both directories out of submissions.

### Use a subscription

Read [plan setup and measurement limits](docs/subscriptions.md) before sending private data or spending quota. Inspect your local CLI with `marr quota codex` or `marr quota claude`. Claude Code needs a status line reading. This example tests the zero-spend boundary and exits with status 5.

```sh
marr run --goal "Find a minimum cover" --success "Certify minimality" --provider codex --plan-percent 0
```

A positive limit uses percentage points of observed account change across the whole task tree. A running call can overshoot. For an explicit call-only policy use `--calls-only --max-subagents N`. There is no automatic fallback to API billing.

### Bring an assistant

The checkout includes one MARR workflow for [Codex and Gemini CLI](.agents/skills/marr/SKILL.md) and [Claude Code](.claude/skills/marr/SKILL.md). In another trusted workspace run `marr skill --install .` from its root to copy the same instructions. Existing edits are preserved. Ask the assistant to use MARR to verify a goal under your budget. Gemini can coordinate local studies or an approved API. Subscription accounting currently covers Codex and Claude Code.

## How agents coordinate

MARR favors [simple rules that leave room for different strategies](docs/coordination.md). A confirmed counterexample challenges later criteria. A parent protects its closing budget before delegating. Agents can suggest a competing method for an existing retry. Matching tasks share verified witnesses, with a fresh check and review at each use. A certificate applies to the encoded solution. The report gives predictions, prior literature and assumptions their own evidence.

To try reuse without a model, inspect the census programs in this checkout, then run the following from the repository root with a fresh destination.

```sh
D=problems/census-coverage
python -m marr study "$D" --reuse "$D/results" --out runs/rechecked
python -m marr replay "$D/problem.json" runs/rechecked
```

Inspect `usage.reused`, the source reference in `tree.json` and the local monitor. See [importing and disputing regressions](docs/coordination.md#a-a-confirmed-error-becomes-a-regression-test) before carrying a judgment across runs.

## What survives an unfinished investigation?

A method can be worth keeping even if the answer is still open. A failed parent can also have solved subquestions. Inspect a run locally, including an exhausted one, without invoking a model.

```sh
python -m marr findings RUN_DIR
```

The command checks the archive and lists reviewed methods and certified witnesses separately, with their assumptions and dependencies. Read `root_status` for the original outcome. A successful inspection never upgrades that outcome. For a new authorized run, `--reuse-methods RUN_DIR` offers eligible checks on the exact same target. Use `--reuse RUN_DIR` to offer matching witnesses. Both paths require fresh scrutiny. See [scope and examples](docs/validation.md).

## Every task starts with a hypothesis

**Step 0.** Propose a hypothesis and describe an observation that would falsify it. Preserve the original question and success criterion.

If the input already specifies a check, a direct answer can finish in three calls. One researcher proposes it, an adversary challenges the check and a reviewer judges the result after independent execution. A test proposed alongside its answer is exploratory. A verified answer can still refute the prediction that motivated it. Read the verdicts separately.

If the check is missing, work on a candidate can continue. A necessary dependency starts at step 0 and receives the parent's hypothesis, test and reason for asking. The parent still needs its own certificate and independent review. A result under a proposed rule stays conditional. If verification cannot finish, inspect `unverified_candidate` in the task report.

A malformed reply can be corrected within the current trial. A failed scientific approach can lead to a fresh hypothesis informed by previous diagnostics. All calls share the original budget. See the [research objectives and rules](docs/architecture.md#research-objectives).

```sh
python -m marr run problem.json --config provider.json --max-hypotheses 3 --out runs/search
```

For a local `study`, provide a fixed criterion and four [role programs](docs/protocol.md), starting with `hypothesizer.py`. MARR bundles [predictions for the three published inputs](marr/examples) so that their original files can stay unchanged. These predictions illustrate a new run on known data and carry no claim of prospective discovery.

Omit the mode setting. Older commands and configurations that specify `research` still work. An explicit `build` request stops before any agent runs. Historical records remain available for replay.

## Watch the work

Start the viewer in one terminal and open the private URL it prints.

```sh
python -m marr watch runs/current
```

In a second terminal, start a run in that same new directory. This example enables public literature search with a shared allowance of four queries. Omit `--web-config` to keep search off.

```sh
python -m marr run problem.json --config provider.json --out runs/current --web-config config/web.json
```

Select a task or hypothesis to inspect its evidence. Select a sender and recipient to read their messages. Green indicates a known result that passed a separate evidence review. A star indicates a solution verified by MARR. See [the monitoring guide](docs/observability.md) for the confidence policy, message protocol and search providers.

The `study` command supports the same viewer. Both commands produce `tree.json` and a private offline replay at `.marr/monitor.html` inside the output directory. Keep the hidden directory local. Use `--trace metadata` to omit message bodies.

## Start with the evidence

Each question lives on its own branch until human review. Check out the branch referenced in its pull request. Replace SLUG with the directory name.

```sh
python -m marr replay problems/SLUG/problem.json problems/SLUG/results
python -m marr paper problems/SLUG
```

Replay rebuilds certificates from a restricted expression and data. It does not invoke the study's Python programs or a model. The second command binds an editorial narrative to checked evidence. For a new research submission, `python -m marr pr problems/SLUG --repo OWNER/REPO` prints a PR description with links to the central report, subcases and artifacts. It never publishes. Archived v0.3 studies keep their original certificates. Their reproduction commands use the current CLI. To repeat the computation, first inspect the branch's source files and dependencies. The following command executes trusted Python programs and needs a fresh output directory.

```sh
python -m marr study problems/SLUG --out runs/reproduction
```

Use a trusted checkout of the core when inspecting third-party inputs. Program execution is not sandboxed. A study may depend on external packages. The Python core can run directly from the repository or be installed with `python -m pip install .`.

## Contribute with a coding assistant

[AGENTS.md](AGENTS.md) is the shared rulebook for Codex, Claude Code and Gemini CLI. The latter two have small import files at the repository root. Human authors and reviewers use [CONTRIBUTING.md](CONTRIBUTING.md). You can prepare and check local contributions without configuring a paid API.

## Model-driven research

Use [the chat configuration](config/chat.json) as a starting point. Set the full endpoint and model allowlist. For Bearer authentication, put the name of an environment variable in `key_env`. Keep credentials outside the repository. The endpoint receives task text, data and relevant intermediate results.

```sh
python -m marr run problem.json --config provider.json --out runs/research
```

Provide a JSON object containing `problem`, `success` and optional `data`. Omit `contract` to request discovery or pin a [validation method](docs/validation.md#executable-methods). A `python` method takes a witness description in `format` and a restricted boolean expression in `predicate`. The `shortest_path` method checks a route and its optimality certificate. The [protocol](marr/chat.py) defines the roles and response formats. The endpoint must accept non-streaming chat requests with `max_completion_tokens`, return JSON text in `choices[0].message.content` and report prompt and completion counts in `usage`. Set `distinct_reviewer_model` to true to require a separate reviewer model ID.

## Limits and billing

An agent may assume multiple responsibilities unless doing so compromises the independence of a decision. Set `limits.max_agents` in JSON or pass `--max-agents` to `run` or `study`. For example, a single-model run with three agents can use one researcher, one adversary and one reviewer.

```sh
python -m marr run problem.json --config provider.json --max-agents 3 --max-subagents 18
```

This allows up to three distinct agents and 18 calls across the entire tree. Raising either limit leaves capacity available. Compatible author roles share an agent even at higher limits. A [combined reply](docs/protocol.md#sharing-responsibilities) costs one call. A retry, repair or context request that needs another response costs another call. An insufficient agent limit stops the affected work as `exhausted`. Local studies keep four separate programs.

| Limit | Default | Unit |
|---|---:|---|
| max_tokens | 32,000 | Shared input and output allowance per API or plan run |
| max_output_tokens | 1,024 | Requested output ceiling per call |
| max_agents | 6 | Distinct agent identities shared across tasks and retries |
| max_subagents | 48 | Calls including retries and search follow-ups |
| max_subdivisions | 12 | Ordinary parent-child edges across the tree |
| max_depth | 5 | All edges from the root |
| max_meta_depth | 2 | Nested formalization steps |
| max_hypotheses | 3 | Total proposals per task, including the first |
| max_retries | 2 | Additional attempts per contract and per proof |
| max_repairs | 1 | Extra calls per malformed response, configurable from 0 to 10 |
| max_parallel | 3 | Concurrent requests or certificate checks |
| verify_seconds | 5 | Timeout per verification process |
| request_seconds | 90 | HTTP socket timeout |

The [ledger](marr/meter.py) reserves serialized request bytes plus 256 tokens for framing and the maximum completion. It then settles against provider usage. Input plus output is the token total. [Cache, reasoning and repair counts](docs/subscriptions.md#reading-a-call) describe parts of that total. Requests in flight share the same allowance. A missing or inconsistent count stops new dispatch. Unknown token totals and charges are null. Zero tokens blocks HTTP before dispatch. Providers can exceed the framing assumption or ignore output ceilings. Use provider enforcement for strict monetary limits.

For estimated USD charges supply a top-level `prices` map keyed by model with numeric `input`, `output` and optional `cached` rates per million tokens. The cached rate defaults to the input rate. Unpriced calls have unknown cost. Study programs declare local computation. Their accounting excludes editorial work, subscriptions, external tools and any network activity outside the built-in client.

## Interpreting an exit code

| Code | State | What was established |
|---:|---|---|
| 0 | verified | A witness satisfied the pinned criterion and passed review |
| 2 | conditional | A witness passed a proposed criterion awaiting semantic approval |
| 3 | unverifiable | A circular dependency or a confirmed false positive in a pinned criterion blocked verification |
| 4 | failed | The available trials, formalization depth or protocol corrections ran out |
| 5 | exhausted | An operational limit prevented completion |
| 6 | error | A protocol, configuration or infrastructure problem interrupted the run |

Unsuccessful runs do not establish mathematical impossibility. A passing certificate applies only to the encoded statement and frozen input. Use `python -m marr pin problem.json runs/research proposed.json` to export a discovered rule for inspection before a separate run.

## Development

Run `python -m unittest discover -s tests -v`. The tests exercise the real compiler, verification subprocess, interpreter, budget ledger and policy checks. Scientific replication belongs in a study branch. Read the [contribution process](CONTRIBUTING.md) for evidence and review requirements.

## Evaluate coordination locally

[Run the coordination benchmark](evaluation/README.md) to compare two pinned revisions, a single exact solver and all 32 combinations of five interventions under equal call ceilings. The [measured results](evaluation/RESULTS.md) include failures, warm-up costs and matched interactions. The benchmark runs local programs on published inputs and requires no model key.
