# What a research certificate can establish

MARR technical report · Version 0.9.0 · December 2026

## Abstract

A successful computation can answer the wrong question. MARR keeps the question, criterion, candidate answer and review decision as distinct records. Its central design choice is to freeze the criterion before construction and to test that criterion with an adversary. An independent verifier executes a certificate against the recorded input. A reviewer can still reject a mechanically valid answer. This report describes what a reader can reproduce, which judgments remain open and how a result reaches human review.

## Design principle

Prefer general rules from which useful behavior can emerge. Before requiring a new sequence of actions, identify the desired outcome and ask whether existing constraints already suffice or whether one can be removed. Test a proposed rule against interactions with the rest of the system. Prescribe the behavior directly when a simpler rule cannot provide the required reliability. Verification, independent review, data boundaries and spending limits remain explicit guarantees.

## The unit of work

MARR takes a question, a success criterion and optional data. The same rule governs the root, each dependency and each attempt to discover a criterion. Start at step 0 with a hypothesis and an observation that could disprove it. Keep the question fixed while the approach changes.

| Stage | Decision |
| --- | --- |
| 0 · Hypothesis | What do we predict, how could it fail and what did earlier trials teach us? |
| 1 · Formalization | Can a check express the original goal? Preserve any supplied criterion. |
| 2 · Decomposition | Which dependencies are necessary and affordable? Each starts at step 0. |
| 3 · Verification | Does the candidate pass the executable criterion and independent review? Repair it under the same rule if possible. |
| 4 · Reporting | Record the answer, prediction outcome and limitations separately. For a retryable failure, return to step 0 within the remaining budget. |

The hypothesis agent receives the earlier propositions, proposed tests, statuses, failure stages, reasons and attempt diagnostics for the same task. Case and whitespace differences cannot turn an identical proposal into a fresh trial. Detecting paraphrases still depends on the agent and reviewer. The default cap is three proposals per task, including the first. The director can tighten a local cap. Descendants cannot increase an inherited allowance.

Failure to find a candidate says something about a particular method and budget. It does not generally disprove a hypothesis. The portable certificate continues to check the encoded answer. A claim about the hypothesis itself requires a criterion that encodes that claim. The record therefore separates hypothesis history from the final verification decision.

## Two execution paths

**Open investigation.** A director proposes a boolean predicate for the requested outcome. If the translation fails, a bounded meta-task seeks an executable contract. It uses positive and negative cases chosen before candidate construction. An exception cannot count as a successful negative classification. A planner may create dependent subproblems. Siblings can run concurrently, but every dependency must succeed and the parent must still satisfy its own rule.

**Pinned computational study.** An investigator defines the question, source snapshot and predicate before running separate programs. A hypothesis program proposes the prediction before the answer is computed. The adversary challenges the rule, the builder computes a witness and the reviewer checks it by another method. This route skips model-driven planning and discovery. It is appropriate for a bounded empirical question whose criterion can already be stated precisely. The program path records executable fingerprints and runs with an HTTP token allowance of zero.

## The acceptance boundary

For data D, a witness w and criterion C, the mechanical claim is C(D, w) = true. The stronger claim that C captures the research question also depends on a valid operational definition and appropriate input data. A correct inequality cannot fix a miscopied census table. A correct count of clock transitions cannot predict future law.

The adversary offers alternative witnesses on the same input. A candidate that passes C reaches a reviewer who is not given the adversary's accusation. If the reviewer rejects it, the system records a false positive. For a discovered criterion, the director may repair the defect under the retry limit. For a pinned criterion, the investigation stops so that its author can revise the question openly. A rejected constructive attempt returns to the builder with its diagnostic and the same rule.

Failing to find a counterexample only describes the search performed. It does not establish general equivalence. Reports must identify the tested domain and any exclusions.

## Evidence and independence

An agent may assume multiple responsibilities unless doing so compromises the independence of a decision. MARR assigns each responsibility to one agent for the whole run. The adversary looks for false positives. The reviewer judges the legitimacy of any passing challenge and evaluates the proposed rule and final witness. These decisions require separate agents because the reviewer can judge work produced by both the researcher and the adversary.

The [assignment policy](protocol.md#sharing-responsibilities) preserves model choices across retries, concurrent children and formalization tasks. Each model request still starts with isolated context. Sharing an agent permits an adjacent pair of responsibilities to share a response. It never opens a private channel to a judge. A single model can still make correlated errors across separate invocations. Set `distinct_reviewer_model` to require a different reviewer model ID.

The compiler packages the input, predicate and witness with a restricted interpreter. The verifier rebuilds the expected bytes before launching a separate Python process. The interpreter permits exact integer arithmetic, comparisons, indexing, bounded generators and named aggregates. It excludes arbitrary imports and method calls. Its limits include 300,000 evaluation steps, 4,096-bit integers and ranges of at most 100,000 elements.

The verifier and compiler share the kernel. A defect in that kernel can affect both. Study review therefore receives the original data and answer without the construction rationale. Separate processes improve isolation of state but do not prove independence of authorship or source quality. Trusted study programs execute with the operator's permissions. They require code review.

## How the rules interact

The engine [keys negative and positive evidence differently](coordination.md). A confirmed counterexample belongs to a target and survives a change of predicate. A reusable witness also requires the exact predicate and format. Each consumer challenges its contract and independently checks the witness. A shared result adds a link to the execution tree, forming a graph without changing the ownership of the task reports.

A proposed strategy needs a distinguishing test. Suggestions compete for existing repair and hypothesis calls. No suggestion authorizes extra work. The first accepted witness ends the search. Arrival order can affect which alternatives are tried. A cached witness can also leave alternatives unexplored. Neither reuse nor early stopping establishes optimality unless the criterion expresses it.

Every trial records its own solution outcome, witness-level prediction result, literature assessments and assumptions. A solution can pass a contract while a separate prediction fails. A prediction can pass without proving the general claim. A discovered criterion remains conditional even when its witness was reused from an earlier run.

## Observing a decision

The orchestrator records the explicit data passed between roles. Each entry identifies its task, depth, invocation, sender, recipient and place in the sequence. A directed transfer can be part of a request that is already counted. A note can reach a later role in the same trial without spawning a new agent. The two independent checks cannot receive such notes.

The same sequence captures changes to tasks and hypotheses. A local HTML viewer follows it live or reconstructs the state at a selected point in time. The engine publishes the current tree as JSON and shares a bounded view with the hypothesis generator. Earlier trials remain attached to their task. A private conversation log, the public task inventory and a replayable certificate serve different purposes. Certificate replay never depends on access to a conversation.

## Recognizing a prior solution

An optional search step lets agents look for an existing solution. A proposed claim must point to retrieved records. A single article, a citation count or a model's assertion cannot establish community acceptance. The highest rating requires an explicit consensus or synthesis signal, corroboration from a separate approved organization, matching excerpts and a reviewer who judges scope, independence and possible disagreement. The [evidence policy](observability.md#search-and-evidence) defines an ordinal score from zero to three. Its reliability depends on the source registry, available excerpts and reviewer judgment.

The viewer uses green for a known result and adds a star to a verified agent solution without an established prior result. A finding of prior knowledge does not shorten verification or turn a discovered criterion into a fixed one. For a known result the reader can inspect the certificate outcome separately. A failed attempt retains its stopping condition. The evidence record can be inspected after the run, but replay cannot reproduce the state of the literature.

## Preserving the work

A task directory contains a short report, links to its dependencies and the attachments created by its agents. An earlier trial retains its entire subtree. The most recent trial occupies the task directory. Numbered subcases, a formalization task and prior trials appear beneath it only when needed. Each certificate has its own task and attempt identifier.

An agent may return text or arbitrary bytes encoded in base64. The engine writes the decoded file beneath its producing invocation and records its length and SHA-256 digest. Identical filenames from two attempts occupy distinct directories. The engine never executes those files as part of verification. A certificate for an answer alone cannot establish the behavior of an attached script.

## What replay repeats

Replay checks the archived input, reconstructs the certificate, reevaluates recorded probes and verifies the accepted witness. For version 3 and 4 records it also checks the task reports, artifact inventory and digests of archived proofs. Version 4 also checks the regression inventory, scope of predictions and certificate links. Failed trials are preserved for inspection. Replay evaluates the selected solution path. It does not repeat the original data collection, model judgments or scientific peer review. Independent replication requires a fresh computation, comparison with the primary source and inspection of the assumptions. Program fingerprints detect changes relative to a recorded run. They do not authenticate a publisher.

Each study has an editorial report and a separate technical log. The manuscript generator requires successful replay for a positive or conditional claim. For unresolved work it checks the archive and labels the outcome explicitly. Local study submissions also require a match between the recorded program fingerprints and the submitted programs. Narrative claims and figures remain the author's responsibility. The publication unit is one branch and one human-readable pull request. Integration is a human decision.

## Resource accounting

Chat invocations reserve capacity against a shared token allowance before dispatch. Settlement uses provider-reported input, cache and completion counts. Uncertain usage blocks new requests, and a missing price leaves the estimated charge unknown. Reservations assume a bounded message envelope and a provider that observes the requested output cap. A hard monetary ceiling requires provider-side enforcement. External research time and manuscript preparation remain outside the ledger.

[Subscription runs](subscriptions.md) share the call tree and token ledger. One role at a time runs through a native Codex or Claude Code CLI. The engine reads account usage before and after each call, takes the largest window change per provider and sums those changes. This prevents double counting overlapping windows on a single plan. The user can opt into call and token limits alone. A quota observation can include concurrent work outside MARR or lag behind actual usage. Thresholds stop subsequent dispatch and cannot interrupt work already billed. The ledger therefore reports observed percentage points separately from tokens and API charges.

Before starting a group of dependencies, the parent reserves its closing calls and each sibling's minimum. Chat and subscription runs also hold the known portions of closing request envelopes. A run can still stop if future input grows or additional work becomes necessary. Reservations expire when the group returns, including after an error. See [admission costs](coordination.md#b-delegate-only-the-surplus) for the calculation.

## An observed failure and recovery

We exercised the orchestration logic on the [Santiago Metro coverage problem](https://github.com/FranciscoJBL/marr/pull/2). A local hypothesis program proposed that choosing the station with the largest immediate gain, breaking ties in directory order, would reach the incidence lower bound. This procedure needed nine stations for double coverage. The fixed rule required a feasible selection at the lower bound of seven. A second construction attempt under the same hypothesis failed the same check.

The program used the failed size condition to select a different method. A dynamic program retained the shortest selection for each vector of capped line counts. It found four stations for single coverage and seven for double coverage. A separate program enumerated all 131,072 subsets of the 17 candidate stations. This run used eight local role calls and no model API tokens. Both trials retained their attachments.

A separate recursion check split the two targets and requested a criterion for each. The resulting five tasks required 33 role calls, including one hypothesis per task. These are observations from local integration checks against the same input. They do not estimate the quality of a model's reasoning or the effect of different prompts.

In a repeat with the live viewer, one public literature search returned six records. The local hypothesis program requested the search and resumed once. It made no claim of prior consensus. The run produced 34 role invocations and 126 communication records across five tasks and five hypotheses. The records comprised 34 requests, 34 replies, 51 transfers of structured data, five delivered notes, one query and one set of results. All five certificates replayed. The tree exported from the browser matched the final JSON written by the engine. These measurements test the communication protocol. They do not measure the ability of a model to assess the literature.

## Reading older studies

Since version 0.8, all new investigations begin with a hypothesis. Earlier certificates retain their original scope. Replaying an archive never adds a prediction to the historical record. For a fresh run on one of the three published inputs, [bundled hypothesis programs](../marr/examples) select a prediction from the data. In the clock study, hours that occur exactly once every day in Santiago need not do so across every zone. The national classification passed verification and the narrower prediction failed its test. These are retrospective examples.

## Evaluation limits

Kernel and budget tests establish specific software behaviors. They cannot estimate how often a model discovers a faithful formalization. A prospective evaluation would freeze a collection of external questions, use reviewers blind to the proposed method, and report false acceptances, unresolved problems, runtime and cost alongside successes. Until that evaluation exists, the defensible unit of evidence is the individual reproduced claim.
