# How MARR coordinates work

A builder can try another approach, rely on an earlier result or solve a problem directly. The engine controls the evidence and the budget. It leaves the choice of method to the agents.

## How to propose a framework change

Start with an observable behavior. Ask whether the existing rules can already produce it. Try removing an unnecessary restriction before adding a rule. If a change is needed, look for the smallest general rule that could produce the behavior. Check what happens when that rule meets the other constraints, including an example where it might make the system worse. Implement a prescribed workflow when a simpler rule cannot deliver the outcome reliably.

Keep the acceptance criterion, evidence integrity, independent review, privacy and spending ceilings explicit. A strategy can change. These guarantees remain in force. The [contributor guide](../CONTRIBUTING.md) explains how to report the tradeoff.

## A. A confirmed error becomes a regression test

An adversarial candidate becomes a counterexample only after the executable predicate accepts it and a separate reviewer rejects its legitimacy. An unsuccessful attempt, a timeout or an unsupported allegation cannot create a regression. Each later contract for the same target faces the saved counterexamples before another adversary is called.

The target includes the exact goal, success condition, data, formalization level and any nested target context. The contract is excluded from this key because it is what we are repairing. A new rule must reject each counterexample definitively. An exception or timeout cannot clear the test. A pinned input rule cannot be rewritten by a repair.

The engine shares these cases within the run and writes the applicable set to `regressions.json`. Use `--regressions-from PATH` to carry an inspected set into another run. Review the cases before importing them. A fingerprint detects a mismatch between a record and its content. It does not authenticate the human or model behind a judgment.

If a judgment looks wrong, pass `--dispute ID` with the import. When that candidate passes the current predicate, the reviewer receives the candidate without the prior verdict. A finding of legitimacy retires the case. A rejection confirms it. A case that the predicate rejects remains in the set. An appeal cannot edit the original archive.

## B. Delegate only the surplus

The planner receives `delegation` with the closing call count (`finish`), reserved calls per child (`per_child`), an upper bound on the number of children (`affordable`) and token estimates for the parent (`parent_tokens`) and one child opening (`opening_tokens`). The planner may propose a leaf. The engine checks the complete plan again before starting any child.

| Work remaining | Calls reserved for separate replies |
| --- | ---: |
| Ordinary child with a proposed contract, including its hypothesis | 7 |
| Formalization child | Ordinary child plus 2 for checking the target |
| Parent after ordinary subdivision | 2 for construction and review |
| Parent delegating before its rule is checked | 2 for construction and review, plus 1 for a pinned rule or 3 for a proposed rule |
| Parent with a ready candidate after formalization | 1 for review |
| Parent still needing construction after formalization | 2, plus 1 if planning is still needed |
| Parent that is itself a formalization task | Add 2 for checking its target |

A research task that has already spent five of 48 calls can allocate at most five ordinary children. Six would require 42 calls plus two for the parent, exceeding the 43 that remain. Admission assumes fresh work. It does not bank hypothetical savings from reuse. The group is rejected as exhausted when a local cap or the shared limit is insufficient. The engine never silently drops required dependencies.

Each active sibling has a protected minimum. Everyone can use the remaining surplus within their own caps. A call consumes its branch's reservation first. Reservations are released when the group exits, including on failure. Reservations never count as spent calls. A [shared response](protocol.md#sharing-responsibilities) can save a call. Admission assumes separate replies because a provider may decline the extra responsibility.

For chat and subscription clients, reserve only outstanding work. A candidate awaiting formalization still needs proof review with its answer and explanation. A pending builder message or new child result can require synthesis. The parent protects known message content, framing and output allowances for the decisions that remain.

Before receiving a plan, the planner sees a provisional upper bound on affordable children. Once the tasks are known, the engine prices each first request with its own goal, input and parent context. It records the combined amount as `group_opening_tokens`. If the group and parent cannot fit, the group stops before any child starts. A sibling cannot use another child's opening credit. Later replies, retries, new contracts and native CLI overhead can still exhaust the allowance. A hold is released or replaced by an actual request reservation. Only measured usage counts as spent.

## C. Reuse evidence, then verify again

The execution tree records who requested work. A reference from a consumer to the producer of a certificate adds a second relationship. Identical siblings wait for one producer. Other tasks can reuse a completed result. The engine never waits for a remote run or an ancestor.

A positive match requires the same target **and** the same executable contract, including the witness format. Matching uses canonical JSON. Different data, goals or predicates miss, even when their text sounds similar. Each new task still goes through formalization and challenge. A matching witness can skip planning and construction. It must pass compilation, verification and an independent review in its new context. A rejected witness can be repaired within the ordinary retry budget. A successful replay of a proposed rule cannot upgrade its provenance.

From a trusted checkout, inspect the local programs in `problems/census-coverage` first. The following commands use the archived witness and a fresh reviewer process. No model key is needed.

```sh
D=problems/census-coverage
python -m marr study "$D" --reuse "$D/results" --out runs/rechecked
python -m marr replay "$D/problem.json" runs/rechecked
```

Repeat `--reuse RESULTS` to load more archives. Import checks the archived certificates using the installed kernel. For a new indexed archive this includes verified work from incomplete runs and earlier hypotheses. Use [`--reuse-methods RESULTS`](validation.md) to offer a method independently of any witness. A pinned rule and a new explicit proposal take precedence. It never executes the archived study programs. The separate `study` command runs programs from the selected study directory. A corrupt archive fails before dispatch. The first exact match supplies the witness. No private transcript, instructions, assumptions or claims of consensus travel with it.

The `reuse` object identifies the producer node, proof digest, obligation digest and source run. A source is `current` or the digest of the canonical archived report. The consumer carries its own proof so replay can run without the old directory. External provenance can be checked against the original archive. A digest alone does not authenticate an author. The viewer draws local links in purple and lets readers inspect the source.

## D. Alternatives compete for existing attempts

Any role can include one alternative in its normal response. It must describe a strategy and a test that would distinguish it. No sender can nominate a judge, change the criterion, spawn work or raise a limit.

```json
{
  "alternative": {
    "strategy": "Compare exact integer proportions before displaying rounded values.",
    "test": "Compare the minimum qualifying counts near each rounding boundary."
  }
}
```

Agents decide whether an approach applies. The engine suppresses duplicate strategy text after case and whitespace normalization. It offers distinct proposals in arrival order to the next builder repair or, after the trial ends, to the next hypothesis generator for that task. A recipient gets `strategy` with the original fields and the sender and trial identifiers. The adversary and reviewer never receive private strategy instructions. Local programs must read the optional field to use it.

The first independently accepted witness closes the task. Other proposals remain visible. The engine does not buy an extra trial for each suggestion. This makes a cheap retry possible at the expense of potentially leaving better alternatives unexplored. A proposal selected for a call records what was supplied, without claiming a model followed the suggestion.

## E. Every claim has its own evidence

The engine derives `claims` independently for each trial. These fields can coexist.

| Field | Interpretation |
| --- | --- |
| `solution` | Verified under the supplied rule, conditional under a proposed rule, or the actual stopping state. |
| `hypothesis` | Untested, test passed, test failed or inconclusive. A passing prediction concerns only the selected witness. |
| `literature` | Claims and confidence assessments from the [separate source review](observability.md#search-and-evidence). |
| `assumptions` | Unverified premises with the sender identifier. |

A level-zero hypothesizer may include `check`, a restricted predicate on `data` and `answer`. A test proposed alongside a candidate is marked exploratory. It is evaluated independently on the accepted witness. An evaluation error is inconclusive. A false prediction cannot invalidate a witness that satisfies the original criterion. A true prediction cannot establish the whole hypothesis. If no accepted witness or executable prediction exists, the prediction stays untested.

Any role may report up to eight `assumptions` per response. A source-backed claim does not promote an assumption or a hypothesis to verified. The existing 3/3 literature threshold still requires separate review.

## Reproduction and compatibility

Both `run` and `study` accept `--reuse`, `--reuse-methods`, `--regressions-from` and `--dispute`. The corresponding keyword arguments to `Research` are `reuse`, `reuse_methods`, `regressions` and `dispute`, each a sequence. Imports are explicit and local. Review source permissions and any free text before sharing.

Run records use version 4. Versions 2 and 3 retain their replay paths. Version 4 checks the task inventory, prediction outcomes, regression inventory and local certificate references. Replay checks the selected witness and the recorded probes. It cannot replay human judgment, model reasoning or the state of the public web. Report the distinction between a reused witness and a fresh construction.
