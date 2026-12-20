"""Enumerate all station subsets and tally distinct, minimum feasible covers."""
import itertools
import json
import sys

msg = json.load(sys.stdin)
d, a = msg["data"], msg["answer"]
edges = d["edges"]
targets = d["requirements"]
best = {k: [] for k in targets}
tested = 0
for size in range(len(edges)+1):
    for s in itertools.combinations(range(len(edges)),size):
        counts = [0]*len(d["lines"])
        for i in s:
            for v in edges[i]:
                counts[v] += 1
        tested += 1
        for k in targets:
            if min(counts) >= k and (not best[k] or size == len(best[k][0])):
                best[k].append(s)
ok = len(a) == len(targets) and all(tuple(row) in best[k] for k,row in zip(targets, a))
results = []
for k in targets:
    mandatory = sorted(set.intersection(*(set(row) for row in best[k])))
    names = ", ".join(d["stations"][i] for i in mandatory) or "none"
    results.append(f"{len(best[k])} minimum sets for coverage {k}, with mandatory stations {names}")
print(json.dumps({"accept": ok, "reason": f"Enumeration of {tested:,} subsets found " + " and ".join(results) + "."}))
