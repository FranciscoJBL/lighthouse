"""Validate a single protocol contribution before it can change the investigation."""

import ast

from .config import Scope, goal
from .coordination import hypothesis_check
from .kernel import FUNCS, Invalid, encode, require
from .validation import method


def json_type(value):
    return {dict: "object", list: "array", str: "string", int: "number", float: "number",
            bool: "boolean", type(None): "null"}.get(type(value), type(value).__name__)


def text_field(obj, key):
    require(key in obj, f"Missing {key}. Expected a nonempty string.")
    value = obj[key]
    require(type(value) is str, f"Expected {key} to be a string. Received {json_type(value)}.")
    size = len(value.strip())
    require(size, f"Empty {key}. Expected a nonempty string.")
    require(size <= 12000, f"Oversized {key}. Received {size} characters, maximum 12000.")
    return value


def evidence_text(reply):
    """Preserve structured support as recoverable JSON in the existing text slot."""
    require("evidence" in reply, "Missing evidence. Supply a string, object or array, or an explanation string.")
    value = reply["evidence"]
    if type(value) is str:
        return text_field(reply, "evidence")
    require(type(value) in (dict, list),
            f"Expected evidence to be a string, object or array. Received {json_type(value)}.")
    require(value, f"Empty evidence {json_type(value)}. Supply reproducible support.")
    text = encode(value)
    require(len(text) <= 12000,
            f"Oversized evidence. Received {len(text)} JSON characters, maximum 12000. Use artifacts for files.")
    return text


def candidate(reply):
    require(type(reply) is dict and "answer" in reply, "Missing answer")
    explanation = text_field(reply, "explanation") if "explanation" in reply else evidence_text(reply)
    return {"answer": reply["answer"], "explanation": explanation}


def tasks_for(need):
    tasks = need if isinstance(need, list) else [need]
    require(tasks, "A dependency needs problem, success and why")
    for task in tasks:
        require(type(task) is dict, "Expected dependency with problem, success and why")
        text_field(task, "why")
        Scope.validate_caps(task.get("limits", {}))
        goal({k: v for k, v in task.items() if k not in ("why", "limits")}, child=True)
    return tasks


def predicate_hint(spec):
    """Explain common dialect mismatches only after rejection. Never rewrite a check."""
    expr = spec.get("predicate") if type(spec) is dict else None
    if type(expr) is not str or not 0 < len(expr) <= 8192:
        return ""
    try:
        nodes = list(ast.walk(ast.parse("(\n" + expr + "\n)", mode="eval")))
    except (SyntaxError, ValueError, RecursionError):
        return ""
    hints = []
    calls = {n.func.id for n in nodes if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    if calls - FUNCS:
        hints.append("Unsupported calls " + ", ".join(sorted(calls - FUNCS))[:70] + ".")
    if calls & {"type", "isinstance"} or any(isinstance(n, (ast.Is, ast.IsNot)) for n in nodes):
        hints.append("Use isint(x) or islist(x) for type checks.")
    if any(isinstance(n, ast.Pow) for n in nodes):
        hints.append("Powers (**) are unsupported. Use multiplication for small fixed exponents.")
    return " ".join(hints)


def decision_fields(decision, level):
    require(type(decision) is dict, "Expected director object")
    Scope.validate_caps(decision.get("limits", {}))
    if "contract" not in decision:
        text_field(decision, "obstacle")
        return
    require("obstacle" not in decision, "Send either contract or obstacle")
    try:
        method(decision["contract"], level)
    except (ValueError, SyntaxError, RecursionError) as exc:
        expected = "calibration with format and cases" if level else "a registered method with kind and format"
        if not level and isinstance(decision["contract"], dict) and decision["contract"].get("kind") == "python":
            expected = "python with format and predicate"
        detail = str(exc)[:240]
        if not level and detail.startswith("Unsupported"):
            detail = predicate_hint(decision["contract"]) or detail
        raise Invalid(f"Expected {expected}. {detail}") from exc


def validate_candidate(reply, level):
    proposal = candidate(reply)
    if level:
        decision_fields({"contract": proposal["answer"]}, level - 1)


def validate_reply(role, ctx, reply):
    require(type(reply) is dict and len(encode(reply)) <= 512000, "Expected one bounded JSON object")
    if "read" in reply:
        require(set(reply) == {"read"} and role not in ("adversary", "reviewer")
                and reply["read"] in ("tree", "formats") and reply["read"] not in ctx,
                "Expected a single request for an available resource")
        return
    if "search" in reply:
        require(set(reply) == {"search"} and "web" in ctx, "Unexpected search request")
        require(len(text_field(reply, "search").strip()) <= 300, "Search query exceeds 300 characters")
        return
    if "known_solution" in reply:
        require("web" in ctx, "Prior knowledge requires retrieved evidence")
    if "need" in reply:
        require(ctx.get("can_delegate"), "This call cannot delegate")
        tasks_for(reply["need"])
    if role == "hypothesizer":
        text_field(reply, "hypothesis")
        text_field(reply, "test")
        hypothesis_check(reply, {"level": ctx["level"]})
        if "director" in reply:
            require(ctx.get("also") == "director", "A separate director or pinned rule applies")
        if "answer" in reply:
            require(ctx.get("can_answer"), "A separate builder is required")
            validate_candidate(reply, ctx["level"])
    elif role == "director":
        decision_fields(reply, ctx["level"])
    elif role == "planner":
        require(type(reply.get("tasks")) is list, "Expected tasks array")
        if reply["tasks"]:
            tasks_for(reply["tasks"])
        if "builder" in reply:
            require(ctx.get("also") == "builder" and not reply["tasks"], "A separate builder is required")
            validate_candidate(reply["builder"], ctx["level"])
    elif role == "builder":
        if ctx.get("phase") == "explore" and "answer" not in reply:
            if "need" not in reply:
                text_field(reply, "obstacle")
            if "evidence" in reply:
                evidence_text(reply)
        else:
            validate_candidate(reply, ctx["level"])
    elif role == "adversary":
        probes = reply.get("probes")
        require(type(probes) is list and len(probes) <= 3, "Expected up to three adversarial probes")
        for probe in probes:
            require(type(probe) is dict and "answer" in probe, "Missing probe answer")
            text_field(probe, "reason")
    elif role == "reviewer":
        require(type(reply.get("accept")) is bool, "Reviewer must return a boolean")
        text_field(reply, "reason")
    if "assumptions" in reply:
        items = reply["assumptions"]
        require(type(items) is list and len(items) <= 8 and all(
            type(s) is str and 0 < len(s.strip()) <= 1024 for s in items), "Invalid assumptions")


def compact_goal(item):
    """The canonical record stays intact. Transmit inherited data once, including nested targets."""
    output = dict(item)
    if "target" in item:
        target = compact_goal(item["target"])
        if target.get("data") == item.get("data"):
            target.pop("data", None)
        output["target"] = target
    return output
