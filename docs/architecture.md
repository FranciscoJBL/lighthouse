# What a research certificate can establish

MARR technical report · Version 0.9.0 · December 2026

## Abstract

A successful computation can answer the wrong question. MARR keeps the question, criterion, candidate answer and review decision as distinct records. The original success criterion remains fixed. An executable check may follow exploration. An adversary challenges it before acceptance. An independent verifier executes a certificate against the recorded input. A reviewer can still reject a mechanically valid answer. This report describes what a reader can reproduce, which judgments remain open and how a result reaches human review.

## Design principle

Prefer general rules from which useful behavior can emerge. Before requiring a new sequence of actions, identify the desired outcome and ask whether existing constraints already suffice or whether one can be removed. Test a proposed rule against interactions with the rest of the system. Prescribe the behavior directly when a simpler rule cannot provide the required reliability. Verification, independent review, data boundaries and spending limits remain explicit guarantees.

## Research objectives

**Maximize independently verifiable knowledge within a finite budget, allowing the complexity of the investigation to emerge from the problem itself.**

| Objective | Observable behavior |
| --- | --- |
| Rigor | Accepted answers survive an executable check and independent decisions. Replay identifies what the certificate establishes. |
| Recursion | A missing result or a missing method of verification can become a research question. |
| Discovery of validation methods | A check that distinguishes success from a relevant failure can survive independently of the answer it was designed to test. |
| Proportionality | An easy problem can finish directly, even with generous limits. |
| Autonomy | Agents choose the method and identify what they need to learn. |
| Efficiency | Each request receives the material needed for the immediate decision. Unused capacity stays available. |
| Adaptability | A format error invites correction. A counterexample informs the next scientific attempt. |
| Accumulation | Prior failures, verified witnesses and confirmed counterexamples can inform later work. |
| Transparency | Readers can distinguish exploratory tests, accepted answers, assumptions, costs and unfinished work. |

## Five rules for the framework

1. The objective and its success criterion must remain unchanged throughout the investigation.
2. An unresolved verification obligation may block acceptance, but must not block exploration.
3. Any unresolved requirement for establishing a claim may itself become a research question.
4. An agent may assume multiple responsibilities unless doing so compromises the independence of a decision.
5. Request additional work only when it can resolve an outstanding uncertainty or satisfy an unmet obligation.

These rules guide the design of the engine. Each role sees a short description of its own decision. The engine enforces budgets, provenance and the separation of decisions.

## The unit of work

Every task starts at step 0 with a hypothesis and an observation that could disprove it. A researcher can include a candidate and evidence immediately. If a check is available, the engine can proceed directly to challenge, compilation, verification and review. If a necessary question remains, the researcher can ask it before choosing a check. Each dependency receives its parent's hypothesis, test and reason for asking. A parent must still establish its own result after receiving those answers.

A hypothesis submitted with an answer is exploratory. A passing test in that situation can describe the witness but carries no evidence of advance prediction. Independently pinned studies retain their separate hypothesis and construction programs.

The hypothesis agent receives the earlier propositions, proposed tests, statuses, failure stages, reasons and attempt diagnostics for the same task. Case and whitespace differences cannot turn an identical proposal into a fresh trial. Detecting paraphrases still depends on the agent and reviewer. The default cap is three proposals per task, including the first. The director can tighten a local cap. Descendants cannot increase an inherited allowance.

Failure to find a candidate says something about a particular method and budget. It does not generally disprove a hypothesis. The portable certificate continues to check the encoded answer. A claim about the hypothesis itself requires a criterion that encodes that claim. The record therefore separates hypothesis history from the final verification decision.

## Two execution paths

**Open investigation.** A director proposes an executable method for the requested outcome. When the director identifies an obstacle without a candidate, a researcher can explore it, request dependencies or offer a candidate. New evidence can inform a revised check. A bounded formalization task can then seek a contract that classifies positive and negative examples. An exception cannot count as a successful negative classification. The recovered contract faces its own challenge and review on the original target. A check designed in light of a candidate can overfit it. A proposed root criterion always yields at most a conditional result, pending human review and a separate pinned run.

**Pinned computational study.** An investigator defines the question, source snapshot and predicate before running separate programs. A hypothesis program proposes the prediction before the answer is computed. The adversary challenges the rule, the builder computes a witness and the reviewer checks it by another method. This route skips model-driven planning and discovery. It is appropriate for a bounded empirical question whose criterion can already be stated precisely. The program path records executable fingerprints and runs with an HTTP token allowance of zero.

## When the method is the finding

A verification method must distinguish a satisfactory result from a relevant failure. The existing research loop can investigate that distinction. The researcher can propose a check immediately, seek a missing measurement or investigate a way to certify an answer. Each path has the same budget and independence requirements. A simple pinned question needs no discovery stage.

Consider a claim about a material under load. An investigator might discover a way to compare a prediction against held-out measurements with a specified error tolerance. The method can be challenged using a prediction that misses the tolerance on a relevant sample. A missing measurement leaves the empirical claim open. With data, a replay can establish agreement on that sample. The choice of tolerance, instrument quality and generalization to other conditions remain scientific judgments.

The [method inventory](validation.md) records the target, assumptions, dependencies and basis for review. A rule can be reviewed before a witness exists. A verified formalization subtask shows that its answer passed a calibration. A successful parent additionally needs a witness that passes the resulting rule and independent review.

## The acceptance boundary

For data D, a witness w and criterion C, the mechanical claim is C(D, w) = true. The stronger claim that C captures the research question also depends on a valid operational definition and appropriate input data. A correct inequality cannot fix a miscopied census table. A correct count of clock transitions cannot predict future law.

The adversary offers alternative witnesses on the same input. A candidate that passes C reaches a reviewer who is not given the adversary's accusation. If the reviewer rejects it, the system records a false positive. For a discovered criterion, the director may repair the defect under the retry limit. For a pinned criterion, the investigation stops so that its author can revise the question openly. A rejected constructive attempt returns to the builder with its diagnostic and the same rule.

Failing to find a counterexample only describes the search performed. It does not establish general equivalence. Reports must identify the tested domain and any exclusions.

## Evidence and independence

An agent may assume multiple responsibilities unless doing so compromises the independence of a decision. MARR assigns each responsibility to one agent for the whole run. The adversary looks for false positives. The reviewer judges the legitimacy of any passing challenge and evaluates the proposed rule and final witness. These decisions require separate agents because the reviewer can judge work produced by both the researcher and the adversary.

The [assignment policy](protocol.md#sharing-responsibilities) preserves model choices across retries, concurrent children and formalization tasks. Each model request still starts with isolated context. Responsibilities with the same author and inputs can share a response. It never opens a private channel to a judge. A single model can still make correlated errors across separate invocations. Set `distinct_reviewer_model` to require a different reviewer model ID.

The compiler packages the input, method and witness with a trusted checker. The built-in methods include a restricted interpreter and a graph certificate checker. The verifier rebuilds the expected bytes before launching a separate Python process. The interpreter permits exact integer arithmetic, comparisons, indexing, bounded generators and named aggregates. It excludes arbitrary imports and method calls. Its limits include 300,000 evaluation steps, 4,096-bit integers and ranges of at most 100,000 elements.

The verifier and compiler share the kernel and installed method implementations. A defect in that kernel can affect both. Study review therefore receives the original data and answer without the construction rationale. Separate processes improve isolation of state but do not prove independence of authorship or source quality. Trusted study programs execute with the operator's permissions. They require code review.

## How the rules interact

The engine [keys negative and positive evidence differently](coordination.md). A confirmed counterexample belongs to a target and survives a change of predicate. A reusable witness also requires the exact predicate and format. Each consumer challenges its contract and independently checks the witness. A shared result adds a link to the execution tree, forming a graph without changing the ownership of the task reports.

A proposed strategy needs a distinguishing test. Suggestions compete for existing repair and hypothesis calls. No suggestion authorizes extra work. The first accepted witness ends the search. Arrival order can affect which alternatives are tried. A cached witness can also leave alternatives unexplored. Neither reuse nor early stopping establishes optimality unless the criterion expresses it.

Every trial records its own solution outcome, witness-level prediction result, literature assessments and assumptions. A solution can pass a contract while a separate prediction fails. A prediction can pass without proving the general claim. A discovered criterion remains conditional even when its witness was reused from an earlier run.

## Observing a decision

The orchestrator records the explicit data passed between roles. Each entry identifies its task, depth, invocation, sender, recipient and place in the sequence. A directed transfer can be part of a request that is already counted. A note can reach a later role in the same trial without spawning a new agent. The two independent checks cannot receive such notes.

The same sequence captures changes to tasks and hypotheses. A local HTML viewer follows it live or reconstructs the state at a selected point in time. The engine publishes the current tree as JSON. Model authors can request a bounded view. Local hypothesis programs still receive it automatically. Earlier trials remain attached to their task. A private conversation log, the public task inventory and a replayable certificate serve different purposes. Certificate replay never depends on access to a conversation.

## Recognizing a prior solution

An optional search step lets agents look for an existing solution. A proposed claim must point to retrieved records. A single article, a citation count or a model's assertion cannot establish community acceptance. The highest rating requires an explicit consensus or synthesis signal, corroboration from a separate approved organization, matching excerpts and a reviewer who judges scope, independence and possible disagreement. The [evidence policy](observability.md#search-and-evidence) defines an ordinal score from zero to three. Its reliability depends on the source registry, available excerpts and reviewer judgment.

The viewer uses green for a known result and adds a star to a verified agent solution without an established prior result. A finding of prior knowledge does not shorten verification or turn a discovered criterion into a fixed one. For a known result the reader can inspect the certificate outcome separately. A failed attempt retains its stopping condition. The evidence record can be inspected after the run, but replay cannot reproduce the state of the literature.

## Preserving the work

A task directory contains a short report, links to its dependencies and the attachments created by its agents. An earlier trial retains its entire subtree. The most recent trial occupies the task directory. Numbered subcases, a formalization task and prior trials appear beneath it only when needed. Each certificate has its own task and attempt identifier.

An agent may return text or arbitrary bytes encoded in base64. The engine writes the decoded file beneath its producing invocation and records its length and SHA-256 digest. Identical filenames from two attempts occupy distinct directories. The engine never executes those files as part of verification. A certificate for an answer alone cannot establish the behavior of an attached script.

## What replay repeats

Replay checks the archived input, reconstructs the certificate, reevaluates recorded probes and verifies the accepted witness. For version 3 and 4 records it also checks the task reports, artifact inventory and digests of archived proofs. Version 4 also checks the regression inventory, scope of predictions and certificate links. Failed trials are preserved for inspection. Archives with a findings index also recheck completed work outside the selected solution path. The separate `marr findings` command can inspect these records even when the root failed. It does not repeat the original data collection, model judgments or scientific peer review. Independent replication requires a fresh computation, comparison with the primary source and inspection of the assumptions. Program fingerprints detect changes relative to a recorded run. They do not authenticate a publisher.

Each study has an editorial report and a separate technical log. The manuscript generator requires successful replay for a positive or conditional claim. For unresolved work it checks the archive and labels the outcome explicitly. Local study submissions also require a match between the recorded program fingerprints and the submitted programs. Narrative claims and figures remain the author's responsibility. The publication unit is one branch and one human-readable pull request. Integration is a human decision.

## Resource accounting

Chat invocations reserve capacity against a shared token allowance before dispatch. Settlement uses provider-reported input, cache and completion counts. Uncertain usage blocks new requests, and a missing price leaves the estimated charge unknown. Reservations assume a bounded message envelope and a provider that observes the requested output cap. A hard monetary ceiling requires provider-side enforcement. External research time and manuscript preparation remain outside the ledger.

[Subscription runs](subscriptions.md) share the call tree and token ledger. One role at a time runs through a native Codex or Claude Code CLI. The engine reads account usage before and after each call, takes the largest window change per provider and sums those changes. This prevents double counting overlapping windows on a single plan. The user can opt into call and token limits alone. A quota observation can include concurrent work outside MARR or lag behind actual usage. Thresholds stop subsequent dispatch and cannot interrupt work already billed. The ledger therefore reports observed percentage points separately from tokens and API charges.

Before starting a group of dependencies, the parent reserves its closing calls and each sibling's minimum. Chat and subscription runs also protect each child’s first request and the known portions of pending parent requests. If a candidate only awaits a check, the parent reserves for its review including the candidate, without reserving another construction. A run can still stop if future input grows or additional work becomes necessary. Reservations expire when the group returns, including after an error. See [admission costs](coordination.md#b-delegate-only-the-surplus) for the calculation.

## Proportionality check

The [local integration test](../tests/test_proportional.py) combines a greedy prediction with a dynamic programming solution on the published Metro graph. A separate program challenges the pinned rule. An independent reviewer enumerates the station subsets.

| Maximum depth | Agent ceiling | Call ceiling | Calls used | Agents used | Subdivisions |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 3 | 8 | 3 | 3 | 0 |
| 2 | 6 | 30 | 3 | 3 | 0 |
| 5 | 20 | 100 | 3 | 3 | 0 |
| 10 | 100 | 500 | 3 | 3 | 0 |

All four certificates replayed with the same digest. The greedy prediction still failed for double coverage. A second policy divided the actual graph question by multiplicity. Another check deliberately capped the run before review. The report retained the candidate with no accepted answer. A test of recursive formalization used a real false positive against the incidence bound. Increasing depth from zero to one let a subtask recover a rule for the same witness, yielding a conditional result.

Run `python -m unittest discover -s tests -p 'test_proportional.py' -v`. These local algorithms test which paths the protocol supports. They provide no estimate of how often an autonomous model will select a path, its token savings or its subscription cost.

## An observed failure and recovery

We exercised the orchestration logic on the [Santiago Metro coverage problem](https://github.com/FranciscoJBL/marr/pull/2). A local hypothesis program proposed that choosing the station with the largest immediate gain, breaking ties in directory order, would reach the incidence lower bound. This procedure needed nine stations for double coverage. The fixed rule required a feasible selection at the lower bound of seven. A second construction attempt under the same hypothesis failed the same check.

The program used the failed size condition to select a different method. A dynamic program retained the shortest selection for each vector of capped line counts. It found four stations for single coverage and seven for double coverage. A separate program enumerated all 131,072 subsets of the 17 candidate stations. This run used eight local role calls and no model API tokens. Both trials retained their attachments.

A separate recursion check split the two targets and requested a criterion for each. The resulting five tasks required 33 role calls, including one hypothesis per task. These are observations from local integration checks against the same input. They do not estimate the quality of a model's reasoning or the effect of different prompts.

In a repeat with the live viewer, one public literature search returned six records. The local hypothesis program requested the search and resumed once. It made no claim of prior consensus. The run produced 34 role invocations and 126 communication records across five tasks and five hypotheses. The records comprised 34 requests, 34 replies, 51 transfers of structured data, five delivered notes, one query and one set of results. All five certificates replayed. The tree exported from the browser matched the final JSON written by the engine. These measurements test the communication protocol. They do not measure the ability of a model to assess the literature.

## Reading older studies

Since version 0.8, all new investigations begin with a hypothesis. Earlier certificates retain their original scope. Replaying an archive never adds a prediction to the historical record. For a fresh run on one of the three published inputs, [bundled hypothesis programs](../marr/examples) select a prediction from the data. In the clock study, hours that occur exactly once every day in Santiago need not do so across every zone. The national classification passed verification and the narrower prediction failed its test. These are retrospective examples.

## Evaluation limits

Kernel and budget tests establish specific software behaviors. They cannot estimate how often a model discovers a faithful formalization. A prospective evaluation would freeze a collection of external questions, use reviewers blind to the proposed method, and report false acceptances, unresolved problems, runtime and cost alongside successes. Until that evaluation exists, the defensible unit of evidence is the individual reproduced claim.
