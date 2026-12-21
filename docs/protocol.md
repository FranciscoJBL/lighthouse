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

`limits.max_agents` caps distinct logical agents across the tree. Use `--max-agents N` to override the default ceiling of six. All compatible author roles assigned to the same model share one owner at every ceiling. The adversary and reviewer have separate owners, including when all roles use the same model. A local study keeps its four separate programs. Raising a ceiling never creates a duty to fill it.

Each task checks required owners before starting. A pinned root skips direction. A planner may be unnecessary. Dispatch rechecks the run-wide cap before each call. An insufficient cap yields `exhausted`. Custom adapters receive `agent_id` and must keep independent contexts isolated. To separate author roles explicitly, assign different models.

A provider can omit all optional fields and continue through the separate requests. Put shared artifacts, assumptions and messages at the top level.

| Request | Optional fields | Effect |
| --- | --- | --- |
| Hypothesizer with `can_answer` | `answer` plus `evidence` or a text `explanation` | Submit a candidate alongside `hypothesis` and `test`. The report marks `hypothesis_timing` as `co_proposed`. |
| Hypothesizer or exploring builder with `can_delegate` | `need` as a task object or list of tasks | Ask necessary subquestions before the check is complete. Each needs `problem`, `success` and `why`. Omit `data` to inherit it. |
| Hypothesizer with `also=director` | `"director":{"contract":...,"limits":{}}` or `"director":{"obstacle":"..."}` | Propose an initial rule for an unpinned goal. |
| Planner with `also=builder` | `"builder":{"answer":...,"explanation":"..."}` | Submit the first candidate when `tasks` is empty. |

When a dependency is requested, the parent waits for all child results and asks for synthesis. A premature answer cannot substitute for that work. A pending note for a second responsibility can require a separate request. A joint reply uses one call and one output allowance. Every accepted result still needs a challenged rule, a certificate, verification and independent review.

## Validation methods

The same contract field selects an installed [validation method](validation.md#executable-methods). A director can identify an obstacle instead of supplying a rule. A formalization task starts at step 0 and seeks a method that accepts a satisfactory result and rejects a relevant failure. A method can earn a `validation` record before any answer is approved. `method_source` identifies a rechecked import. Neither field authorizes bypassing proof review.

## Exploration and context

An author can supply `evidence` as a nonempty string, JSON object or array. The limit is 12,000 characters after trimming text or serializing structured evidence as compact, sorted JSON with ASCII escapes. The engine keeps the existing text `explanation` field for review and archives. Decode that field with a JSON parser to recover structured evidence. When both fields are present, the explicit `explanation` takes precedence. Use [artifacts](#attaching-files) for larger files. Source code in evidence stays inert. A valid representation makes a candidate available for checking and confers no verification status.

A director can return an `obstacle` when a check is missing. A builder receiving `phase=explore` may respond with a candidate, a necessary dependency when enabled, or an obstacle. The director can see the candidate when formalizing the rule. The model adversary and rule reviewer receive the actual check without a separate field for the provisional solution. Each child author receives `parent` with the immediate trial ID, hypothesis, test and reason for the dependency. A nested target inherits identical `data` from the enclosing goal on model requests. Archives retain the full goal.

An author can request `{"read":"tree"}` or `{"read":"formats"}` as the entire reply. The next request includes the bounded tree or optional protocol details. Each resource is available once per exchange. Each follow-up consumes the ordinary call and token budget. Custom and study hypothesis programs retain the automatic tree. Judges cannot request this additional context.

## Correcting a response

Field errors distinguish missing, empty, mistyped and oversized data. For a rejected predicate the director can receive targeted syntax feedback. The engine never rewrites a predicate or relaxes a pinned criterion. A check that simply compares the answer to the author's proposed result can still fail independent review.

A failed representation does not invalidate the knowledge it represents. MARR can unwrap a single JSON fence. Duplicate keys, ambiguous objects and nonfinite numbers fail validation. A malformed response, message or contract can trigger a fresh request to the responsible agent with `repair.reason`, `repair.attempt` and, when available, the previous structured object up to 12,000 serialized characters with sensitive fields filtered. Return a complete corrected object. A malformed optional director proposal is corrected separately so a valid hypothesis and candidate survive.

Set `limits.max_repairs` or `--max-repairs` from 0 to 10. The default is one extra call per malformed response. Each dispatched repair counts toward all ordinary spending limits and `usage.repairs`. It consumes no scientific retry, hypothesis or depth. Local study programs have no repair dialogue. A valid negative review or a counterexample follows the scientific retry policy.

| Outcome | Interpretation |
| --- | --- |
| `failed` with `invalid_reply` or `invalid_contract` | Protocol repair ended. The trial stops without advancing to another hypothesis. |
| `failed` with `formalization_failed` | The check remains unresolved at the allowed depth. Another hypothesis may help. |
| `exhausted` | A budget blocked further work, even if a candidate exists. |

The diagnostic category lives in `stop_kind`. A pending `unverified_candidate` stays separate from an accepted `answer`. A failed attempt stays in the attempt history. A failed run cannot serve as a verified source for reuse.

## Coordination fields

- A planner receives `delegation` with `finish`, `per_child`, `affordable`, `parent_tokens` and `opening_tokens`. This is a limit on delegation at planning time. The engine rechecks actual capacity before dispatch.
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
| `findings.json` | Reviewed methods and checked witnesses, with separate statuses, assumptions and dependencies. See [offline inspection](validation.md#inspect-a-run). |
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
