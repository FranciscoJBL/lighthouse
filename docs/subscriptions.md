# Subscription budgets

One run has one allowance. The director, hypothesis proposals, builders, repair attempts, reviewers and all branches share it. MARR starts a fresh local Codex or Claude Code process for each provider call. The host assistant reading the [workspace instructions](../.agents/skills/marr/SKILL.md) is outside this ledger.

`--max-agents` limits distinct decision makers. A [combined response](protocol.md#sharing-responsibilities) can reduce the number of processes started. Each actual invocation still consumes a call and uses the ordinary token and plan checks. The agent cap cannot replace the explicit `--max-subagents` required by `--calls-only`. Fewer agents alone do not guarantee lower subscription use.

## First use

Install the provider's official CLI and sign in there with your own plan. Keep provider extra usage disabled if you need to avoid overage charges. Review the data before sending it to a model. Run `marr` for a local example that needs neither account.

Run `marr run` to enter the problem, success criterion, provider and plan allowance interactively. The first role call proposes a hypothesis and counts toward the shared budget. Blank answers cancel. Non-interactive sessions must supply missing values up front. To check admission without using a subscription, run the following.

```sh
marr run --goal "Find a minimum cover" --success "Prove minimality" --provider codex --plan-percent 0
```

A zero allowance returns `exhausted` (exit 5) with zero calls. For live work replace the example with your actual goal and authorized ceiling. A goal supplied at the prompt or with `--goal` gets a copy of the original input at `RUN/problem.json`. Replay a completed run with `marr replay RUN/problem.json RUN`. With a supplied input file use that file for replay.

### Codex

Run `marr quota codex` to see the current percentages and reset timestamps without generating a model response. The [Codex app server](https://developers.openai.com/codex/app-server/) must support `account/rateLimits/read` and have writable local state. MARR opens a short-lived stdio connection and extracts primary and secondary windows across reported buckets. It never requests reset credits or reads authentication files.

Each call uses [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive/) with an ephemeral session, read-only sandbox and a fresh working directory. Check that your CLI supports the options in [plans.py](../marr/plans.py). Update an incompatible CLI before running.

### Claude Code

Use the [Claude Code status line](https://code.claude.com/docs/en/statusline) to provide the baseline. In your user settings add the following field, or pass the same status JSON to the capture command from your existing status line. Preserve any existing settings. Use an absolute executable path if the CLI runs outside your shell environment.

```json
{
  "statusLine": {
    "type": "command",
    "command": "marr quota claude --capture"
  }
}
```

After upgrading, replace any earlier status line command with the one above. MARR requires a fresh reading in its own directory. The command displays the available percentages and writes only the observation time, usage percentages and reset times to `~/.marr/claude-quota.json`. A new session may lack data until after its first response. Run `marr quota claude` to check freshness. The CLI must report a claude.ai login. Keep the same account throughout the run.

Each role uses [Claude Code print mode](https://code.claude.com/docs/en/cli-reference) with one turn, no built-in tools, an empty MCP list and session persistence off. The adapter reads five-hour and seven-day windows. Successful measurement needs either a complete set of updated rate-limit events from the CLI or a fresh status line observation after dispatch. A partial event cannot fill in an older missing window. Some clients only emit rate-limit warnings occasionally. A percentage-limited run may therefore stop after one call. It never starts an extra model turn to refresh the reading.

### Choose a ceiling

The following commands spend plan usage. Set the variables to amounts you have authorized. Use a trusted checkout for the sample input.

```sh
marr run problems/census-coverage/problem.json --provider codex --plan-percent "$POINTS" --max-subagents "$CALLS" --max-tokens "$TOKENS"
marr run problems/metro-interchanges/problem.json --provider claude --plan-percent "$POINTS" --max-subagents "$CALLS" --max-tokens "$TOKENS"
```

If percentage readings are unavailable, you can explicitly authorize a run bounded by role calls and token accounting alone. This skips percentage checks and cannot preserve a minimum fraction of a subscription. It still requires a subscription login.

```sh
marr run problem.json --provider claude --calls-only --max-subagents "$CALLS" --max-tokens "$TOKENS"
```

For multiple providers use a private configuration file with `marr run problem.json --config FILE`. This example uses the CLIs' configured model choices. Change the zero ceiling before live work. Use `codex:MODEL_ID` or `claude:MODEL_ID` to pin model choices in the allowlist and role map. A distinct reviewer model requires explicit IDs.

```json
{
  "backend": "plan",
  "models": ["codex", "claude"],
  "roles": {"reviewer": "claude"},
  "plan_budget": {"percent": 0},
  "limits": {"max_subagents": 12, "max_tokens": 32000},
  "trace": "metadata"
}
```

An explicit `{"calls_only": true}` can replace `{"percent": 0}` with a specified call cap. Plan settings reject API endpoints, API price tables and API key settings. The native clients handle sign-in. MARR refuses common API environment overrides. Check managed settings, provider billing and the selected account independently. A Gemini CLI host can use the same workflow with local programs or an authorized API endpoint. Gemini plan usage is outside this adapter.

## What the numbers mean

- **Role invocations** have a hard shared ceiling. Each admission starts at most one CLI process for the role. A CLI may make multiple internal requests. Plan dispatch is serial so two siblings cannot race past the same observation. Separate MARR processes have separate budgets.
- **Plan points** are the largest change from the initial reading of any tracked window per provider, added across providers. If Codex moves by 1 point on its short window and 0.2 on its weekly window, its charge is 1. A further 0.5 on Claude makes the shared charge 1.5 points. This is a conservative allocation rule across accounts with different capacities. It has no fixed conversion to money or tokens.
- **Measurement** is account-wide and can include other sessions, delayed reporting and rounding. A reported zero change can coexist with nonzero tokens. MARR only estimates association with a task by the interval between readings. Between-call movement is included in the run total. A charge cannot be attributed exactly to an individual actor.
- **Stopping** happens before another dispatch when a cap is reached. A call already in progress can overshoot percentage and token ceilings. Missing readings, a changed set of windows, a reset, a decreasing counter or a stale baseline stop measured work. A Claude observation older than five minutes is stale. Start a separately authorized run after a reset. Never rely on this mechanism as a provider billing cap.
- **Tokens** come from the CLI response. Codex reports cached tokens within the input count. Claude reports cache reads and writes separately, which MARR adds to input. The default shared guard is 32,000 tokens. The engine estimates admission from serialized request bytes, framing and the output allowance. CLI instructions and internal operations can make actual counts much larger. The output allowance is an estimate for native clients. Unknown or excessive usage blocks further dispatch.
- **Reports** include `usage.subscription`, the role ledger, task IDs and the local HTML report. The monitor shows observed points and tokens on task cards. A missing measurement stays unknown. Direct API calls are counted separately. CLI subscription prices, extra usage, other sessions and external tool costs are outside the dollar estimate. Replay verifies the certificate and cannot independently authenticate account telemetry.

## Reading a call

Each row in `usage.calls` identifies the task, agent, role, decision and any repair attempt. Compare calls at the same decision before drawing conclusions from a shorter prompt.

| Fields | Interpretation |
| --- | --- |
| `instruction_chars`, `context_chars` | Characters in the two MARR messages before transport. CLI instructions, tools and framing can add input. |
| `reserved` | Request admission estimate. Unused capacity is released on settlement. |
| `input_tokens`, `output_tokens` | Provider counts after normalization. Their sum is `total_tokens`. |
| `cached_tokens`, `uncached_input_tokens` | Cache reads and input less those reads. |
| `cache_write_tokens` | Input written to cache, already within normalized input. |
| `reasoning_tokens`, `nonreasoning_output_tokens` | Reasoning and remaining output, both within output. |
| `usage.repair_tokens` | Total tokens in correction calls, already included in the run total. |

Missing optional counts remain null. A breakdown is unknown for the run if any contributing call lacks that measurement. Invalid totals or impossible breakdowns block further dispatch. `known_tokens` retains the reconciled portion. Shorter instructions can coincide with larger contexts, longer answers or additional calls. A provider token total alone cannot identify CLI overhead or establish a subscription percentage.
