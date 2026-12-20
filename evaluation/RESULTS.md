# Coordination benchmark

125 local runs including two warm-ups. Each cell shows the outcome and role calls.
Outcomes included 69 verified, 2 conditional, 38 exhausted and 16 failed.
The suite used 1,842 local role calls and 0 model API tokens.
Every verified solution passed replay and an independent program review.
The comparisons cover deterministic policies on a fixed graph. They do not estimate model performance.

## Santiago Metro controls

One solver uses the published dynamic program. A leaf uses greedy construction.
The adaptive planner can decline subdivision. The factorial planner always requests both targets.
See `evaluation/README.md` in the checkout for budgets, interventions and prior work.

| Policy | Cap 18 | Cap 22 | Cap 26 |
| --- | --- | --- | --- |
| 0.5.0 split | exhausted · 18 | exhausted · 22 | failed · 23 |
| 0.5.0 one exact solver | verified · 5 | verified · 5 | verified · 5 |
| 0.6.0 one exact solver | verified · 5 | verified · 5 | verified · 5 |
| 0.6.0 greedy leaf | failed · 5 | failed · 5 | failed · 5 |
| 0.6.0 greedy leaf with alternative | verified · 6 | verified · 6 | verified · 6 |
| 0.6.0 split, cold | exhausted · 3 | exhausted · 20 | verified · 26 |
| 0.6.0 split, warm | exhausted · 3 | verified · 17 | verified · 17 |
| 0.6.0 adaptive, warm | verified · 6 | verified · 17 | verified · 17 |

Preparing the two child archives took 20 calls in total.
These conditional runs are separate from the consumer budgets. The full goal was never cached.

## All 32 combinations

A imports counterexamples. B holds calls. C imports witnesses. D offers an alternative.
E supplies a separately executable prediction. Off means no interventions in this table.

| Factors | Cap 18 | Cap 22 | Cap 26 |
| --- | --- | --- | --- |
| Off | exhausted · 18 | exhausted · 22 | failed · 23 |
| A | exhausted · 18 | failed · 19 | failed · 19 |
| B | exhausted · 3 | exhausted · 20 | failed · 23 |
| C | exhausted · 18 | verified · 21 | verified · 21 |
| D | exhausted · 18 | exhausted · 22 | verified · 26 |
| E | exhausted · 18 | exhausted · 22 | failed · 23 |
| AB | exhausted · 3 | failed · 19 | failed · 19 |
| AC | verified · 17 | verified · 17 | verified · 17 |
| AD | exhausted · 18 | verified · 22 | verified · 22 |
| AE | exhausted · 18 | failed · 19 | failed · 19 |
| BC | exhausted · 3 | verified · 21 | verified · 21 |
| BD | exhausted · 3 | exhausted · 20 | verified · 26 |
| BE | exhausted · 3 | exhausted · 20 | failed · 23 |
| CD | exhausted · 18 | verified · 21 | verified · 21 |
| CE | exhausted · 18 | verified · 21 | verified · 21 |
| DE | exhausted · 18 | exhausted · 22 | verified · 26 |
| ABC | exhausted · 3 | verified · 17 | verified · 17 |
| ABD | exhausted · 3 | verified · 22 | verified · 22 |
| ABE | exhausted · 3 | failed · 19 | failed · 19 |
| ACD | verified · 17 | verified · 17 | verified · 17 |
| ACE | verified · 17 | verified · 17 | verified · 17 |
| ADE | exhausted · 18 | verified · 22 | verified · 22 |
| BCD | exhausted · 3 | verified · 21 | verified · 21 |
| BCE | exhausted · 3 | verified · 21 | verified · 21 |
| BDE | exhausted · 3 | exhausted · 20 | verified · 26 |
| CDE | exhausted · 18 | verified · 21 | verified · 21 |
| ABCD | exhausted · 3 | verified · 17 | verified · 17 |
| ABCE | exhausted · 3 | verified · 17 | verified · 17 |
| ABDE | exhausted · 3 | verified · 22 | verified · 22 |
| ACDE | verified · 17 | verified · 17 | verified · 17 |
| BCDE | exhausted · 3 | verified · 21 | verified · 21 |
| ABCDE | exhausted · 3 | verified · 17 | verified · 17 |

## Matched effects

Each cell gives the change in verified share (percentage points) and the change in mean calls.
Single letters average 16 paired differences. Pairs average eight differences of differences.
Early exhaustion can reduce calls. Read costs together with outcomes.

| Factors | Cap 18 | Cap 22 | Cap 26 |
| --- | --- | --- | --- |
| A | +25.00 pp / -0.250 | +25.00 pp / -2.250 | +0.00 pp / -4.000 |
| B | -25.00 pp / -14.750 | +0.00 pp / -0.500 | +0.00 pp / +0.000 |
| C | +25.00 pp / -0.250 | +75.00 pp / -1.750 | +50.00 pp / -3.500 |
| D | +0.00 pp / +0.000 | +25.00 pp / +0.750 | +50.00 pp / +1.500 |
| E | +0.00 pp / +0.000 | +0.00 pp / +0.000 | +0.00 pp / +0.000 |
| AB | -50.00 pp / +0.500 | +0.00 pp / +1.000 | +0.00 pp / +0.000 |
| AC | +50.00 pp / -0.500 | -50.00 pp / -3.500 | +0.00 pp / +0.000 |
| AD | +0.00 pp / +0.000 | +50.00 pp / +1.500 | +0.00 pp / +0.000 |
| AE | +0.00 pp / +0.000 | +0.00 pp / +0.000 | +0.00 pp / +0.000 |
| BC | -50.00 pp / +0.500 | +0.00 pp / +1.000 | +0.00 pp / +0.000 |
| BD | +0.00 pp / +0.000 | +0.00 pp / +0.000 | +0.00 pp / +0.000 |
| BE | +0.00 pp / +0.000 | +0.00 pp / +0.000 | +0.00 pp / +0.000 |
| CD | +0.00 pp / +0.000 | -50.00 pp / -1.500 | -100.00 pp / -3.000 |
| CE | +0.00 pp / +0.000 | +0.00 pp / +0.000 | +0.00 pp / +0.000 |
| DE | +0.00 pp / +0.000 | +0.00 pp / +0.000 | +0.00 pp / +0.000 |

## Predictions on the full graph

Of 48 factorial runs with a prediction, 24 failed the prediction test, 0 passed it and 24 remained untested.
The test compares greedy sizes with the independently verified sizes.

## Build checks

Each study uses its original local programs. Warm runs import the published archive.

| Study | 0.5.0 | 0.6.0 | 0.6.0 warm |
| --- | --- | --- | --- |
| census-coverage | verified · 3 | verified · 3 | verified · 2 |
| chile-clock-hours | verified · 3 | verified · 3 | verified · 2 |
| metro-interchanges | verified · 3 | verified · 3 | verified · 2 |
