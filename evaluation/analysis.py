"""Paired, finite contrasts over complete binary grids. Each input and cap is a separate block."""

from collections import Counter
from itertools import combinations
from statistics import mean

FACTORS = "ABCDE"
BUDGETS = (18, 22, 26)
MASKS = ["".join(s) for n in range(len(FACTORS) + 1) for s in combinations(FACTORS, n)]


def contrasts(rows):
    """On minus off, or the change in that contrast when a second factor turns on."""
    grid = {frozenset(r["factors"]): r for r in rows}
    if (len({(r["case"], r["cap"], r["version"], r["policy"]) for r in rows}) != 1
            or len(rows) != len(MASKS) or set(grid) != set(map(frozenset, MASKS))):
        raise ValueError("Expected exactly one complete matched block")

    def effect(on, metric):
        def delta(mask, rest):
            if not rest:
                return metric(grid[mask])
            key, *tail = rest
            return delta(mask | {key}, tail) - delta(mask, tail)
        return mean(delta(mask, on) for mask in grid if mask.isdisjoint(on))

    return {keys: {"verified_pp": effect(keys, lambda r: 100 * (r["status"] == "verified")),
                   "calls": effect(keys, lambda r: r["calls"]),
                   "predictions": effect(keys, lambda r: int(r["prediction"] in ("test_passed", "test_failed")))}
            for keys in MASKS if 1 <= len(keys) <= 2}


def table(lines, headers, rows):
    lines.extend(["", "| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)])
    lines.extend("| " + " | ".join(map(str, row)) + " |" for row in rows)


def report(rows, full):
    """Make incomplete blocks fail loudly. Keep failed and exhausted cells in every contrast."""
    expected = 2 + len(BUDGETS) * (len(MASKS) + 6) + 9 * full
    if len(rows) != expected or len({r["name"] for r in rows}) != expected:
        raise ValueError("Duplicate or missing evaluation run")
    blocks = {cap: [r for r in rows if r["policy"] == "matrix" and r["cap"] == cap]
              for cap in BUDGETS}
    effects = {cap: contrasts(block) for cap, block in blocks.items()}
    outcomes = Counter(r["status"] for r in rows)
    lines = ["# Coordination benchmark", "",
             f"{len(rows)} local runs including two warm-ups. Each cell shows the outcome and role calls.",
             f"Outcomes included {outcomes['verified']} verified, {outcomes['conditional']} conditional, "
             f"{outcomes['exhausted']} exhausted and {outcomes['failed']} failed.",
             f"The suite used {sum(r['calls'] for r in rows):,} local role calls and "
             f"{sum(r['tokens'] for r in rows):,} model API tokens.",
             "Every verified solution passed replay and an independent program review.",
             "The comparisons cover deterministic policies on a fixed graph. They do not estimate model performance.",
             "", "## Santiago Metro controls", "",
             "One solver uses the published dynamic program. A leaf uses greedy construction.",
             "The adaptive planner can decline subdivision. The factorial planner always requests both targets.",
             "See `evaluation/README.md` in the checkout for budgets, interventions and prior work."]

    def cell(row):
        return f"{row['status']} · {row['calls']}"

    def across(policy, factors, version="0.6.0"):
        matches = [r for r in rows if (r["version"], r["policy"], r["factors"]) == (version, policy, factors)]
        if sorted(r["cap"] for r in matches) != list(BUDGETS):
            raise ValueError("Unmatched control")
        return [cell(r) for r in sorted(matches, key=lambda r: r["cap"])]

    headers = [f"Cap {n}" for n in BUDGETS]
    table(lines, ["Policy", *headers], [
        ["0.5.0 split", *across("previous", "", "0.5.0")],
        ["0.5.0 one exact solver", *across("direct", "", "0.5.0")],
        ["0.6.0 one exact solver", *across("direct", "BE")],
        ["0.6.0 greedy leaf", *across("leaf", "BE")],
        ["0.6.0 greedy leaf with alternative", *across("leaf", "BDE")],
        ["0.6.0 split, cold", *across("matrix", "BDE")],
        ["0.6.0 split, warm", *across("matrix", "ABCDE")],
        ["0.6.0 adaptive, warm", *across("adaptive", "ABCDE")]])
    seeds = [r for r in rows if r["policy"] == "seed"]
    lines.extend(["", f"Preparing the two child archives took {sum(r['calls'] for r in seeds)} calls in total.",
                  "These conditional runs are separate from the consumer budgets. The full goal was never cached.",
                  "", "## All 32 combinations", "",
                  "A imports counterexamples. B holds calls. C imports witnesses. D offers an alternative.",
                  "E supplies a separately executable prediction. Off means no interventions in this table."])
    table(lines, ["Factors", *headers], [[mask or "Off", *across("matrix", mask)] for mask in MASKS])
    lines.extend(["", "## Matched effects", "",
                  "Each cell gives the change in verified share (percentage points) and the change in mean calls.",
                  "Single letters average 16 paired differences. Pairs average eight differences of differences.",
                  "Early exhaustion can reduce calls. Read costs together with outcomes."])

    def effect_cell(entry):
        return f"{entry['verified_pp']:+.2f} pp / {entry['calls']:+.3f}"

    table(lines, ["Factors", *headers], [[key, *(effect_cell(effects[cap][key]) for cap in BUDGETS)]
                                        for key in effects[BUDGETS[0]]])
    predictions = [r for block in blocks.values() for r in block if "E" in r["factors"]]
    lines.extend(["", "## Predictions on the full graph", "",
                  f"Of {len(predictions)} factorial runs with a prediction, "
                  f"{sum(r['prediction'] == 'test_failed' for r in predictions)} failed the prediction test, "
                  f"{sum(r['prediction'] == 'test_passed' for r in predictions)} passed it and "
                  f"{sum(r['prediction'] == 'untested' for r in predictions)} remained untested.",
                  "The test compares greedy sizes with the independently verified sizes."])
    if full:
        lines.extend(["", "## Build checks", "",
                      "Each study uses its original local programs. Warm runs import the published archive."])
        studies = [r for r in rows if r["policy"] == "study"]
        table(lines, ["Study", "0.5.0", "0.6.0", "0.6.0 warm"],
              [[case, *[cell(r) for r in studies if r["case"] == case]]
               for case in sorted({r["case"] for r in studies})])
    return "\n".join(lines) + "\n", effects
