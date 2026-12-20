"""Test whether a smaller set of time zones predicts the full set of unique hours."""
import json
import sys

request = json.load(sys.stdin)
data = request["data"]
count = min(1 + len(request["failures"]), len(data["zones"]) - 1)
zones = ", ".join(data["zones"][:count])
hours = sorted(set(range(24)) - {h for zone, day, h, times in data["events"] if zone < count})
print(json.dumps({
    "hypothesis": f"The unique daily hours in {zones} remain unique across every zone studied.",
    "test": "Compare the subset prediction with the complete classification of wall-clock labels.",
    "check": " and ".join([f"len(answer['hours']) == {len(hours)}"] +
                          [f"answer['hours'][{i}] == {h}" for i, h in enumerate(hours)]),
}))
