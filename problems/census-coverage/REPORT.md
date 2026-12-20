# A majority by 56,578 people

*Regional concentration in Chile's 2024 census · Population geography · December 2026*

## Abstract

Of the 120 pairs of Chilean regions, exactly one contained at least half of the usual residents counted in the 2024 census. The Metropolitan Region of Santiago and Valparaíso together accounted for 9,296,794 people, or 50.31% of the national total. A plan based on this pair has little margin above half. Reaching 80% requires at least seven whole regions, even when the largest are selected first.

## Method

We used the 16 regional counts in the 2024 column of Table 1 of the national census synthesis. The transcription totals 18,480,432, matching the published national count. The unit is a usual resident counted in a region. Each region can be selected at most once. A region is treated as a whole for this comparison.

For any fixed number of regions, replacing a selected region with a larger omitted one cannot reduce the total. The largest regions therefore give an upper bound for every subset of that size. We ranked them once and found the first cumulative sum to reach each target. Integer cross-products determine the threshold before rounding. A separate review enumerated all 65,536 subsets, including the empty set.

## Results

Half of the national count is 9,240,216. Santiago's metropolitan region alone accounted for 7,400,741, and Valparaíso contributed 1,896,053. Substituting Biobío for Valparaíso yields the second-largest pair at 9,013,800. That pair falls short by 226,416 people.

| Target | Fewest regions | Largest total at that size | Share |
| --- | ---: | ---: | ---: |
| 50% | 2 | 9,296,794 | 50.31% |
| 60% | 4 | 12,032,861 | 65.11% |
| 70% | 5 | 13,043,284 | 70.58% |
| 80% | 7 | 14,920,796 | 80.74% |
| 90% | 10 | 16,901,365 | 91.46% |
| 95% | 12 | 17,669,401 | 95.61% |
| 99% | 15 | 18,379,687 | 99.45% |

The jump from two to four regions at 60% is easy to miss. The three largest together contain 10,909,853 people, only 59.03%. At the other end of the curve, excluding both smallest regions leaves 98.55%, below the 99% target.

## Limitations

These figures describe the census reference population. They do not estimate present-day population, take-up, cost or actual access. A geographically concentrated programme may serve far fewer people than live in its target regions. The upper bounds assume full reach within each selected region. Checking the table total detects some transcription errors, but a swap between two labels could leave that total unchanged.

## Sources

Instituto Nacional de Estadísticas de Chile, [Síntesis de resultados Censo 2024](https://censo2024.ine.gob.cl/wp-content/uploads/2025/12/sintesis_resultados_censo2024.pdf#page=12), Table 1, page 12, 2024 column. Retrieved 19 December 2026. Regional names are shortened for display. The [input preparation script](prepare.py) preserves the source order. Run it with Python and compare its output to problem.json before replication.

## Verification record

The [pinned question and success criterion](problem.json) passed executable verification. The independent reviewer received the data and proposed answer without the builder's explanation or the adversary's opinion.

Enumeration covered 65,536 regional subsets. It found 1 qualifying pair(s) and minimum counts [2, 4, 5, 7, 10, 12, 15].

### Boundary checks

- Counting the largest region twice inflates coverage. **Rejected.**
- Substituting the third largest region can change the majority. **Rejected.**
- One fewer region is claimed to suffice for the 99% threshold. **Rejected.**

### Reproduction

Run the following from a clean checkout of this branch. The first command replays the evidence. The second runs the research programs and needs a fresh destination. Review the code and any study dependencies before running it.

```sh
python -m lighthouse replay problems/census-coverage/problem.json problems/census-coverage/results
python -m lighthouse study problems/census-coverage --out runs/census-coverage
```

The study used 3 local role invocations, zero model API calls and zero billed model tokens. This count excludes research design, writing and editorial work. The certificate checks the mathematical statement against the supplied input. Source selection, transcription and interpretation remain subject to human review.

[Evidence](results/report.json) · [Event log](results/events.jsonl) · [Executable certificate](results/proofs/R-1.py) · [Adversary](adversary.py) · [Builder](builder.py) · [Reviewer](reviewer.py)

| Reproducibility identifier | SHA-256 |
| --- | --- |
| Canonical input | `c600e94782f470090c184d88bc3f41b3f85687f870566ef8bd8eaa8cd21aaf8e` |
| Executable certificate | `fbd4d9d43437cf565538d02f866e8d6b5d792b2449ad9a9deae327f403d36514` |
