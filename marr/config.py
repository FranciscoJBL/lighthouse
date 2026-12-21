"""Resource limits and provider configuration for one research round."""

from dataclasses import asdict, dataclass
import math
import re
from .kernel import bounded, encode, require


ROLES = ("researcher", "verifier")


def goal(raw, *, child=False):
    require(type(raw) is dict, "Problem must be an object")
    allowed = {"problem", "success", "data"} | (set() if child else {"contract"})
    require(set(raw) <= allowed, "Unknown problem fields")
    for k in ("problem", "success"):
        require(type(raw.get(k)) is str and 0 < len(raw[k].strip()) <= 12000, f"Missing or oversized field {k}")
    require(len(encode(raw)) <= 220000, "Problem too large")
    return {**raw, "data": bounded(raw.get("data", {}))}


@dataclass(frozen=True)
class Limits:
    max_parallel: int = 3
    verify_seconds: int = 5
    request_seconds: int = 90
    max_tokens: int = 32000
    max_output_tokens: int = 1024
    max_agents: int = 6
    evidence_bytes: int = 16 * 1024

    @classmethod
    def parse(cls, raw):
        ranges = {
            "evidence_bytes": (1, 512000),
            "max_parallel": (1, 64), "verify_seconds": (1, 120), "request_seconds": (1, 1800),
            "max_tokens": (0, 10**9), "max_output_tokens": (1, 10**6), "max_agents": (0, 10000),
        }
        require(type(raw) is dict and raw.keys() <= ranges.keys(),
                "Only resource limits apply in v1. Use " + ", ".join(ranges))
        lim = cls(**raw)
        for key, value in asdict(lim).items():
            low, high = ranges[key]
            require(type(value) is int and low <= value <= high, f"{key} out of range [{low}, {high}]")
        return lim


def config(raw):
    require(type(raw) is dict and set(raw) <= {"web", "trace", "mode", "backend", "models", "roles", "limits",
            "distinct_reviewer_model", "plan_budget", "endpoint", "key_env", "prices"}, "Invalid configuration")
    require(raw.get("trace", "full") in ("full", "metadata"), "Unknown trace level")
    require(raw.get("mode", "research") == "research",
            "Only research runs are supported. Remove the old mode setting.")
    backend = raw.get("backend", "custom")
    require(backend in ("custom", "chat", "plan"), "Unsupported backend")
    models = raw.get("models", ["local"] if backend == "custom" else [])
    require(type(models) is list and len(models) > 0 and all(type(m) is str and m.strip() for m in models),
            "Supply at least one model")
    roles = raw.get("roles", {})
    require(type(roles) is dict and set(roles) <= set(ROLES), "Unknown role. Expected " + ", ".join(ROLES))
    roles = {r: roles.get(r, models[0]) for r in ROLES}
    require(all(m in models for m in roles.values()), "Role uses a model outside the allowlist")
    distinct = raw.get("distinct_reviewer_model", False)
    require(type(distinct) is bool, "distinct_reviewer_model must be boolean")
    if distinct:
        require(backend != "custom" and roles["verifier"] != roles["researcher"],
                "Verifier requires a distinct model")
    prices = raw.get("prices", {})
    require(type(prices) is dict and set(prices) <= set(models), "Unknown model in prices")
    for rate in prices.values():
        require(type(rate) is dict and {"input", "output"} <= set(rate) <= {"input", "output", "cached"}
                and all(type(n) in (int, float) and 0 <= n <= 10**9 and math.isfinite(n)
                        for n in rate.values()), "Expected nonnegative USD rates per million tokens")
    supplied = raw.get("limits", {})
    require(type(supplied) is dict, "Expected a limits object")
    require(backend == "custom" or "max_tokens" in supplied, "Explicit max_tokens required for remote research")
    if backend == "plan":
        require("endpoint" not in raw and "key_env" not in raw and not prices,
                "Plan runs cannot use API settings")
        raw = {"trace": "metadata", **raw}
        require(all(re.fullmatch(r"(codex|claude)(:[a-zA-Z0-9][a-zA-Z0-9._-]{0,100})?", m)
                    for m in models), "Expected codex or claude with an optional :model")
        policy = raw.get("plan_budget")
        require(type(policy) is dict and set(policy) in ({"percent"}, {"tokens_only"}),
                "Supply a subscription percentage or explicit tokens_only")
        if "percent" in policy:
            amount = policy["percent"]
            require(type(amount) in (int, float) and 0 <= amount <= 100, "Expected 0 to 100 percentage points")
        else:
            require(policy["tokens_only"] is True, "Token-only mode requires explicit consent")
        require(supplied.get("max_parallel", 1) == 1,
                "Plan usage is measured serially. Set max_parallel to one.")
        supplied = {**supplied, "max_parallel": 1}
        if distinct:
            require(all(":" in m for m in models), "Pin model IDs to request verifier model separation")
    else:
        require("plan_budget" not in raw, "Plan budgets require the plan backend")
    limits = asdict(Limits.parse(supplied))
    return {**raw, "mode": "research", "prices": prices, "backend": backend, "roles": roles, "models": models,
            "limits": limits, "distinct_reviewer_model": distinct}


class Exhausted(Exception):
    pass
