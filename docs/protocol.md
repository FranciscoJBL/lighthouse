# Role and file protocol

Every investigation begins with a hypothesis. Limits belong to execution settings. A program reads one JSON object from standard input and writes one JSON object to standard output. Use standard error for diagnostics. The reference implementation is [study.py](../marr/study.py).

## Local roles

| File | Receives | Returns |
| --- | --- | --- |
| `hypothesizer.py` | `goal`, `data`, one-based `number`, `failures` and a compact `tree` | Nonempty strings `hypothesis` and `test` describing the proposition and a falsifying observation. |
| `adversary.py` | `data` and `contract` | `probes` containing one to three objects with `answer` and `reason`. |
| `builder.py` | `data`, `contract`, `previous` | `answer` and a concise `explanation`. The first attempt has a null `previous`. |
| `reviewer.py` | Only `data` and `answer` | Boolean `accept` and a nonempty `reason`. Check by an independent method. |

The adversary and builder also receive the current `hypothesis` and `test`. A failure entry includes the earlier ID, proposition, test, outcome, rejection stage, reason and attempt diagnostics. History is local to one task. A proposal can change the method without changing the original goal or pinned rule. Do not script successive responses or encode expected answers.

A local study runs trusted programs with the operator's permissions. Each invocation has its own Python interpreter. The default local limits are 48 role invocations, one additional candidate attempt per trial and zero tokens in the built-in HTTP client. Override the shared ceiling with `--max-subagents`. It can stop before reaching its hypothesis limit. Use `run` for recursive planning or rule discovery.

A new local study needs all four programs. For the three published studies that predate step 0, the exact canonical digest of `problem.json` selects a [bundled hypothesis program](../marr/examples) when the local file is absent. A local `hypothesizer.py` takes precedence. Replay uses the original records without executing any role.

## Model and custom roles

The [chat protocol](../marr/chat.py) adds a director and planner. The director may tighten limits, propose a criterion or report an obstacle. The planner supplies `tasks` with `problem`, `success`, `why`, optional `data` and optional reduced `limits`. Every dependency starts with its own hypothesis. Every request gets the goal, formalization level and remaining allowances. The model reviewer receives phase-specific context. Set `distinct_reviewer_model` to require its own model ID.

Python callers can implement `ask(role, model, context)` and use `Research(settings, agents=provider, output=path)`. The default for custom accounting is unknown. Declare `offline = True` only for strictly local computation. An adapter must enforce its own provider limits. See [the engine](../marr/engine.py) for the call boundary.

For a [subscription run](subscriptions.md), the same role instructions are sent through a local provider CLI. A role can see `remaining.plan_points` when the user requested a percentage allowance. Only native transport metadata can settle a charge. Never use account usage or tokens claimed in an agent answer. The CLI host, any assistant writing the study and the roles invoked by the engine are separate accounting boundaries.

## Sharing responsibilities

`limits.max_agents` caps logical agents for the entire run. The CLI flag `--max-agents N` overrides that setting. The default of six preserves separate roles. The engine combines same-model author roles only as needed, preferring roles that can share one response. Challenge and review always have separate owners. A local study keeps its four distinct programs. No branch can change the assignment or raise the cap.

With a single model the following assignments are possible.

| Cap | Author responsibilities per agent | Independent agents |
| --- | --- | --- |
| 6 or more | Hypothesizer, director, planner and builder each have their own agent | Adversary and reviewer |
| 5 | Hypothesizer with director, separate planner and builder | Adversary and reviewer |
| 4 | Hypothesizer with director, planner with builder | Adversary and reviewer |
| 3 | One agent handles all four author roles | Adversary and reviewer |

Each task checks its required owners before dispatch. A pinned root skips direction. Children need a director. An insufficient cap, including zero, yields `exhausted`. A provider sees fresh requests with the ordinary role-specific context. Custom Python adapters also receive `agent_id`. Keep reviewer state isolated even when calls use the same model.

For compatible roles MARR may offer one extra responsibility in `also`. A provider can omit the extra field and receive the ordinary separate request. Return the primary response as usual and put any shared artifacts, assumptions or messages at the top level.

| Request | Optional response field | When it applies |
| --- | --- | --- |
| Hypothesizer with `also=director` | `"director":{"contract":...,"limits":{}}` or `"director":{"obstacle":"..."}` | First proposal for an unpinned rule. The usual challenge and contract review still apply. |
| Planner with `also=builder` | `"builder":{"answer":...,"explanation":"..."}` | First candidate when `tasks` is empty. Compilation, verification and proof review still apply. |

Pending notes to the second role require a separate request. A plan with dependencies waits for all child results before construction. A repair always gets a new call with feedback. A combined reply counts once against `max_subagents` and uses one output allowance. Delegation still protects enough calls for separate responses.

## Coordination fields

- A planner receives `delegation` with `finish`, `per_child`, `affordable` and `parent_tokens`. This is a limit on delegation at planning time. The engine rechecks actual capacity before dispatch.
- A final reply from any role can include `alternative` with two nonempty strings, `strategy` and `test` (up to 1,024 characters each). A subsequent builder repair or hypothesis call can receive `strategy` with the same fields plus `sender` and `trial`. Each proposal is delivered at most once within its task.
- Any final reply can include `assumptions`, a list of up to eight nonempty strings of at most 1,024 characters each.
- At level zero a hypothesis reply can add `check`, a separate predicate string over `answer` and `data`. The engine evaluates it only on an accepted witness. Keep the ordinary `hypothesis` and `test` fields even when supplying a check.
- A version 4 run records per-trial `claims`, archive fingerprints in `imports` and a `reuse` reference for each successful reuse. See [coordination](coordination.md) for the trust boundary and flags.

## Messages and prior evidence

An allowed sender can add `messages` to a final response. The orchestrator delivers those notes through `inbox` within the same trial. No direct message may reach the adversary or reviewer. Each request also records the structured fields transferred from other roles.

When web access is enabled, an eligible agent can return a single `search` field. A follow-up receives the query and sources in `web.results`. A proposed `known_solution` can trigger a separate reviewer call with `phase` set to `evidence`, the goal and the source records. The ordinary local proof reviewer still receives only the data and answer. See [the monitoring guide](observability.md) for allowed routes, limits, evidence fields and scoring.

## Attaching files

Any role can include an optional `artifacts` array. An entry must contain a portable `name` and exactly one of `text` (UTF-8) or `base64` (binary). No filesystem paths or executable actions are accepted. Filenames can use ASCII letters, digits, periods, hyphens and underscores, starting with a letter or digit. They are at most 120 characters. Names are unique without regard to case inside one response. Separate role calls have separate directories.

The limits are 16 files per reply, 256 KiB per decoded file, 16 MiB per run and 512,000 characters for a complete canonical JSON response. Model output and token ceilings can impose smaller limits. A script or binary file is stored as supplied. Its presence never makes the file trusted or extends what the certificate checks.

## Evidence layout

Paths below are relative to `problems/<slug>/results/`. Each task can recursively contain any of the three child directories.

| Path | Purpose |
| --- | --- |
| `report.json`, `events.jsonl`, `report.html` | Run record, chronological events and offline log. |
| `tree.json` | Current task and hypothesis state, including prior evidence when available. |
| `regressions.json` | Target-scoped negative cases, including the candidate, judgment and fingerprint. Inspect before import or publication. |
| `.marr/` | Private message journal and interactive replay. Excluded from submissions. |
| `proofs/` | Compiled certificates with distinct task and attempt identifiers. |
| `tasks/REPORT.md` | Central problem, criterion, outcome and links to child reports. |
| `tasks/artifacts/<role-call>/` | Files created by a particular role invocation. |
| `tasks/subcases/<n>/` | A dependent task with its own report, files and descendants. |
| `tasks/formalization/` | The task of finding a verifiable criterion. |
| `tasks/prior/<n>/` | Earlier hypothesis and its entire subtree, including unsuccessful attempts. |

The final trial occupies the task directory. Only earlier trials use `prior/`. Each report lists attachment hashes and certificate links. Replay checks report consistency and the complete file inventory, and re-evaluates the selected certificate path. Earlier rejected hypotheses remain available for inspection. These records do not authenticate a publisher. Read them in a trusted revision.

The `paper` command adds this hierarchy to the manuscript. The `pr` command emits a review description with links pinned to the exact submission revision. Neither command pushes changes or merges a PR.
