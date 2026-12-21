# MARR 1.0 protocol

## Problems and decisions

Input has nonempty `problem` and `success` strings, optional bounded `data` and an optional pinned `contract`. Each role returns one JSON object. The [decision instructions](../marr/decisions.py) describe the current decision. When proposing a check, the researcher sees the kernel vocabulary immediately. Request extended syntax and representation limits with `{"read":"formats"}`. A supplied input contract stays pinned.

### Researcher

A complete direct decision for the divisibility question in the README follows.

```json
{
  "answer": false,
  "evidence": {"factor": 2, "quotient": 9137},
  "contract": {
    "kind": "claim",
    "format": "A negative verdict with a proper factor",
    "predicate": "answer['value'] == 0 and 1 < answer['evidence']['factor'] < data['n'] and data['n'] % answer['evidence']['factor'] == 0"
  }
}
```

The answer and the witness have separate roles. The `claim` adapter gives the restricted predicate a dictionary containing `value`, `evidence` and `refs`. Boolean verdicts are represented as 1 and 0 in that dictionary. The report preserves the original JSON answer. A `python` predicate instead checks the raw bounded answer. A proposed one-sided method may establish a negative answer by exhibiting a factor. It cannot certify primality on failure.

Evidence can be nonempty text, an object, a list, or a list of existing digest strings under `refs`. List assumptions separately under `assumptions`. A candidate can precede its method. A later `contract` alone checks the retained candidate. An `evidence` update alone keeps the answer, assumptions and refs unless explicitly replaced. A new `answer` requires its own evidence or references. Superseded witnesses remain available by digest. The researcher may also supply a `hypothesis`, a textual `test` and an executable prediction `check` over the original answer. A failing prediction never substitutes for a verified negative answer.

### Prerequisites

```json
{
  "need": [
    {"problem": "Find a feasible route.", "success": "Return an admissible path and cost.", "why": "Establish an upper bound."},
    {"problem": "Find a matching lower bound.", "success": "Give a feasible potential.", "why": "Prove minimality."}
  ]
}
```

A child inherits the supplied data unless the request sets `data`. It may have its own fixed contract. The parent receives summaries and can inspect a complete record by ID. For a validation problem use `{"need":[{"purpose":"validation","why":"The candidate needs a test of optimality."}]}`. A validation child receives the original target and, when available, the parent's `target_candidate`. It returns a method as its answer and a calibration as its contract. A reviewed method can check a retained candidate without another parent decision. It can in turn request validation of that calibration. See [validation](validation.md).

Return `{"dead_end":"The available observations cannot distinguish the alternatives."}` to stop this approach. A parent receives the explanation. A root dead end may be reopened with new resources.

### Verifier

A passing computation triggers a separate decision with the question, contract, candidate, evidence references, validation result, attachments and dependency summaries. Read more evidence as needed. Explain which relevant failure the method excludes. Challenge a check that merely restates the proposed answer, even if the answer happens to be correct. Return `{"accept":true,"reason":"..."}` or reject with a concrete objection. On rejection, `invalid_method: true` withdraws an unpinned rule and returns it to the researcher with the review reason. An acceptance cannot also flag a method as invalid or submit a counterexample. A `counterexample` must actually pass the challenged check to be retained as a false positive. Treat imported negatives as claims subject to inspection. To overrule disputed negatives, list all their IDs in order under `resolve` and explain the decision. The separate literature phase uses the [consensus protocol](observability.md#search-and-evidence).

### Correction and retrieval

A malformed response returns a diagnostic in `repair` to its author. If the contract alone failed, `rejected` focuses on that contract and any pending request. Keep the original criterion. Each model call uses the ordinary allowance. Repeated identical work pauses an unmetered deterministic program.

MARR stores evidence by digest. The working window controls how much supporting material accompanies one decision. It never truncates stored evidence. Recent reads, the rejected field, candidate evidence and dependency answers share the window. The runtime also checks the actual request reservation, including escaped data, instructions and output. Optional material that cannot fit stays accessible by reference. The question, current answer, contract and other required context still need to fit the round budget.

- Read the graph with `{"read":"tree"}`, a problem with `{"read":"P1"}`, or evidence by SHA-256 ID. Use `offset` and optional positive `length` in bytes. A request returns a `resource` with ID, offset, total size, `next_offset` and UTF-8 text or base64. Stop when `next_offset == size`. A page may shrink to fit the remaining allowance.
- A larger resource defaults to half the window per page so adjacent pages can travel together. Recent pages appear in `previous_resources`, newest first, while they fit. A short `note` on a read carries findings until replaced or the decision ends. Stateless sessions should retain key observations in that note.
- Add `"artifacts":[{"name":"calculation.txt","text":"..."}]` or use `base64` for binary content. Portable basenames only. Limits are 16 files per reply, 256 KiB each and 16 MiB in total. Files stay inert.
- Search is opt-in. Send `{"search":"public query"}` by itself. See [retrieval and privacy](observability.md).

## Local programs

Place `problem.json`, `researcher.py` and `verifier.py` in a trusted directory. Run `marr study DIRECTORY --out NEW_RESULTS`. Each program runs in its own Python process with one JSON context on stdin and one JSON decision on stdout. Programs have normal user privileges. Inspect their source before running. The engine fingerprints both programs and checks for changes.

Common context fields include `id`, `goal`, `level`, `dependencies` and available `contract` or `candidate`. Level counts method nesting. A method problem includes `target`. Researchers receive recent diagnostics and requests. Verifiers receive a `phase` of `validation` or `literature`. Examples of separate algorithms are in [the v1 tests](../tests/test_v1.py).

The Python API accepts a trusted offline object declaring `offline = True` and implementing `ask(role, model, context)`. Use `await Research(agents=programs, output=directory).run(problem)`. Custom code is responsible for its own independence and any external activity. The native chat and plan adapters meter model calls.

## Configuration

| Field | v1 behavior |
| --- | --- |
| `models`, `roles` | Allowlisted model IDs and optional researcher/verifier assignments. Both default to the first ID. |
| `distinct_reviewer_model` | Require distinct model IDs for author and verifier. |
| `limits.max_tokens` | Required for model work, shared across the round. Zero blocks model calls. |
| `limits.evidence_bytes` | Shared working window for supporting material per decision, 1–512000 source bytes. Default 16384. JSON uses MARR's canonical encoding and files use raw bytes. |
| `limits.max_agents` | Maximum identities including a reserved verifier. Default 6. Fewer than two pauses the run. |
| `limits.max_parallel` | Maximum concurrent decisions. Default 3 for chat and offline work, 1 for subscription runs. |
| `limits.max_output_tokens` | Default 1024. An admission estimate on subscription clients. |
| `limits.request_seconds`, `limits.verify_seconds` | Default 90 and 5 seconds. |
| `plan_budget` | Supply `{"percent":N}` or explicit `{"tokens_only":true}` for subscriptions. |

Remove `max_depth`, `max_meta_depth`, `max_subdivisions`, `max_hypotheses`, `max_retries`, `max_repairs` and `max_subagents` from old configurations. Use `researcher` and `verifier` for role assignments. The old `--mode` and trial limit flags are retired. The chat endpoint must accept non-streaming messages and `max_completion_tokens` and return `choices[0].message.content` and `usage`. Supply a private `key_env` for credentials and optional `prices` per million tokens by model.

## Migrating local studies

All new runs use the same two roles. Combine proposal, planning and construction in `researcher.py`. Move independent checks and challenges into `verifier.py`. Each program receives its current decision context. A partial pair or identical program files will fail before execution.

The original census, clock and Metro studies predate this interface. A small input adapter recognizes their exact input and program fingerprints. It passes the published data to the original builder and the candidate answer and data to the original reviewer. The current engine still compiles and validates the result and writes format 5. Changes to a question or program require the current two-file protocol.

For archives in formats 2–4, `marr replay` and `marr findings` check the existing record without running the original research programs. Use the historical revision to reproduce the old sequence of roles and costs. The [archived evaluation](../evaluation/README.md) deliberately loads its pinned code in separate processes.

## Archive and resume

Format 5 stores the root report at `tasks/REPORT.md` and one directory per shared problem under `tasks/subcases/Pn/`. Reports link dependencies with their reasons and local `artifacts/`. The flat directory layout avoids duplicating shared work. Logical relationships are recorded in `graph.json`. The complete checkpoint is `report.json` together with `knowledge/`, `proofs/`, task files and indexes.

Use `marr run --resume RESULTS` with a fresh provider and budget authorization, or `marr study DIRECTORY --resume RESULTS` for trusted programs. A new destination is required. The original problem, pending decisions, completed findings and prior usage survive. The previous directory retains its private conversation log. Preserve each round. Archive checks detect inconsistency and recompute certificates. They cannot authenticate authorship.
