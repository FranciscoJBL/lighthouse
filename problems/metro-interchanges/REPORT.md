# Four interchanges cover all seven Santiago Metro lines

*How much choice remains when every line needs two sites? · Transit networks · December 2026*

## Abstract

A network-wide wayfinding programme could place one information point on each of Santiago Metro's seven lines using four shared interchange stations. Requiring two different sites per line raises the minimum to seven. There are 107 minimum choices for single coverage and 43 for double coverage. Every double-coverage choice includes La Cisterna and Vicuña Mackenna, the only two interchanges on Line 4A in the source network.

## Method

We transcribed the 17 named Metro-to-Metro interchanges listed on two lines in the Red Movilidad directory. The network includes lines 1, 2, 3, 4, 4A, 5 and 6. Two stations connecting the same pair of lines remain distinct sites. Commuter rail, bus connections and proposed extensions are excluded. A site is credited once to each line serving that station.

Each site supplies two line incidences. Seven lines require seven incidences for single coverage and fourteen for double coverage. Rounding up after division by two gives lower bounds of four and seven stations. A dynamic program processed the stations once, tracking the number of times each line was covered up to the target. An independent program inspected all 131,072 station subsets.

## Results

| Target per line | Minimum sites | Minimum choices | Required in every minimum choice |
| --- | ---: | ---: | --- |
| One site | 4 | 107 | None |
| Two sites | 7 | 43 | La Cisterna and Vicuña Mackenna |

**A four-site solution.** San Pablo covers lines 1 and 5, Los Héroes covers 1 and 2, Ñuñoa covers 3 and 6, and Vicuña Mackenna covers 4 and 4A. Line 1 receives the spare incidence.

**A seven-site solution.** Keep those four and add La Cisterna, Plaza Egaña and Ñuble. Every line now has exactly two sites. This construction meets the lower bound for both requirements. The independent counts show how much latitude remains to apply other selection criteria.

The portable certificate proves the two minimum sizes through feasible sets and the incidence bounds. Counts of alternative optima and sites common to all of them come from the independent enumeration. Recompute the study to check those additional findings.

## Limitations

This is a station-membership model. A shared information point may not be visible from every platform, and a line's inclusion says nothing about passenger volumes, walking distances, operating hours, accessibility or installation costs. The two-site target describes distinct locations on each line. It does not guarantee resilience of the transport system.

## Sources

Red Movilidad, [Metro station directory](https://www.red.cl/mapas-y-horarios/metro/) and [network map](https://www.red.cl/wp-content/uploads/2025/07/metrored_servicios_2023_07_19.pdf), consulted 19 December 2026. Station names were matched across the seven line lists after removing line suffixes. The [transcription](prepare.py) exposes all 17 name-to-line pairs. Compare the source and the transcription before reusing the result for a changed network.

## Verification record

The [pinned question and success criterion](problem.json) passed executable verification. The independent reviewer received the data and proposed answer without the builder's explanation or the adversary's opinion.

Enumeration of 131,072 subsets found 107 minimum sets for coverage 1, with mandatory stations none and 43 minimum sets for coverage 2, with mandatory stations La Cisterna, Vicuña Mackenna.

### Boundary checks

- The strongest one-site-short candidate leaves a line uncovered. **Rejected.**
- Maximizing coverage with one fewer site misses the second target. **Rejected.**
- A list of the right length repeats a site instead of selecting distinct stations. **Rejected.**

### Reproduction

Run the following from a clean checkout of this branch. The first command replays the evidence. The second runs the research programs and needs a fresh destination. Review the code and any study dependencies before running it.

```sh
python -m lighthouse replay problems/metro-interchanges/problem.json problems/metro-interchanges/results
python -m lighthouse study problems/metro-interchanges --out runs/metro-interchanges
```

The study used 3 local role invocations, zero model API calls and zero billed model tokens. This count excludes research design, writing and editorial work. The certificate checks the mathematical statement against the supplied input. Source selection, transcription and interpretation remain subject to human review.

[Evidence](results/report.json) · [Event log](results/events.jsonl) · [Executable certificate](results/proofs/R-1.py) · [Adversary](adversary.py) · [Builder](builder.py) · [Reviewer](reviewer.py)

| Reproducibility identifier | SHA-256 |
| --- | --- |
| Canonical input | `ffc8e14add6d6f34fd73a250d375e1f0e7ea5cb01b2c5640cfdd510f0feeef67` |
| Executable certificate | `852eb72444d4b0b7e5bae110049cbccc99b466cfd8320bb2e44c4e5ac667d516` |
