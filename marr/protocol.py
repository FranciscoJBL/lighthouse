"""Validate a single protocol contribution before it can change the investigation."""

from .config import Scope, goal
from .coordination import hypothesis_check
from .kernel import Invalid, contract, encode, require


def text_field(obj, key):
    value = obj.get(key)
    require(type(value) is str and 0 < len(value.strip()) <= 12000, f"Missing or oversized {key}")
    return value


def candidate(reply):
    require(type(reply) is dict and "answer" in reply, "Missing answer")
    field = "explanation" if "explanation" in reply else "evidence"
    return {"answer": reply["answer"], "explanation": text_field(reply, field)}


def tasks_for(need):
    tasks = need if isinstance(need, list) else [need]
    require(tasks, "A dependency needs problem, success and why")
    for task in tasks:
        require(type(task) is dict, "Expected dependency with problem, success and why")
        text_field(task, "why")
        Scope.validate_caps(task.get("limits", {}))
        goal({k: v for k, v in task.items() if k not in ("why", "limits")}, child=True)
    return tasks


def decision_fields(decision, level):
    require(type(decision) is dict, "Expected director object")
    Scope.validate_caps(decision.get("limits", {}))
    if "contract" not in decision:
        text_field(decision, "obstacle")
        return
    require("obstacle" not in decision, "Send either contract or obstacle")
    try:
        contract(decision["contract"], level)
    except (ValueError, SyntaxError, RecursionError) as exc:
        expected = "calibration with format and cases" if level else "python with format and predicate"
        raise Invalid(f"Expected {expected}. {str(exc)[:240]}") from exc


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
                text_field(reply, "evidence")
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
