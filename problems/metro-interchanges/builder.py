"""Dynamic programming over capped line counts, processing each station once."""
import json
import sys

d = json.load(sys.stdin)["data"]
def solve(r):
    # Retain a shortest lexicographic witness and the number of equally short sets.
    states = {(0,)*len(d["lines"]): ((), 1)}
    for i, (x,y) in enumerate(d["edges"]):
        new = states.copy()
        for state, (path, count) in states.items():
            key = tuple(min(r, n + (j in (x,y))) for j,n in enumerate(state))
            alt = path + (i,)
            if key not in new or len(alt) < len(new[key][0]):
                new[key] = alt, count
            elif len(alt) == len(new[key][0]):
                new[key] = min(alt, new[key][0]), count + new[key][1]
        states = new
    return states[(r,)*len(d["lines"])]

solutions = [solve(r) for r in d["requirements"]]
print(json.dumps({"answer": [ids for ids, _ in solutions],
    "explanation": "Dynamic programming found " + " and ".join(
        f"{count} minimum sets of {len(ids)} stations" for ids, count in solutions)
        + ". Each station contributes two incidences, so achieving the rounded capacity bound proves minimality."}))
