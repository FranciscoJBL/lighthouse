"""Branch allocations count against every ancestor."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
import math
import re
from .kernel import bounded, encode, require


ROLES = ("hypothesizer", "director", "planner", "builder", "adversary", "reviewer")
PAIRS = {"hypothesizer": "director", "planner": "builder"}


def assign_agents(models, limit, programs=()):
    """Reuse compatible authors regardless of the ceiling. Charge only on dispatch."""
    owners = {r: (r if programs or r in ("adversary", "reviewer") else "author", models[r])
              for r in programs or ROLES}
    ids = {owner: f"agent-{i}" for i, owner in enumerate(dict.fromkeys(owners.values()), 1)}
    return {role: ids[owner] for role, owner in owners.items()}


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
    max_hypotheses: int = 3
    max_retries: int = 2
    max_meta_depth: int = 2
    max_depth: int = 5
    max_subdivisions: int = 12
    max_subagents: int = 48
    max_parallel: int = 3
    verify_seconds: int = 5
    request_seconds: int = 90
    max_tokens: int = 32000
    max_output_tokens: int = 1024
    max_agents: int = len(ROLES)
    max_repairs: int = 1

    @classmethod
    def parse(cls, raw):
        require(type(raw) is dict and set(raw) <= set(asdict(cls())), "Unknown limit")
        lim = cls(**raw)
        maxima = (20, 30, 12, 32, 1000, 10000, 64, 120, 1800, 10**9, 10**6, 10000, 10)
        for (k, v), top in zip(asdict(lim).items(), maxima):
            minimum = 1 if k in ("max_hypotheses", "max_parallel", "verify_seconds", "request_seconds", "max_output_tokens") else 0
            require(type(v) is int and minimum <= v <= top, f"{k} out of range [{minimum}, {top}]")
        return lim


# Only these resource limits apply to problem-driven research. Scope and the
# remaining Limits fields support the pre-1.0 archive and program protocol.
RESOURCES = ("max_agents", "max_parallel", "max_tokens", "max_output_tokens", "verify_seconds", "request_seconds")


def config(raw, *, problems=False):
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
    names = ("researcher", "verifier") if problems else ROLES
    judge = "verifier" if problems else "reviewer"
    roles = raw.get("roles", {})
    require(type(roles) is dict and set(roles) <= set(names), "Unknown role. Expected " + ", ".join(names))
    roles = {r: roles.get(r, models[0]) for r in names}
    require(all(m in models for m in roles.values()), "Role uses a model outside the allowlist")
    distinct = raw.get("distinct_reviewer_model", False)
    require(type(distinct) is bool, "distinct_reviewer_model must be boolean")
    if distinct:
        other_models = {m for k, m in roles.items() if k != judge}
        require(backend != "custom" and roles[judge] not in other_models,
                "Reviewer requires a distinct model")
    prices = raw.get("prices", {})
    require(type(prices) is dict and set(prices) <= set(models), "Unknown model in prices")
    for rate in prices.values():
        require(type(rate) is dict and {"input", "output"} <= set(rate) <= {"input", "output", "cached"}
                and all(type(n) in (int, float) and 0 <= n <= 10**9 and math.isfinite(n)
                        for n in rate.values()), "Expected nonnegative USD rates per million tokens")
    supplied = raw.get("limits", {})
    if problems:
        require(type(supplied) is dict and set(supplied) <= set(RESOURCES),
                "Only resource limits apply in v1. Use " + ", ".join(RESOURCES))
        require(backend == "custom" or "max_tokens" in supplied, "Explicit max_tokens required for remote research")
    if backend == "plan":
        require("endpoint" not in raw and "key_env" not in raw and not prices,
                "Plan runs cannot use API settings")
        raw = {"trace": "metadata", **raw}
        require(all(re.fullmatch(r"(codex|claude)(:[a-zA-Z0-9][a-zA-Z0-9._-]{0,100})?", m)
                    for m in models), "Expected codex or claude with an optional :model")
        policy = raw.get("plan_budget")
        fallback = "tokens_only" if problems else "calls_only"
        require(type(policy) is dict and set(policy) in ({"percent"}, {fallback}),
                "Supply a subscription percentage or explicit " + fallback)
        if "percent" in policy:
            amount = policy["percent"]
            require(type(amount) in (int, float) and 0 <= amount <= 100, "Expected 0 to 100 percentage points")
        elif problems:
            require(policy["tokens_only"] is True, "Token-only mode requires explicit consent")
        else:
            require(policy["calls_only"] is True and type(supplied) is dict and "max_subagents" in supplied,
                    "Calls-only mode requires an explicit max_subagents")
        require(type(supplied) is dict and supplied.get("max_parallel", 1) == 1,
                "Plan usage is measured serially. Set max_parallel to one.")
        supplied = {**supplied, "max_parallel": 1}
        if distinct:
            require(all(":" in m for m in models), "Pin model IDs to request reviewer model separation")
    else:
        require("plan_budget" not in raw, "Plan budgets require the plan backend")
    limits = asdict(Limits.parse(supplied))
    if problems:
        limits = {k: limits[k] for k in RESOURCES}
    return {**raw, "mode": "research", "prices": prices, "backend": backend, "roles": roles, "models": models,
            "limits": limits, "distinct_reviewer_model": distinct}


class Exhausted(Exception):
    pass


class Scope:
    """All reservations are synchronous on one asyncio event loop."""

    keys = ("max_subagents", "max_subdivisions", "max_depth", "max_meta_depth", "max_retries", "max_hypotheses")

    def __init__(self, limits, parent=None):
        self.parent = parent
        self.cap = {k: limits[k] for k in self.keys}
        self.used = {"max_subagents": 0, "max_subdivisions": 0}
        self.held = self.guarantee = 0

    def ancestors(self):
        scope = self
        while scope is not None:
            yield scope
            scope = scope.parent

    def remaining(self):
        left = self.cap.copy()
        protected = own = 0
        for a in self.ancestors():
            protected += a.held - own
            for k in self.used:
                available = a.cap[k] - a.used[k]
                if k == "max_subagents":
                    available -= protected
                left[k] = min(left[k], available)
            own = a.guarantee
        return left

    @contextmanager
    def delegation(self, children, finish, minimum):
        needed = finish + len(children) * minimum
        if (self.remaining()["max_subagents"] < needed
                or any(c.remaining()["max_subagents"] < minimum for c in children)):
            raise Exhausted(f"Plan needs at least {needed} role calls including {finish} to finish the parent")
        self.held += needed
        for c in children:
            c.guarantee = minimum
        try:
            yield
        finally:
            for c in children:
                self.held -= c.guarantee
                c.guarantee = 0
            self.held -= finish

    def reserve(self, key, count=1):
        if self.remaining()[key] < count:
            raise Exhausted(f"Budget exhausted for {key}")
        for scope in self.ancestors():
            scope.used[key] += count
            if key == "max_subagents" and scope.guarantee:
                consumed = min(count, scope.guarantee)
                scope.guarantee -= consumed
                scope.parent.held -= consumed

    @classmethod
    def validate_caps(cls, caps):
        require(type(caps) is dict and set(caps) <= set(cls.keys), "Unknown local quota")
        for k, v in caps.items():
            require(type(v) is int and v >= (1 if k == "max_hypotheses" else 0), "Invalid local quota")

    def narrow(self, caps):
        self.validate_caps(caps)
        for k, v in caps.items():
            self.cap[k] = min(self.cap[k], v + self.used.get(k, 0))

    def descend(self, meta, caps):
        limits = self.remaining()
        for key in (("max_depth", "max_meta_depth") if meta else ("max_depth",)):
            if not limits[key]:
                raise Exhausted(f"Budget exhausted for {key}")
            limits[key] -= 1
        child = Scope(limits, self)
        child.narrow(caps)
        return child
