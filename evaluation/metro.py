"""Local solvers for the published Metro criterion. All answers come from the input graph."""

from itertools import combinations


def greedy(data, reverse=False):
    """Cover as many outstanding line incidences as possible, breaking ties by station ID."""
    result = []
    for target in data["requirements"]:
        remaining = [target] * len(data["lines"])
        pool = list(range(len(data["edges"])))
        if reverse:
            pool.reverse()
        chosen = []
        while max(remaining) > 0:
            def gain(i):
                return sum(remaining[line] > 0 for line in data["edges"][i])

            station = max(pool, key=gain)
            if not gain(station):
                raise ValueError("No cover exists for this target")
            pool.remove(station)
            chosen.append(station)
            for line in data["edges"][station]:
                remaining[line] -= 1
        result.append(sorted(chosen))
    return result


def project(source, target):
    return {"problem": f"Find a minimum Santiago Metro cover for multiplicity {target}.",
            "success": source["success"], "data": dict(source["data"], requirements=[target])}


def challenge(data):
    """Look for a size-optimal selection with an actual deficit on a specific line."""
    target, = data["requirements"]
    n = len(data["lines"])
    size = (target * n + 1) // 2
    for count, row in enumerate(combinations(range(len(data["edges"])), size), 1):
        for line in range(n):
            if sum(line in data["edges"][i] for i in row) < target:
                return {"examined": count, "probes": [{"answer": [list(row)],
                        "reason": f"Line {data['lines'][line]} has fewer than {target} incidences."}]}
    raise ValueError("No size-matched near miss found")


# A necessary bound to refine through counterexamples. Only used for proposed child rules.
BOUND = {"kind": "python", "format": "A list of station ID lists, one per target.",
         "predicate": """islist(answer) and len(answer) == len(data['requirements'])
and all(islist(answer[j]) and len(answer[j]) == (data['requirements'][j]*len(data['lines'])+1)//2
        for j in range(len(answer)))"""}

EXACT = {"strategy": "Use dynamic programming over capped line counts.",
         "test": "Check whether an exact cover closes the gap to the incidence bound."}


class Metro:
    """All arms use the same computations and the same external challenge and review programs."""

    offline = True

    def __init__(self, programs, source, factors, policy):
        self.programs = programs
        self.source = source
        self.factors = factors
        self.policy = policy

    def ask(self, role, model, ctx):
        data = ctx["goal"]["data"]
        targets = data["requirements"]
        if role == "hypothesizer":
            sizes = list(map(len, greedy(data)))
            reply = {"hypothesis": f"Greedy cover sizes {sizes} are minimal for targets {targets}.",
                     "test": "Compare the predicted sizes to independently verified minimum covers."}
            if "E" in self.factors:
                reply["check"] = " and ".join(f"len(answer[{i}]) == {size}"
                                              for i, size in enumerate(sizes))
            return reply
        if role == "director":
            # Counterexample-guided refinement from a necessary bound to the full criterion.
            return {"contract": self.source["contract"] if ctx["feedback"] else BOUND}
        if role == "adversary" and len(targets) == 1:
            return challenge(data)
        if role == "reviewer" and ctx["phase"] == "contract":
            # Check exact projection. The pinned predicate is parameterized by requirements.
            ok = (ctx["contract"] == self.source["contract"] and len(targets) == 1
                  and targets[0] in self.source["data"]["requirements"]
                  and ctx["goal"] == project(self.source, targets[0]))
            return {"accept": ok, "reason": f"Exact projection of the pinned Metro rule and graph: {ok}."}
        if role == "planner":
            split = len(targets) > 1 and self.policy not in ("direct", "leaf")
            if self.policy == "adaptive":
                split = split and len(targets) <= ctx["delegation"]["affordable"]
            tasks = [dict(project(self.source, t), why=f"Supply the minimum cover for target {t}.")
                     for t in targets] if split else []
            plan = {"tasks": tasks}
            if "D" in self.factors and not tasks:
                plan["alternative"] = EXACT
            return plan
        if role == "builder":
            if ctx["children"]:
                rows = {child["goal"]["data"]["requirements"][0]: child["answer"][0]
                        for child in ctx["children"]}
                return {"answer": [rows[t] for t in targets],
                        "explanation": "Assemble the independently checked covers in target order."}
            exact = ctx.get("strategy", {}).get("strategy") == EXACT["strategy"]
            if self.policy not in ("direct", "seed") and not exact:
                reverse = bool(ctx["previous"])
                return {"answer": greedy(data, reverse),
                        "explanation": f"Maximize outstanding coverage. Reverse ID tie order: {reverse}."}
        # Exact DP, full-graph adversary and blind exhaustive reviewer run in separate interpreters.
        return self.programs.ask(role, model, ctx)
