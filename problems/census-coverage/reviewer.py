"""Independent exhaustive check over all subsets without sorting a prefix."""
from itertools import combinations
import json
import sys

msg = json.load(sys.stdin)
d, a = msg["data"], msg["answer"]
n = d["n"]
maxima = []
pairs = 0
tested = 0
for k in range(len(n)+1):
    best = 0
    for subset in combinations(n, k):
        count = sum(subset)
        tested += 1
        best = max(best, count)
        if k == 2 and 2*count >= d["total"]:
            pairs += 1
    maxima.append(best)
limits = [next(k for k, s in enumerate(maxima) if s*100 >= p*d["total"]) for p in d["targets"]]
r = a["rank"]
ok = (set(r) == set(range(len(n))) and len(r) == len(n)
      and all(sum(n[i] for i in r[:k]) == v for k,v in enumerate(maxima))
      and a["counts"] == limits and a["qualifying_pairs"] == pairs
      and a["margin"] == maxima[2] - d["total"]//2 and sum(n) == d["total"])
print(json.dumps({"accept": ok, "reason": f"Enumeration covered {tested:,} regional subsets. It found {pairs} qualifying pair(s) and minimum counts {limits}."}))
