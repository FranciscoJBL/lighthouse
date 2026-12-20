"""Construct complete rival claims under three plausible counting errors."""
from itertools import combinations, accumulate
import json
import sys

d = json.load(sys.stdin)["data"]
n = d["n"]
order = sorted(range(len(n)), key=lambda i: -n[i])
def candidate(r):
    sums = list(accumulate(n[i] for i in r))
    return {"rank": r, "counts": [next(i+1 for i,x in enumerate(sums) if 100*x >= t*d["total"]) for t in d["targets"]],
            "qualifying_pairs": sum(2*(x+y) >= d["total"] for x,y in combinations(n,2)),
            "margin": sums[1]-d["total"]//2}
duplicate = candidate([order[0]]+order[:-1])
swapped = candidate([order[0],order[2],order[1]]+order[3:])
near = candidate(order)
near["counts"][-1] -= 1
print(json.dumps({"probes":[
    {"answer": duplicate, "reason": "Counting the largest region twice inflates coverage."},
    {"answer": swapped, "reason": "Substituting the third largest region can change the majority."},
    {"answer": near, "reason": "One fewer region is claimed to suffice for the 99% threshold."}]}))
