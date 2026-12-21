# Coordination rules

The research unit is a problem. The runtime enforces boundaries that have to hold for every approach. Within them the investigator decides how to work.

| Rule | Consequence |
| --- | --- |
| Resolve the question in either direction. | A counterexample may answer the question. Failure to find one leaves it open. |
| Resolve what you can directly. | A simple problem can finish with one researcher decision and one verifier decision. |
| Treat an unresolved prerequisite as a problem. | The researcher can seek both missing knowledge and missing tests. The same dependency can serve several parents. |
| Every claim must be traceable to its supporting evidence. | Send the evidence needed for the next decision when it fits. Preserve the rest by reference. |
| An agent may assume multiple responsibilities unless doing so compromises the independence of a decision. | The problem owner coordinates its own research. A separate verifier evaluates a passing candidate. |
| Spend only authorized resources. | Corrections, retries and further investigations draw on the same budget. Preserve completed work and ask before spending more. |
| Stop an approach when there is no useful next step. | A local dead end can inform another approach without declaring the original question impossible. |

## Interactions worth testing

- A direct solution still goes through executable validation and review. A passing predicate can be too weak. The verifier must examine what the check actually proves.
- A parent waiting for several findings regains control when each reaches an outcome. A dead end or a citation cannot be counted as an independently verified premise.
- An identical prerequisite requested by two researchers has one identity. A request that would introduce a cycle returns to its sender for correction. Distinct wording can create distinct problems.
- A correction should preserve valid work. A rejected check can be replaced while the candidate stays intact. When the method itself is an unresolved dependency, its investigator can inspect the retained witness.
- An invalid reply can be repaired while funds remain. The resource boundary still applies when the only remaining work is review.
- A paid reply is processed before another admission. If only the review remains, a newly authorized round resumes at that decision.
- The worklist has no research depth or trial cap. The trusted interpreter and file formats have finite input, execution and representation limits. A researcher may need to change methods when a proposed check falls outside them.

## Changing these rules

Describe the desired behavior and a counterexample. First consider removing a constraint. Then test whether a general rule, in combination with the existing ones, produces the behavior. Encode an explicit procedure only where the simpler rule is insufficient. Account for prompt length and what the model actually has to see. Apply this design principle to the framework. Researchers retain control over their scientific methods.

See the [architecture](architecture.md), [executable tests](../tests/test_v1.py) and [protocol](protocol.md).
