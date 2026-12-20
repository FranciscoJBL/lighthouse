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
