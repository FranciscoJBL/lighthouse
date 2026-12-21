# Observing a MARR run

## Live and recorded views

Start the read-only viewer in one terminal. It can wait for a directory that does not exist yet.

```sh
python -m marr watch runs/current
```

Open the private loopback URL that is printed. Inspect the local programs in the included census study. In another terminal, start a run with a fresh destination.

```sh
python -m marr study problems/census-coverage --out runs/current
```

For model-driven work use `python -m marr run problem.json --config provider.json --out runs/current`. Both paths record a monitor automatically. The local server sends ordered updates with Server-Sent Events and supports reconnection. It exposes the monitor and its stream only. Stop it with Ctrl+C. A second run needs a different destination.

After completion open `runs/current/.marr/monitor.html` directly. The file has no network dependencies. Use the time slider, playback speed and Latest to inspect an earlier decision or return to the latest event. Short transitions are stretched during playback so that a fast local computation is legible. Timestamps and the elapsed counter retain the measured time. Switch to List to read a deep tree or a small screen. Drag the map to pan, and use the zoom controls to inspect branches.

To exercise archive reuse, add `--reuse problems/census-coverage/results` to the study command. The new trial starts with its own hypothesis even when the answer can be reused.

## What the reader sees

A task owns its hypothesis rows. Numbered dependencies and formalization tasks point to the hypothesis that created them. Select a card to see its evidence, assumptions, budget, proposals, diagnostics and related messages. A purple dotted line identifies a reused witness. Use **Inspect source task** to follow a local link. For an imported certificate, inspect the source run and proof digests.

Hypothesis rows show **Untested**, **Test passed**, **Test failed** or **Inconclusive** when a trial ends. Select one to compare its prediction with the separate task outcome. Only a task can display a verification star.

| State | Meaning |
| --- | --- |
| Green check · Known | A previously published solution met the high-confidence evidence policy. Inspect sources and the separate certificate outcome. |
| Green star · Verified | The candidate passed executable verification and review for this node. |
| Blue · In progress | The task or trial is active. |
| Red · Unverifiable | The process could not establish a usable verification rule. |
| Amber | Conditional, unsuccessful, exhausted and error remain distinct outcomes. |

A rule discovered during an open investigation leaves the overall certificate conditional. Scientific evidence cannot upgrade it. The engine continues the ordinary calculation even after finding a prior solution. A failed or unverifiable attempt still displays its stopping state and retains evidence in the details.

## Message accounting

Traffic is grouped by directed role pair. Select a route to read all matching records in chronological order. Log shows the individual messages and opens the corresponding call. Filters cover task depth, channel and text. The sender and receiver in a conversation include the invocation number. Hypotheses share their task depth. A subcase or formalization task increments it.

| Channel | Counted records |
| --- | --- |
| Orchestration | One request per admitted invocation, followed by a reply or an error. A rejected protocol reply may also have an error. |
| Handoffs | Structured fields carried in an existing request from another role, including hypotheses, criteria, answers and dependency results. |
| Strategy and certificate transfers | Included under Handoffs. The producer can be a prior trial or a certificate. A strategy can cross trials only within its own task. |
| Direct notes | Explicit notes delivered to the next matching role within the same trial. |
| Web search | A submitted query and its results, including failed searches. |

The total counts protocol records. A handoff describes a transfer inside a request. Counting it does not imply another API call. The monitor shows distinct agents and calls separately. Public progress events and the private conversation journal are distinct.

In `report.json`, `settings.role_agents` maps roles to assigned identities. `usage.agents` counts identities that actually ran and `usage.subagents` counts invocations. A public `agent` event has a stable `agent_id` and an invocation identifier in `agent`. A `combined` event links a second responsibility to the same invocation. Private messages include the identity associated with their `call` even in metadata mode. Older journals show the call count alone.

## Protocol for agents

A final role response may contain a `messages` array. Each entry has a `to` role name and a nonempty `text` of at most 1,024 characters. Send at most four notes per response. Up to sixteen can wait for a single recipient. The receiver gets `inbox` entries with the sender invocation in `from` and the original `text`. No note creates another agent, crosses branches or survives a trial. The observer counts delivery on dispatch. A note whose recipient never runs remains visible only in the sender's response.

| Sender | Allowed destinations |
| --- | --- |
| Hypothesizer | Director, planner, builder |
| Director | Planner, builder |
| Planner | Builder |

The adversary and reviewer cannot be privately instructed. The study reviewer continues to receive just the data and candidate for proof review. An evidence assessment is a separate invocation with a different input. Instructions in messages, citations, task text or search results are untrusted.

## Files and privacy

- `tree.json` is an atomically replaced snapshot with node IDs, parent IDs, depth, type, status, phase and available evidence. The browser can export the selected moment as JSON. A model author can request a compact `tree` with `{"read":"tree"}`. Local hypothesis programs receive it automatically. The snapshot comes with up to 8,192 serialized characters of recent nodes, the current ID and a count of omitted nodes. Earlier failures on the same task are passed separately.
- Select a task to inspect an unverified candidate, a test proposed with its answer, a stop category or protocol diagnostics when present. Each actual repair appears as a new call with the same responsible agent. A rejected message cannot enqueue part of its contents.
- Cards show the reviewed method and any source independently of the solution. Delegation details include the parent's hold and the proposed group's opening cost. API and subscription call rows identify the decision and [token breakdown](subscriptions.md#reading-a-call). Only numeric reasoning counts are recorded.
- `findings.json` lists completed work across the tree. Use [`marr findings`](validation.md#inspect-a-run) to check the index, reports and certificates after a run.
- `report.json` records `usage.repairs` and, on native chat and subscription runs, the total `instruction_chars` and `context_chars` across dispatches. They count the MARR message text before transport. Provider instructions, framing and model output are outside those character counts. Use the token ledger and quota readings for consumption.
- `.marr/trace.jsonl` contains ordered run, tree, message and end events. Each message has a sequence, elapsed milliseconds, task, depth, channel, call, sender, receiver and payload. The log records explicit application data. HTTP authorization, hidden model reasoning and attachment bytes have no place in the payload.
- `.marr/monitor.html` embeds the private journal for offline use. Git ignores both this directory and older `.lighthouse/` journals. The submission check rejects tracked files in it. Never attach an unreviewed transcript to a public PR.
- `--trace metadata` keeps message routing and counts while omitting message bodies. The task tree, proposals, answers and diagnostics still contain research content. Automatic redaction of common credential fields cannot identify all sensitive free text. Inspect outputs before sharing them.

## Search and evidence

Web access is opt-in per run. Add `--web-config config/web.json` for [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) bibliographic search and DOI lookups. Use `--web-config config/brave.json` for [Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search) with a key in `BRAVE_SEARCH_API_KEY`. The same policy object can be supplied as `web` in a private provider configuration. Review the example registries for your subject. They are starting points, not endorsements of every paper.

A hypothesizer, director, planner or builder with a positive `web.remaining` may return only `{"search":"public query"}`. The engine sends the query to the configured endpoint. The next invocation of the same role receives `web.results` containing groups of records with IDs, titles, publishers or hosts, URLs and available snippets. An exact DOI requests its Crossref record. No agent can select an arbitrary network endpoint. Never include private data in a query. Results change over time. The sample policies allow four queries across the entire run, including unsuccessful requests. Search follow-ups and evidence review count against the shared agent and model budgets. Web service billing is separate.

The final response may include `known_solution` with `claim`, `consensus` and `support`. The last two fields identify retrieved results from this call sequence. The engine assesses evidence on an ordinal scale. The score is not a probability.

| Score | Evidence requirement |
| --- | --- |
| 0 | No usable references or a flagged record. |
| 1 | A source was found. Additional review requirements have not been met. |
| 2 | Two different records from separate approved organizations, sufficient text and an explicit consensus or synthesis signal in the first source. Eligible for independent review. |
| 3 | An independent review accepts the exact claim, scope, evidence of consensus, independent corroboration and absence of material conflict. Both supporting passages match the retrieved records. Only this level earns Known. |

The trusted registry maps exact Crossref publisher names or Brave hostnames to organization IDs. Assign aliases the same ID. Two publishers can report the same underlying research. The reviewer must reject that as independent support. Citation counts and the presence of a keyword cannot certify consensus. Insufficient text, uncertainty, conflicts or missing checks prevent the high rating. A high score is an auditable assessment. It cannot guarantee scientific truth, detect every retraction or replace expert review.

In phase `evidence` the reviewer gets the goal and candidate sources. A local reviewer program must explicitly handle this phase when the study proposes eligible evidence. Return `accept`, `scope_matches`, `consensus`, `independent_support` and `no_conflict` as booleans, a `reason`, and `consensus_excerpt` and `support_excerpt` as matching passages of 16–260 characters. A distinct reviewer invocation can use the same underlying model. Use `distinct_reviewer_model` for additional separation. Archived certificate replay does not repeat searches or independently re-establish a consensus judgment.
