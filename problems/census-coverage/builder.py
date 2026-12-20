"""A sorted prefix dominates every other subset of the same size."""
import json
import sys
from itertools import accumulate
from bisect import bisect_left

d = json.load(sys.stdin)["data"]
n = d["n"]
rank = sorted(range(len(n)), key=n.__getitem__, reverse=True)
p = list(accumulate(n[i] for i in rank))
counts = [bisect_left(p, (d["total"]*target+99)//100)+1 for target in d["targets"]]
# Two pointers count all qualifying pairs on the ascending array.
v = sorted(n)
i, j, pairs = 0, len(v)-1, 0
while i < j:
    if 2*(v[i]+v[j]) >= d["total"]:
        pairs += j-i
        j -= 1
    else:
        i += 1
margin = p[1] - d["total"]//2
print(json.dumps({"answer": {"rank": rank, "counts": counts, "qualifying_pairs": pairs, "margin": margin},
    "explanation": f"Selecting the largest regions maximizes population at each size. Exactly {pairs} distinct pair(s) attain half. The top two contain {p[1]:,} people."}))
