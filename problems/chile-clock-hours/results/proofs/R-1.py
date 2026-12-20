"""Self-contained kernel embedded in Python certificates."""

import ast
import json
import operator


class Invalid(ValueError):
    """Unsupported data, predicate or operation."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def encode(obj):
    return json.dumps(obj, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))


def bounded(obj, depth=0):
    require(depth < 32, "JSON nesting too deep")
    if type(obj) is int:
        require(obj.bit_length() <= 4096, "Integer out of range")
    elif type(obj) is str:
        require(len(obj) <= 16384, "String too long")
    elif type(obj) is list:
        for item in obj:
            bounded(item, depth + 1)
    elif type(obj) is dict:
        for key, value in obj.items():
            require(type(key) is str, "Non-string key")
            bounded(key, depth + 1)
            bounded(value, depth + 1)
    else:
        raise Invalid("Expected integers, strings, lists or JSON objects")
    return obj


def integer(v):
    require(type(v) is int, "Expected an integer")
    return bounded(v)


def boolean(v):
    require(type(v) is bool, "Expected a boolean")
    return v


ARITH = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
         ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}
CMP = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
       ast.Eq: operator.eq, ast.NotEq: operator.ne}
FUNCS = {"all", "any", "sum", "min", "max", "len", "range", "abs", "isint", "islist"}
ALLOWED = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Store, ast.UnaryOp,
           ast.USub, ast.Not, ast.BoolOp, ast.And, ast.Or, ast.BinOp, ast.IfExp,
           ast.Compare, ast.Subscript, ast.Call, ast.GeneratorExp, ast.comprehension,
           *ARITH, *CMP)


def parse(predicate):
    require(type(predicate) is str and 0 < len(predicate) <= 8192, "Missing or oversized predicate")
    tree = ast.parse("(\n" + predicate + "\n)", mode="eval")
    compile(tree, "<predicate>", "eval")  # Check grammar without calling eval.
    nodes = list(ast.walk(tree))
    require(len(nodes) <= 1200, "Too many predicate nodes")
    require(any(isinstance(n, ast.Name) and n.id == "answer" for n in nodes),
            "Predicate must reference answer")
    for n in nodes:
        require(isinstance(n, ALLOWED), f"Unsupported syntax: {type(n).__name__}")
        if isinstance(n, ast.Constant):
            require(type(n.value) in (int, bool, str), "Unsupported literal")
            if type(n.value) is not bool:
                bounded(n.value)
        if isinstance(n, ast.Call):
            require(isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords
                    and (1 <= len(n.args) <= 3 if n.func.id == "range" else len(n.args) == 1),
                    "Unsupported function or arity")
        if isinstance(n, ast.comprehension):
            require(not n.is_async and isinstance(n.target, ast.Name)
                    and n.target.id not in {"data", "answer", *FUNCS}, "Invalid loop variable")

    def names(n, scope):
        if isinstance(n, ast.Name):
            require(n.id in scope, f"Free variable: {n.id}")
        elif isinstance(n, ast.GeneratorExp):
            for gen in n.generators:
                names(gen.iter, scope)
                scope = scope | {gen.target.id}
                for cond in gen.ifs:
                    names(cond, scope)
            names(n.elt, scope)
        elif isinstance(n, ast.Call):
            for arg in n.args:
                names(arg, scope)
        else:
            for child in ast.iter_child_nodes(n):
                names(child, scope)

    names(tree, {"answer", "data"})
    return tree.body


def contract(spec, level):
    require(type(level) is int and 0 <= level <= 12, "Invalid formalization level")
    require(type(spec) is dict and type(spec.get("format")) is str and spec["format"].strip(),
            "Missing contract format")
    require(len(encode(spec)) <= 160000, "Contract too large")
    if level == 0:
        require(set(spec) == {"kind", "format", "predicate"} and spec["kind"] == "python",
                "Expected a Python contract")
        parse(spec["predicate"])
    else:
        require(set(spec) == {"kind", "format", "cases"} and spec["kind"] == "calibration",
                "Expected a calibration contract")
        cases = spec["cases"]
        require(type(cases) is list and 2 <= len(cases) <= 24, "Expected 2 to 24 cases")
        seen = {}
        for case in cases:
            require(type(case) is dict and set(case) == {"data", "answer", "expected"}
                    and type(case["expected"]) is bool, "Malformed case")
            bounded(case["data"])
            if level == 1:
                bounded(case["answer"])
            else:
                contract(case["answer"], level - 2)
            key = encode([case["data"], case["answer"]])
            require(key not in seen or seen[key] == case["expected"], "Contradictory cases")
            seen[key] = case["expected"]
        require(set(seen.values()) == {True, False}, "Missing positive or negative case")
    return spec


class Machine:
    """Step-limited interpreter for the supported predicate language."""

    def __init__(self):
        self.steps = 300000
        self.failure = ''

    def tick(self):
        self.steps -= 1
        require(self.steps >= 0, "Evaluation budget exhausted")

    def items(self, n, e):
        if isinstance(n, ast.GeneratorExp):
            yield from self.generate(n, e, 0)
        else:
            seq = self.visit(n, e)
            require(type(seq) in (list, range), "Expected a list or range")
            for v in seq:
                self.tick()
                yield v

    def generate(self, n, e, i):
        if i == len(n.generators):
            yield self.visit(n.elt, e)
            return
        gen = n.generators[i]
        for v in self.items(gen.iter, e):
            local = {**e, gen.target.id: v}
            if all(boolean(self.visit(cond, local)) for cond in gen.ifs):
                yield from self.generate(n, local, i + 1)

    def visit(self, n, e):
        self.tick()
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.Name):
            return e[n.id]
        if isinstance(n, ast.Subscript):
            obj, key = self.visit(n.value, e), self.visit(n.slice, e)
            if type(obj) is dict:
                require(type(key) is str, "Expected a string key")
            else:
                require(type(obj) in (str, list, range), "Invalid indexed access")
                integer(key)
            return obj[key]
        if isinstance(n, ast.UnaryOp):
            v = self.visit(n.operand, e)
            return not boolean(v) if isinstance(n.op, ast.Not) else -integer(v)
        if isinstance(n, ast.BoolOp):
            fn = all if isinstance(n.op, ast.And) else any
            return fn(boolean(self.visit(a, e)) for a in n.values)
        if isinstance(n, ast.IfExp):
            return self.visit(n.body if boolean(self.visit(n.test, e)) else n.orelse, e)
        if isinstance(n, ast.BinOp):
            return integer(ARITH[type(n.op)](integer(self.visit(n.left, e)), integer(self.visit(n.right, e))))
        if isinstance(n, ast.Compare):
            left = self.visit(n.left, e)
            for op, right in zip(n.ops, n.comparators):
                value = self.visit(right, e)
                require(type(left) is type(value), "Cannot compare different types")
                if not CMP[type(op)](left, value):
                    return False
                left = value
            return True
        if isinstance(n, ast.Call):
            f = n.func.id
            if f in ("all", "any", "sum", "min", "max"):
                it = self.items(n.args[0], e)
                if f in ("all", "any"):
                    return (all if f == "all" else any)(boolean(x) for x in it)
                return integer({"sum": sum, "min": min, "max": max}[f](integer(x) for x in it))
            if f == "range":
                r = range(*(integer(self.visit(a, e)) for a in n.args))
                require(len(r) <= 100000, "Range too large")
                return r
            x = self.visit(n.args[0], e)
            if f == "isint":
                return type(x) is int
            if f == "islist":
                return type(x) is list
            return len(x) if f == "len" else abs(integer(x))
        raise Invalid("Unsupported expression")

    def check(self, level, spec, data, answer):
        contract(spec, level)
        if level == 0:
            tree = parse(spec["predicate"])
            env = {"data": bounded(data), "answer": bounded(answer)}
            terms = tree.values if isinstance(tree, ast.BoolOp) and isinstance(tree.op, ast.And) else [tree]
            for term in terms:
                if not boolean(self.visit(term, env)):
                    self.failure = "Failed clause: " + ast.unparse(term)[:300]
                    return False
            return True
        contract(answer, level - 1)
        for i, test in enumerate(spec["cases"]):
            actual = self.check(level - 1, answer, test["data"], test["answer"])
            if actual != test["expected"]:
                self.failure = f"Case {i+1}: expected {test['expected']} but received {actual}"
                return False
        return True


def verify(payload):
    try:
        machine = Machine()
        ok = machine.check(payload["level"], payload["contract"], payload["data"], payload["answer"])
        return {"accepted": ok, "reason": "Valid certificate" if ok else machine.failure}
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, SyntaxError, RecursionError) as exc:
        return {"accepted": False, "reason": f"{type(exc).__name__}: {str(exc)[:320]}"}


PAYLOAD = json.loads('{"answer":{"by_zone":[[15,15],[6,6],[14,14],[15,15]],"hours":[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20]},"contract":{"format":"hours in increasing order, by_zone as [missing, repeated] per zone.","kind":"python","predicate":"islist(answer[\'hours\']) and all(isint(h) and 0 <= h < 24 for h in answer[\'hours\'])\\nand all(answer[\'hours\'][i-1] < answer[\'hours\'][i] for i in range(1,len(answer[\'hours\'])))\\nand all(len(e) == 4 and 0 <= e[0] < len(data[\'zones\']) and data[\'first\'] <= e[1] <= data[\'last\']\\n       and 0 <= e[2] < 24 and (e[3] == 0 or e[3] == 2) for e in data[\'events\'])\\nand all(any(h == v for v in answer[\'hours\']) == all(e[2] != h for e in data[\'events\']) for h in range(24))\\nand islist(answer[\'by_zone\']) and len(answer[\'by_zone\']) == len(data[\'zones\'])\\nand all(islist(answer[\'by_zone\'][i]) and len(answer[\'by_zone\'][i]) == 2\\n        and all(answer[\'by_zone\'][i][j] == sum(1 for e in data[\'events\'] if e[0] == i and e[3] == 2*j)\\n        for j in range(2)) for i in range(len(data[\'zones\'])))"},"data":{"event_format":"zone index, YYYYMMDD, local hour, number of UTC occurrences","events":[[0,20100403,23,2],[0,20101010,0,0],[0,20110507,23,2],[0,20110821,0,0],[0,20120428,23,2],[0,20120902,0,0],[0,20130427,23,2],[0,20130908,0,0],[0,20140426,23,2],[0,20140907,0,0],[0,20160514,23,2],[0,20160814,0,0],[0,20170513,23,2],[0,20170813,0,0],[0,20180512,23,2],[0,20180812,0,0],[0,20190406,23,2],[0,20190908,0,0],[0,20200404,23,2],[0,20200906,0,0],[0,20210403,23,2],[0,20210905,0,0],[0,20220402,23,2],[0,20220911,0,0],[0,20230401,23,2],[0,20230903,0,0],[0,20240406,23,2],[0,20240908,0,0],[0,20250405,23,2],[0,20250907,0,0],[1,20100403,23,2],[1,20101010,0,0],[1,20110507,23,2],[1,20110821,0,0],[1,20120428,23,2],[1,20120902,0,0],[1,20130427,23,2],[1,20130908,0,0],[1,20140426,23,2],[1,20140907,0,0],[1,20160514,23,2],[1,20160814,0,0],[2,20100403,23,2],[2,20101010,0,0],[2,20110507,23,2],[2,20110821,0,0],[2,20120428,23,2],[2,20120902,0,0],[2,20130427,23,2],[2,20130908,0,0],[2,20140426,23,2],[2,20140907,0,0],[2,20160514,23,2],[2,20160814,0,0],[2,20170513,23,2],[2,20170813,0,0],[2,20180512,23,2],[2,20180812,0,0],[2,20190406,23,2],[2,20190908,0,0],[2,20200404,23,2],[2,20200906,0,0],[2,20210403,23,2],[2,20210905,0,0],[2,20220402,23,2],[2,20220911,0,0],[2,20230401,23,2],[2,20230903,0,0],[2,20240406,23,2],[2,20240908,0,0],[3,20100403,21,2],[3,20101009,22,0],[3,20110507,21,2],[3,20110820,22,0],[3,20120428,21,2],[3,20120901,22,0],[3,20130427,21,2],[3,20130907,22,0],[3,20140426,21,2],[3,20140906,22,0],[3,20160514,21,2],[3,20160813,22,0],[3,20170513,21,2],[3,20170812,22,0],[3,20180512,21,2],[3,20180811,22,0],[3,20190406,21,2],[3,20190907,22,0],[3,20200404,21,2],[3,20200905,22,0],[3,20210403,21,2],[3,20210904,22,0],[3,20220402,21,2],[3,20220910,22,0],[3,20230401,21,2],[3,20230902,22,0],[3,20240406,21,2],[3,20240907,22,0],[3,20250405,21,2],[3,20250906,22,0]],"first":20100101,"last":20251231,"release":"2026f","zones":["America/Santiago","America/Punta_Arenas","America/Coyhaique","Pacific/Easter"]},"level":0}')
if __name__ == '__main__':
    result = verify(PAYLOAD)
    print(encode(result))
    raise SystemExit(0 if result['accepted'] else 1)
