"""Search for maximum-coverage near misses and a repeated-location alternative."""
from itertools import combinations
import json
import sys

d = json.load(sys.stdin)["data"]
indices = range(len(d["edges"]))
def score(s,r):
    n = [0]*len(d["lines"])
    for i in s:
        for line in d["edges"][i]:
            n[line] += 1
    return sum(min(r,x) for x in n)

def best(k,r):
    return list(max(combinations(indices,k),key=lambda s:score(s,r)))

sizes = [(r*len(d["lines"])+1)//2 for r in d["requirements"]]
one, two = [best(k,r) for r,k in enumerate(sizes,1)]
dupe = max((sorted(one[:-1]+[i]) for i in one[:-1]), key=lambda s:score(s,1))
print(json.dumps({"probes":[
    {"answer":[best(sizes[0]-1,1),two], "reason":"The strongest one-site-short candidate leaves a line uncovered."},
    {"answer":[one,best(sizes[1]-1,2)], "reason":"Maximizing coverage with one fewer site misses the second target."},
    {"answer":[dupe,two], "reason":"A list of the right length repeats a site instead of selecting distinct stations."}]}))
