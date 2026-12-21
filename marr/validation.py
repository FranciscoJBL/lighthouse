"""Trusted validation methods. The compiler embeds this module only for extended certificates.

Adapters consume data, never commands. Returning False is a definite rejection. Raise
Invalid on malformed inputs or an inconclusive check, including during calibration.
"""

if __package__:
    from .kernel import Invalid, Machine, bounded, contract, encode, require


class Predicate:
    description = "python: a restricted boolean predicate on data and answer"

    @staticmethod
    def validate(spec):
        contract(spec, 0)

    @staticmethod
    def check(machine, spec, data, answer):
        return machine.check(0, spec, data, answer)


class ShortestPath:
    """Primal route and dual lower bound on a finite directed graph."""

    description = ("shortest_path: contract has kind and format only. Data has vertices (count), "
                   "edges [[u,v,nonnegative integer cost],...], starts and ends (zero-based vertex lists). "
                   "Answer has distance, path (vertices), potential (one integer per vertex). "
                   "Potential is at most zero on starts, at least distance on ends and increases "
                   "by at most each edge cost.")

    @staticmethod
    def validate(spec):
        require(set(spec) == {"kind", "format"}, "Expected only kind and format for shortest_path")

    @staticmethod
    def check(machine, spec, data, answer):
        require(type(data) is dict, "Expected graph data")
        n = data.get("vertices")
        require(type(n) is int and 0 < n <= 100000, "Invalid vertex count")

        def vertices(row):
            return type(row) is list and bool(row) and all(type(v) is int and 0 <= v < n for v in row)

        starts, ends, edges = (data.get(k) for k in ("starts", "ends", "edges"))
        require(vertices(starts) and vertices(ends) and type(edges) is list, "Malformed graph")
        weights = {}
        for edge in edges:
            machine.tick()
            require(type(edge) is list and len(edge) == 3 and vertices(edge[:2])
                    and type(edge[2]) is int and edge[2] >= 0, "Invalid directed edge")
            u, v, w = edge
            weights[u, v] = min(w, weights.get((u, v), w))
        if type(answer) is not dict or set(answer) != {"distance", "path", "potential"}:
            return False
        length, path, potential = (answer[k] for k in ("distance", "path", "potential"))
        if not (type(length) is int and length >= 0 and vertices(path) and path[0] in starts
                and path[-1] in ends and type(potential) is list and len(potential) == n
                and all(type(x) is int for x in potential)):
            return False
        cost = 0
        for pair in zip(path, path[1:]):
            machine.tick()
            if pair not in weights:
                return False
            cost += weights[pair]
        return (cost == length and all(potential[v] <= 0 for v in starts)
                and all(potential[v] >= length for v in ends)
                and all(potential[v] - potential[u] <= w for (u, v), w in weights.items()))


# Only reviewed implementations shipped with the package are selectable by an archive.
METHODS = {"python": Predicate, "shortest_path": ShortestPath}


def validate_method(spec, level):
    """Validate the complete method and report whether it needs the extended runtime."""
    require(type(level) is int and 0 <= level <= 12, "Invalid formalization level")
    require(type(spec) is dict and type(spec.get("format")) is str and spec["format"].strip(),
            "Missing contract format")
    require(len(encode(spec)) <= 160000, "Contract too large")
    if not level:
        kind = spec.get("kind")
        require(type(kind) is str and kind in METHODS, "Unknown validation method. Available " + ", ".join(METHODS))
        METHODS[kind].validate(spec)
        return kind != "python"
    if level == 1:
        contract(spec, 1)
        return False
    # Higher levels can mix validation methods. Keep the original Python kernel
    # frozen so historical certificates can still be reconstructed byte for byte.
    require(set(spec) == {"kind", "format", "cases"} and spec["kind"] == "calibration",
            "Expected a calibration contract")
    cases = spec["cases"]
    require(type(cases) is list and 2 <= len(cases) <= 24, "Expected 2 to 24 cases")
    seen, extended = {}, False
    for case in cases:
        require(type(case) is dict and set(case) == {"data", "answer", "expected"}
                and type(case["expected"]) is bool, "Malformed case")
        bounded(case["data"])
        extended |= validate_method(case["answer"], level - 2)
        key = encode([case["data"], case["answer"]])
        require(seen.setdefault(key, case["expected"]) == case["expected"], "Contradictory cases")
    require(set(seen.values()) == {True, False}, "Missing positive or negative case")
    return extended


def method(spec, level):
    validate_method(spec, level)
    return spec


def validate_payload(payload):
    level = payload["level"]
    extended = validate_method(payload["contract"], level)
    if level:
        extended |= validate_method(payload["answer"], level - 1)
    return extended


def evaluate(machine, level, spec, data, answer):
    if not level:
        machine.failure = ""
        verdict = METHODS[spec["kind"]].check(machine, spec, bounded(data), bounded(answer))
        require(type(verdict) is bool, "Validation did not return a verdict")
        return verdict
    for i, case in enumerate(spec["cases"]):
        actual = evaluate(machine, level - 1, answer, case["data"], case["answer"])
        if actual is not case["expected"]:
            machine.failure = f"Case {i+1}: expected {case['expected']} but received {actual}"
            return False
    return True


def verify_extended(payload):
    try:
        validate_payload(payload)
        machine = Machine()
        accepted = evaluate(machine, payload["level"], payload["contract"], payload["data"], payload["answer"])
        return {"accepted": accepted, "reason": "Valid certificate" if accepted else
                (machine.failure or "Failed clause: invalid witness for validation method")}
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, SyntaxError, RecursionError) as exc:
        return {"accepted": False, "reason": f"{type(exc).__name__}: {str(exc)[:320]}"}
