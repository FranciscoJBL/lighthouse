"""Test whether the network can realize the station incidence lower bounds."""
import json
import sys

request = json.load(sys.stdin)
data = request["data"]
bounds = [(len(data["lines"]) * r + 1) // 2 for r in data["requirements"]]
indices = list(range(len(bounds)))
if request["failures"]:
    indices = [indices[(len(request["failures"]) - 1) % len(indices)]]
sizes = {data["requirements"][i]: bounds[i] for i in indices}
print(json.dumps({
    "hypothesis": f"The incidence bound is attainable for these target-to-station counts: {sizes}.",
    "test": "Compare the lower bounds with the lengths of independently verified minimum covers.",
    "check": " and ".join(f"len(answer[{i}]) == {bounds[i]}" for i in indices),
}))
