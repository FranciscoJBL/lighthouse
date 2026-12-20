# Which daily clock hours occurred exactly once across four Chilean time zones?

*An audit of 561,024 local hour labels, 2010–2025 · Timekeeping · December 2026*

## Abstract

Every whole local hour from 01:00 through 20:00 occurred exactly once on each day examined in all four Chilean time zones. The other four hours were missing or repeated on some dates. A check confined to Santiago would incorrectly retain 21:00 and 22:00 for a nationwide schedule. The difference comes from the clock transitions recorded for Rapa Nui.

## Method

We examined 5,844 local dates from 1 January 2010 through 31 December 2025. For each date, zone and hour we counted the UTC instants corresponding to that wall-clock label at minute zero. The extraction used Python zoneinfo with data from IANA release 2026f. It scanned UTC hours with a 24-hour buffer at each boundary, verified integral-hour offsets and retained only local dates inside the study window.

The builder computed the complement of all hours with at least one exception. A second program used pytz to localize every naive wall-clock label with daylight-saving ambiguity detection enabled. The two methods agreed on all 100 exceptions, including their dates, zones, hours and classifications.

## Results

| IANA zone | Missing local hour | Count | Repeated local hour | Count |
| --- | --- | ---: | --- | ---: |
| America/Santiago | 00:00 | 15 | 23:00 | 15 |
| America/Punta_Arenas | 00:00 | 6 | 23:00 | 6 |
| America/Coyhaique | 00:00 | 14 | 23:00 | 14 |
| Pacific/Easter | 22:00 | 15 | 21:00 | 15 |

On 5 April 2025, 23:00 occurred twice in Santiago and 21:00 occurred twice on Rapa Nui. The spring transition omitted 22:00 on Rapa Nui on 6 September and 00:00 in Santiago on 7 September. Tests limited to one city or one calendar date can therefore miss part of the transition.

A scheduler that needs one execution per local date should specify how it handles gaps and repeats. A key combining the job, time zone and local date can prevent an unintended second execution. Missing labels also need a catch-up rule. Clock uniqueness alone does not prove that a job ran.

## Limitations

The historical result applies to the selected zones, whole hours and pinned data release. It is not a forecast of future clock policy. Both implementations use the same underlying IANA rules. Agreement tests the conversion and aggregation methods, not the historical accuracy of those rules. The executable certificate checks the event table. Full replication separately checks that table against the time-zone packages.

## Sources

IANA, [time-zone database release 2026f](https://www.iana.org/time-zones/releases/2026f), 27 October 2026. The study used [tzdata 2026.6](https://pypi.org/project/tzdata/2026.6/) and [pytz 2026.6](https://pypi.org/project/pytz/2026.6/). See the [release introducing the Aysén zone](https://www.iana.org/time-zones/releases/2025b) for context. For full replication, install the pinned [dependencies](requirements.txt) into an isolated environment and run [prepare.py](prepare.py). Its JSON output should match the archived input exactly.
