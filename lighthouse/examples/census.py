"""Predict pair counts using only pairs that include a leading region."""
import json
import sys

request = json.load(sys.stdin)
data = request["data"]
populations = sorted(data["n"], reverse=True)
leaders = min(1 + len(request["failures"]), len(populations) - 1)
pairs = sum(2 * (populations[i] + n) >= data["total"]
            for i in range(leaders) for n in populations[i + 1:])
group = "the largest region" if leaders == 1 else f"one of the {leaders} largest regions"
print(json.dumps({
    "hypothesis": f"Every pair reaching half the population includes {group}.",
    "test": f"Count all qualifying pairs independently. More than {pairs} would reveal another route to half.",
    "check": f"answer['qualifying_pairs'] == {pairs}",
}))
