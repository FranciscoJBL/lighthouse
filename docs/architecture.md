# The problem is the unit of research

A problem pairs a question with a success criterion. Its investigator needs to know what would establish an answer and which other problems, if any, must be solved first. The same two questions apply to a missing validation method.

## Research objectives

1. Seek a correct answer of either polarity. Preserve the difference between refuting a hypothesis and resolving a question.
2. Let simple questions finish in few decisions. A direct answer can include its method and evidence.
3. Apply the same process to any unresolved prerequisite, including how to validate a result.
4. Keep the success criterion stable and make every claim traceable to supporting evidence.
5. Separate proposing a result, executing its check and judging whether it answers the question.
6. Preserve useful work across failed approaches, partial results and funding rounds.
7. Share evidence and completed work while keeping each decision's context small.
8. Let investigators abandon unproductive approaches and explain the obstacle.
9. Give humans control of spending, publication and interpretation.
10. Make progress, costs, uncertainty, assumptions and disagreements visible.
11. Make results independently replayable with the recorded inputs and trusted checker.

## Decision path

```mermaid
flowchart TD
    P[Problem] --> R[Researcher]
    R -->|Candidate and method| C[Executable check]
    C -->|Pass| V[Independent verifier]
    C -->|Diagnostic| R
    V -->|Accept| S[Solved]
    V -->|Objection| R
    R -->|Unresolved prerequisite| D[Shared problem]
    D -->|Same process| P
    S -->|If requested| R
    R -->|No useful approach| E[Dead end]
    E -->|If requested| R
```

A prerequisite can be handled in the current calculation. A separate investigation becomes useful when the researcher cannot resolve it directly. Requests declare the question, the criterion and why it matters. A validation request inherits the exact question it must check. The parent researcher coordinates its own dependencies. A worklist schedules ready problems, merges identical requests and rejects cycles.

A problem may depend on several results, and one result may help several parents. If X needs Y and Z, their return allows X to continue. Only a passing check and independent acceptance for X can close X. An unsuccessful branch returns its reason. Its parent can change approach or stop. Multiple paths to the same problem share one report.

## What counts as a result

Consider three questions.

- **Is 18274 prime?** A proper factor proves a negative answer. A failed search for a factor would leave the question open.
- **What is the minimum route cost?** A feasible route gives an upper bound. Proving optimality can require a separate lower bound. A numeric answer can point to the route, bound, input and computation.
- **Does this measurement predict the stated outcome?** A reproducible calculation on one data set may establish only a result for that sample. The validity of the measurement or of the inference may itself be the most valuable open problem.

A hypothesis is an optional prediction. A check proposed with a candidate is exploratory. Its outcome describes that witness. A failed prediction is compatible with a solved question. A source-based consensus is labeled `known` and kept separate from a computed, accepted answer.

## Enforcement and judgment

The runtime enforces a fixed input contract when supplied, independent verifier dispatch, evidence integrity, graph consistency and budget admission. It sends diagnostics to the role that produced a malformed response. The researcher decides whether to hypothesize, refine, seek a method, ask for other work or declare a dead end. The verifier judges whether the passing method is relevant and sufficient, including any assumptions.

The two roles may use the same model in separate calls. Model agreement can reflect shared errors. A different allowlisted verifier model and human examination of consequential claims provide additional scrutiny. Local studies require different program bytes. Program diversity and scientific independence still need review.

## Rounds and evidence

The graph belongs to the investigation. Spending authority belongs to one round. An admitted reply can complete a result even if its usage exhausts the budget. Pending decisions are saved with the graph, reports, proof bytes and content-addressed evidence. Resuming validates the prior archive, restores that work and records a new round in a different directory. A paused run is a deliberate checkpoint. Abrupt process termination can interrupt a write.

The [protocol](protocol.md) describes the small decision interface. The [validation guide](validation.md) covers calibration and the limits of a certificate. The [monitor](observability.md) presents recorded decisions and communications without requiring private reasoning.
