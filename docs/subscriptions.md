# Subscription budgets

A round needs an explicit shared token threshold. Subscription runs also require either a percentage-point allowance or explicit permission to work without percentage readings. No API fallback or automatic increase is allowed.

## First use

Install and sign in with your provider's CLI. Keep extra usage disabled if you need to avoid overage charges. Review what you will send. Run `marr demo` for an offline example.

`marr run` prompts for missing values in an interactive terminal. In scripts pass the full configuration. This zero-authority example pauses before dispatch with exit 5.

```sh
marr run --goal "Find a minimum cover" --success "Prove minimality" --provider codex --plan-percent 0 --max-tokens 0
```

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

With approved allowances, run one of the following using a new output directory. Set the shell variables to the authorized amounts.

```sh
marr run problem.json --provider codex --plan-percent "$POINTS" --max-tokens "$TOKENS" --out runs/one
marr run problem.json --provider claude --tokens-only --max-tokens "$TOKENS" --out runs/two
```

The second option explicitly permits unknown subscription consumption. For a private plan configuration use `backend` set to `plan`, `models` such as `["codex","claude"]`, optional mappings in `roles`, `limits.max_tokens` and `plan_budget` with either `percent` or `tokens_only`. Pin model IDs with `codex:MODEL` or `claude:MODEL` when requiring model separation. See [configuration](protocol.md#configuration).

When tokens run out the current reply is retained. An interactive run can ask you to authorize a new round with an additional token amount and a fresh allowance under the same plan policy. Press Enter to stay paused. Otherwise use `--resume RESULTS` with a newly authorized budget. Inspect uncertain usage before continuing. Each round records previous usage separately.

## What the numbers mean

- **Role invocations** share a token ledger. Each admission starts at most one CLI process for the role. A CLI may make multiple internal requests. Plan dispatch is serial so two siblings cannot race past the same observation. Separate MARR processes have separate budgets.
- **Plan points** are the largest change from the initial reading of any tracked window per provider, added across providers. If Codex moves by 1 point on its short window and 0.2 on its weekly window, its charge is 1. A further 0.5 on Claude makes the shared charge 1.5 points. This is a conservative allocation rule across accounts with different capacities. It has no fixed conversion to money or tokens.
- **Measurement** is account-wide and can include other sessions, delayed reporting and rounding. A reported zero change can coexist with nonzero tokens. MARR only estimates association with a task by the interval between readings. Between-call movement is included in the run total. A charge cannot be attributed exactly to an individual actor.
- **Stopping** happens before another dispatch when a cap is reached. A call already in progress can overshoot percentage and token ceilings. Missing readings, a changed set of windows, a reset, a decreasing counter or a stale baseline stop measured work. A Claude observation older than five minutes is stale. Start a separately authorized run after a reset. Never rely on this mechanism as a provider billing cap.
- **Tokens** come from the CLI response. Codex reports cached tokens within the input count. Claude reports cache reads and writes separately, which MARR adds to input. Set a token threshold for every model round. The engine estimates admission from serialized request bytes, framing and the output allowance. CLI instructions and internal operations can make actual counts much larger. The output allowance is an estimate for native clients. Unknown or excessive usage blocks further dispatch.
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
