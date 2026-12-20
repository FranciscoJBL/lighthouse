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


PAYLOAD = json.loads('{"answer":{"counts":[2,4,5,7,10,12,15],"margin":56578,"qualifying_pairs":1,"rank":[6,5,10,8,11,7,13,4,2,9,12,1,3,0,15,14]},"contract":{"format":"Descending zero-based rank, minimum counts, qualifying_pairs and margin.","kind":"python","predicate":"islist(answer[\'rank\']) and len(answer[\'rank\']) == len(data[\'n\'])\\nand len(data[\'names\']) == len(data[\'n\']) and all(v > 0 for v in data[\'n\'])\\nand sum(data[\'n\']) == data[\'total\']\\nand all(isint(i) and 0 <= i < len(data[\'n\']) for i in answer[\'rank\'])\\nand all(answer[\'rank\'][i] != answer[\'rank\'][j] for i in range(len(data[\'n\'])) for j in range(i))\\nand all(data[\'n\'][answer[\'rank\'][j-1]] >= data[\'n\'][answer[\'rank\'][j]] for j in range(1,len(data[\'n\'])))\\nand islist(answer[\'counts\']) and len(answer[\'counts\']) == len(data[\'targets\'])\\nand all(isint(k) and 1 <= k <= len(data[\'n\']) for k in answer[\'counts\'])\\nand all(100*sum(data[\'n\'][answer[\'rank\'][j]] for j in range(answer[\'counts\'][i]-1))\\n    < data[\'targets\'][i]*data[\'total\']\\n    <= 100*sum(data[\'n\'][answer[\'rank\'][j]] for j in range(answer[\'counts\'][i]))\\n    for i in range(len(data[\'targets\'])))\\nand answer[\'qualifying_pairs\'] == sum(1 for i in range(len(data[\'n\'])) for j in range(i)\\n    if 2*(data[\'n\'][i]+data[\'n\'][j]) >= data[\'total\'])\\nand answer[\'margin\'] == data[\'n\'][answer[\'rank\'][0]]+data[\'n\'][answer[\'rank\'][1]]-data[\'total\']//2"},"data":{"n":[244569,369806,635416,299180,832864,1896053,7400741,987228,1123008,512289,1613059,1010423,398230,890284,100745,166537],"names":["Arica y Parinacota","Tarapac\\u00e1","Antofagasta","Atacama","Coquimbo","Valpara\\u00edso","Metropolitana de Santiago","O\'Higgins","Maule","\\u00d1uble","Biob\\u00edo","La Araucan\\u00eda","Los R\\u00edos","Los Lagos","Ays\\u00e9n","Magallanes"],"targets":[50,60,70,80,90,95,99],"total":18480432},"level":0}')
if __name__ == '__main__':
    result = verify(PAYLOAD)
    print(encode(result))
    raise SystemExit(0 if result['accepted'] else 1)
