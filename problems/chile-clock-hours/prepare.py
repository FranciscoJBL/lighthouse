"""Map real UTC instants to local labels using the pinned package, never the system database."""
from datetime import datetime, timedelta, timezone
from importlib.resources import files
from zoneinfo import ZoneInfo
import json
import tzdata

if tzdata.IANA_VERSION != "2026f":
    raise RuntimeError("Install the specified tzdata release.")
zones = ["America/Santiago", "America/Punta_Arenas", "America/Coyhaique", "Pacific/Easter"]
start, end = datetime(2010,1,1), datetime(2026,1,1)
step = timedelta(hours=1)
hours = (end-start)//step
events = []
for i,key in enumerate(zones):
    with files("tzdata.zoneinfo").joinpath(*key.split("/")).open("rb") as file:
        zone = ZoneInfo.from_file(file, key=key)
    counts = [0]*hours
    for j in range(-24,hours+24):
        instant = start.replace(tzinfo=timezone.utc) + j*step
        local = instant.astimezone(zone).replace(tzinfo=None)
        if local.minute or local.second or abs(local-instant.replace(tzinfo=None)) >= timedelta(days=1):
            raise ValueError("An offset exceeds the hourly grid or its padding")
        if start <= local < end:
            counts[(local-start)//step] += 1
    for j,n in enumerate(counts):
        if n != 1:
            local = start+j*step
            events.append([i,local.year*10000+local.month*100+local.day,local.hour,n])

predicate = """islist(answer['hours']) and all(isint(h) and 0 <= h < 24 for h in answer['hours'])
and all(answer['hours'][i-1] < answer['hours'][i] for i in range(1,len(answer['hours'])))
and all(len(e) == 4 and 0 <= e[0] < len(data['zones']) and data['first'] <= e[1] <= data['last']
       and 0 <= e[2] < 24 and (e[3] == 0 or e[3] == 2) for e in data['events'])
and all(any(h == v for v in answer['hours']) == all(e[2] != h for e in data['events']) for h in range(24))
and islist(answer['by_zone']) and len(answer['by_zone']) == len(data['zones'])
and all(islist(answer['by_zone'][i]) and len(answer['by_zone'][i]) == 2
        and all(answer['by_zone'][i][j] == sum(1 for e in data['events'] if e[0] == i and e[3] == 2*j)
        for j in range(2)) for i in range(len(data['zones'])))"""
print(json.dumps({
    "problem": "Which local whole hours occurred exactly once per day in each of four Chilean time zones from 2010 through 2025?",
    "success": "List every qualifying hour and count missing and repeated labels for each zone, using the event extraction from IANA 2026f.",
    "data": {"first":20100101, "last":20251231, "release":tzdata.IANA_VERSION, "zones":zones,
             "event_format":"zone index, YYYYMMDD, local hour, number of UTC occurrences", "events":events},
    "contract":{"kind":"python", "format":"hours in increasing order, by_zone as [missing, repeated] per zone.",
                "predicate":predicate}},indent=2))
