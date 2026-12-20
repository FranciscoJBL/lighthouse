"""Aggregate the observed exceptions by local clock hour and zone."""
import json
import sys

d = json.load(sys.stdin)["data"]
valid = set(range(24))
counts = [[0,0] for name in d["zones"]]
for zone,date,hour,occurrences in d["events"]:
    valid.discard(hour)
    counts[zone][occurrences//2] += 1
affected = ", ".join(f"{h:02d}:00" for h in sorted(set(range(24))-valid))
print(json.dumps({"answer":{"hours":sorted(valid),"by_zone":counts},
    "explanation": f"{len(valid)} of the 24 hours were unique every day in all four zones. The observed exceptions affected {affected}."}))
