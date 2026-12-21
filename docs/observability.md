# Observing a MARR run

## Live and recorded views

Start the read-only viewer in one terminal. It can wait for a directory that does not exist yet.

```sh
python -m marr watch runs/current
```

Open the private loopback URL that is printed. Inspect the local programs in the included census study. In another terminal, start a run with a fresh destination.

```sh
python -m marr demo --out runs/current
```

For model-driven work use `python -m marr run problem.json --config provider.json --out runs/current`. Both paths record a monitor automatically. The local server sends ordered updates with Server-Sent Events and supports reconnection. It exposes the monitor and its stream only. Stop it with Ctrl+C. A second run needs a different destination.

After completion open `runs/current/.marr/monitor.html` directly. The file has no network dependencies. Use the time slider, playback speed and Latest to inspect an earlier decision or return to the latest event. Short transitions are stretched during playback so that a fast local computation is legible. Timestamps and the elapsed counter retain the measured time. Switch to List to read a deep tree or a small screen. Drag the map to pan, and use the zoom controls to inspect branches.

## What the reader sees

The graph places each problem under its first parent. Dashed links show additional requesters or earlier work. Open a card for its success criterion, method source, outcome, references, hypotheses, challenges, files and usage. Hypothesis cards retain their own prediction outcomes.

| Appearance | Meaning |
| --- | --- |
| Green with a star | Executable validation passed and the verifier accepted the result. |
| Green with a check | Prior consensus met the separate literature policy. |
| Blue | Investigation, verification or source review is underway. |
| Red | The current approach ended without a solution. |
| Amber | A pending decision can be resumed with fresh authority. |

## Message accounting

Inspect numbered messages by sender, receiver, problem and depth. The journal records requests, replies, dependency handoffs and enabled search traffic. Message counts differ from model invocations. Agent identities are separate from the calls they make. Dependency results return through the next parent context. Use the graph or select a conversation for details.

## Files and privacy

- `tree.json` is the live snapshot. The final `graph.json` includes all problem IDs, parents, dependencies, hypotheses, statuses and references. A researcher can request this graph with `{"read":"tree"}` or one record by ID.
- `findings.json` lists completed work. Use [marr findings](validation.md#inspect-a-run) to recheck the archive. Keep the prior round for its own trace.
- `report.json` records `usage.repairs` and, on native chat and subscription runs, the total `instruction_chars` and `context_chars` across dispatches. They count the MARR message text before transport. Provider instructions, framing and model output are outside those character counts. Use the token ledger and quota readings for consumption.
- `.marr/trace.jsonl` contains ordered run, tree, message and end events. Each message has a sequence, elapsed milliseconds, task, depth, channel, call, sender, receiver and payload. The log records explicit application data. HTTP authorization, hidden model reasoning and attachment bytes have no place in the payload.
- `.marr/monitor.html` embeds the private journal for offline use. Git ignores both this directory and older `.lighthouse/` journals. The submission check rejects tracked files in it. Never attach an unreviewed transcript to a public PR.
- `--trace metadata` keeps message routing and counts while omitting message bodies. The task tree, proposals, answers and diagnostics still contain research content. Automatic redaction of common credential fields cannot identify all sensitive free text. Inspect outputs before sharing them.

## Search and evidence

Web access is opt-in per run. Add `--web-config config/web.json` for [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) bibliographic search and DOI lookups. Use `--web-config config/brave.json` for [Brave Web Search](https://api-dashboard.search.brave.com/documentation/services/web-search) with a key in `BRAVE_SEARCH_API_KEY`. The same policy object can be supplied as `web` in a private provider configuration. Review the example registries for your subject. They are starting points, not endorsements of every paper.

A researcher with a positive `web.remaining` may return only `{"search":"public query"}`. The engine sends the query to the configured endpoint. The next invocation of the same role receives `web.results` containing groups of records with IDs, titles, publishers or hosts, URLs and available snippets. An exact DOI requests its Crossref record. No agent can select an arbitrary network endpoint. Never include private data in a query. Results change over time. The sample policies allow four queries across the entire run, including unsuccessful requests. Search follow-ups and evidence review count against the shared agent and model budgets. Web service billing is separate.

The final response may include `known_solution` with `claim`, `consensus` and `support`. The last two fields identify retrieved results from this call sequence. The engine assesses evidence on an ordinal scale. The score is not a probability.

| Score | Evidence requirement |
| --- | --- |
| 0 | No usable references or a flagged record. |
| 1 | A source was found. Additional review requirements have not been met. |
| 2 | Two different records from separate approved organizations, sufficient text and an explicit consensus or synthesis signal in the first source. Eligible for independent review. |
| 3 | An independent review accepts the exact claim, scope, evidence of consensus, independent corroboration and absence of material conflict. Both supporting passages match the retrieved records. Only this level earns Known. |

The trusted registry maps exact Crossref publisher names or Brave hostnames to organization IDs. Assign aliases the same ID. Two publishers can report the same underlying research. The reviewer must reject that as independent support. Citation counts and the presence of a keyword cannot certify consensus. Insufficient text, uncertainty, conflicts or missing checks prevent the high rating. A high score is an auditable assessment. It cannot guarantee scientific truth, detect every retraction or replace expert review.

In phase `literature` the verifier gets the goal and candidate sources. A local reviewer program must explicitly handle this phase when the study proposes eligible evidence. Return `accept`, `scope_matches`, `consensus`, `independent_support` and `no_conflict` as booleans, a `reason`, and `consensus_excerpt` and `support_excerpt` as matching passages of 16–260 characters. A distinct reviewer invocation can use the same underlying model. Use `distinct_reviewer_model` for additional separation. Archived certificate replay does not repeat searches or independently re-establish a consensus judgment.
