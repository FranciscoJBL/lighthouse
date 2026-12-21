"""Compatibility runner for pre-1.0 providers, tests and archived four-program studies."""

import asyncio
from contextlib import contextmanager
import copy
import json
import time
from pathlib import Path

from .artifacts import Attachments
from .chat import BadResponse, Chat
from .config import PAIRS, Exhausted, Scope, assign_agents, config, goal
from .coordination import Alternatives, Knowledge, claims, hypothesis_check, obligation, support, target_id
from .study import Programs
from .kernel import Invalid, encode, require
from .validation import method
from .meter import Ledger
from .plans import Plan
from .observe import Monitor, clean
from .protocol import (candidate as read_candidate, compact_goal, decision_fields, evidence_text,
                       tasks_for, text_field, validate_reply)
from .evidence import Discovery, SEARCH_ROLES, assess_review
from .proof import Compiler, Verifier, digest, proof_path


class Stop(Exception):
    def __init__(self, status, reason, *, retry=True):
        super().__init__(reason)
        self.status = status
        self.retry = retry


def meta_target(item, obstacle):
    return {"problem": "Find an executable contract for the given target.",
            "success": "Cover the target criterion and pass the calibration cases.",
            "target": item, "obstacle": obstacle, "data": item["data"]}


def payload(node, answer):
    return {"level": node["level"], "data": node["goal"]["data"],
            "contract": node["contract"], "answer": answer}


def feedback(node):
    """Give the next proposal a compact account of every earlier outcome on this goal."""
    last = node["attempts"][-1] if node["attempts"] else {}
    stage = "dependencies" if node["children"] else "formalization"
    if not node["children"] and not node.get("audits") and not node.get("obstacle"):
        stage = "hypothesis"
    return {**{k: node.get(k) for k in ("id", "hypothesis", "test", "status")},
            "reason": node["reason"][:2000],
            "stage": last.get("stage", stage),
            "diagnostics": [a["reason"][:500] for a in node["attempts"] if "reason" in a]}


def trial_id(base, number):
    return f"{base}.H{number}"


def normalized(text):
    return " ".join(text.casefold().split())


def propose(node, proposal, prior):
    statement = text_field(proposal, "hypothesis").strip()
    test = text_field(proposal, "test").strip()
    node.update(hypothesis=statement, test=test)
    hypothesis_check(proposal, node)
    if any(normalized(statement) == normalized(n.get("hypothesis", "")) for n in prior):
        raise Stop("failed", "Repeated hypothesis. Change the proposed explanation or method.")


def reconsider(failure, number, scope):
    return (failure.retry and failure.status in ("failed", "unverifiable")
            and number < scope.cap["max_hypotheses"])


class Research:
    """Create one instance per run. Providers implement ask(role, model, context)."""

    def __init__(self, settings=None, agents=None, output=None, progress=None, *,
                 reuse=(), reuse_methods=(), regressions=(), dispute=()):
        self.cfg = config({} if settings is None else settings)
        self.web = Discovery(self.cfg.get("web", {}))
        self.attachments = Attachments()
        self.custom = agents is not None
        if self.cfg["backend"] == "plan":
            require(agents is None, "A plan budget requires the native CLI provider")
            self.agents = Plan(self.cfg)
        else:
            require(agents is not None or self.cfg["backend"] == "chat",
                    "Choose a provider or use the study command")
            self.agents = agents if agents is not None else Chat(self.cfg)
        self.study = isinstance(self.agents, Programs)
        self.owners = assign_agents(self.cfg["roles"], self.cfg["limits"]["max_agents"],
                                    Programs.roles if self.study else ())
        self.active_agents = set()
        self.briefs = {}
        self.remote = isinstance(self.agents, (Chat, Plan))
        self.ledger = Ledger(self.cfg)
        self.knowledge = Knowledge()
        self.knowledge.load(reuse, regressions, dispute, reuse_methods)
        self.alternatives = Alternatives()
        self.siblings = {}
        self.scope = Scope(self.cfg["limits"])
        self.slots = asyncio.Semaphore(self.cfg["limits"]["max_parallel"])
        self.progress, self.output = progress, Path(output) if output else None
        self.events = []
        self.monitor = Monitor(self.output, "research", self.cfg.get("trace", "full"))
        self.compiler, self.verifier = Compiler(), Verifier()
        self.started = None

    def emit(self, node, phase, message, **extra):
        event = {"seq": len(self.events) + 1, "ms": round((time.monotonic() - self.started) * 1000),
                 "node": node["id"], "phase": phase, "message": message, **extra}
        self.events.append(event)
        self.monitor.event(node, event)
        if self.output:
            with (self.output / "events.jsonl").open("a", encoding="utf-8") as f:
                f.write(encode(event) + "\n")
        if self.progress:
            self.progress(copy.deepcopy(event))

    def check_agents(self, roles):
        needed = self.active_agents.union(self.owners[role] for role in roles)
        limit = self.cfg["limits"]["max_agents"]
        if len(needed) > limit:
            raise Exhausted(f"max_agents is {limit}. This task needs {len(needed)} agents "
                            "to preserve model assignments and independent checks.")

    def companion(self, node, role):
        """An adjacent responsibility may share a reply when it needs no other input."""
        other = PAIRS.get(role)
        if not other or self.owners.get(other) != self.owners[role]:
            return None
        if other == "director" and "contract" in node["goal"]:
            return None
        if self.monitor.pending.get(node.get("id"), {}).get(other):
            return None
        return other

    def combined(self, node, role, reply):
        other = self.companion(node, role)
        if not other or other not in reply:
            return None
        part = reply[other]
        self.emit(node, "combined", f"{role} also handled {other}", agent=self.monitor.origins[node["id"]][role],
                  agent_id=self.owners[role], role=other)
        return {} if part is None else part  # A null contribution needs correction, unlike an omitted field.

    def compatible(self, node, sender, role):
        return (self.owners.get(role) == self.owners[sender]
                and not self.monitor.pending.get(node["id"], {}).get(role))

    async def ask(self, node, scope, role, **extra):
        results = []
        other = self.companion(node, role)
        if other:
            extra["also"] = other
        enabled = role in SEARCH_ROLES and self.web.provider != "off"
        if role == "hypothesizer" and not self.study:
            extra["can_answer"] = self.compatible(node, role, "builder")
        if not self.study and (role == "hypothesizer" or extra.get("phase") == "explore"):
            if self.compatible(node, role, "planner") and not node["children"]:
                capacity = self.capacity(scope, node, planning=True, before_rule=True)
                extra["can_delegate"] = capacity["affordable"] > 0
        self.monitor.prepare(node["id"], role, extra, include_tree=not self.remote)
        while True:
            if enabled:
                extra["web"] = {"provider": self.web.provider, "remaining": self.web.limit - self.web.used,
                                "results": results}
            reply, sender = await self.invoke(node, scope, role, **extra)
            if "read" in reply:
                resource = reply["read"]
                extra[resource] = self.monitor.context(node["id"]) if resource == "tree" else True
                continue
            if "search" not in reply:
                break
            require(enabled and set(reply) == {"search"}, "Unexpected search request")
            if self.web.used >= self.web.limit:
                raise Exhausted("Search allowance exhausted")
            query = reply["search"]
            number = self.web.reserve(query)
            self.monitor.message(node["id"], "search", sender, "web", query, phase="search", call=sender)
            async with self.slots:
                found = await asyncio.to_thread(self.web.fetch, query, number)
            found["query"] = query
            self.emit(node, "search", f"Search {number} returned {len(found['items'])} records",
                      provider=self.web.provider, number=number)
            self.monitor.message(node["id"], "results", "web", sender, found, phase="search", call=sender)
            results.append(found)
        if "known_solution" in reply:
            require(enabled, "Prior knowledge requires retrieved evidence")
            candidate = self.web.assess(reply.pop("known_solution"), results)
            if candidate["score"] == 2:
                verdict, reviewer = await self.invoke(node, scope, "reviewer", phase="evidence",
                                                      evidence=candidate)
                candidate["reviewer"] = reviewer
                assess_review(candidate, verdict)
            # Keep full retrieved text in the private journal. Publish only citation metadata.
            for source in candidate["references"]:
                source.pop("summary", None)
            node.setdefault("evidence", []).append(candidate)
            self.emit(node, "evidence", candidate["reason"], confidence=candidate["confidence"])
        return reply

    def ready_candidate(self, node):
        if node.get("requires_synthesis") or self.monitor.pending.get(node.get("id"), {}).get("builder"):
            return None
        return node.get("unverified_candidate")

    def quote(self, role, context):
        if not self.remote:
            return 0
        if isinstance(self.agents, Plan) and self.agents.budget.limit is not None:
            context["remaining"] = dict(context["remaining"], plan_points=99.99999999)
        body = self.agents.prepare(role, self.cfg["roles"][role], context)
        return sum(self.ledger.envelope(body))

    def closing(self, node, meta, before_rule):
        """Reserve for pending decisions. A method child can return to an existing witness."""
        ready = self.ready_candidate(node) if meta else None
        known = self.results(node) if node.get("children") else []
        if before_rule:
            if "contract" not in node["goal"]:
                yield "director", {"feedback": None}
                yield "reviewer", {"phase": "contract"}
            yield "adversary", {}
        if not ready:
            if meta and not known and "unverified_candidate" not in node:
                yield "planner", {}
            yield "builder", {"children": known, "previous": None, "attempt": 1}
        yield "reviewer", {"phase": "proof", "children": known, **(ready or {})}
        if node["level"]:
            # The method must also pass challenge and review on the original target.
            yield "adversary", {"target_check": True}
            yield "reviewer", {"phase": "contract", "target_check": True}

    def closing_tokens(self, node, scope, role, fields):
        context = {"goal": compact_goal(node["goal"]), "level": node["level"],
                   "remaining": scope.remaining(), **fields}
        if context.pop("target_check", False):
            context.update(goal=compact_goal(node["goal"]["target"]), level=node["level"] - 1)
            if self.ready_candidate(node):
                context["contract"] = node["unverified_candidate"]["answer"]
        elif "contract" in node or "contract" in node["goal"]:
            context["contract"] = node.get("contract", node["goal"].get("contract"))
            context["goal"].pop("contract", None)
        if role in SEARCH_ROLES:
            context.update({k: node[k] for k in ("hypothesis", "test") if k in node})
            if node.get("id") in self.briefs:
                context["parent"] = self.briefs[node["id"]]
            if role in ("director", "builder") and "unverified_candidate" in node:
                context["candidate"] = node["unverified_candidate"]
            other = self.companion(node, role)
            if other:
                context["also"] = other
            self.monitor.prepare(node.get("id"), role, context, include_tree=False)
            if self.web.provider != "off":
                context["web"] = {"provider": self.web.provider, "remaining": self.web.limit - self.web.used,
                                  "results": []}
        return self.quote(role, context)

    def opening_tokens(self, scope, parent, goal, why, meta):
        if not self.remote:
            return 0
        remaining = scope.remaining()
        ctx = {"goal": compact_goal(goal), "level": parent["level"] + 1 if meta else 0,
               "remaining": remaining, "number": 1, "failures": [],
               "can_answer": self.owners["hypothesizer"] == self.owners["builder"]}
        if "hypothesis" in parent:
            ctx["parent"] = self.brief(parent, why)
        if self.owners["director"] == self.owners["hypothesizer"]:
            ctx["also"] = "director"
        if self.owners["planner"] == self.owners["hypothesizer"]:
            # Include the dependency instructions whenever the child could need them.
            ctx["can_delegate"] = bool(remaining["max_depth"] and remaining["max_subdivisions"])
        if self.web.provider != "off":
            ctx["web"] = {"provider": self.web.provider, "remaining": self.web.limit - self.web.used,
                          "results": []}
        return self.quote("hypothesizer", ctx)

    def capacity(self, scope, node, meta=False, planning=False, before_rule=False):
        closing = list(self.closing(node, meta, before_rule))
        finish = len(closing)
        minimum = 7 + 2 * int(meta)
        remaining = scope.remaining()
        left = remaining["max_subagents"] - int(planning)
        affordable = max(0, (left - finish) // minimum)
        if not meta:
            affordable = min(affordable, remaining["max_subdivisions"])
        if not remaining["max_depth"] or (meta and not remaining["max_meta_depth"]):
            affordable = 0
        if len(set(self.owners.values())) > self.cfg["limits"]["max_agents"]:
            affordable = 0
        tokens = opening = 0
        if self.remote:
            tokens = sum(self.closing_tokens(node, scope, role, fields) for role, fields in closing)
            if affordable:
                why = node.get("obstacle", "") if meta else ""
                # Ordinary task text and optional data are unknown until a plan arrives.
                spec = meta_target(node["goal"], why) if meta else {"problem": "", "success": "", "data": {}}
                opening = self.opening_tokens(scope.descend(meta, {}), node, spec, why, meta)
                available = self.ledger.available(scope) - tokens
                if planning:
                    available -= self.quote("planner" if not before_rule else "hypothesizer",
                                            {"goal": compact_goal(node["goal"]), "remaining": remaining})
                affordable = min(affordable, max(0, available // opening))
                if self.ledger.blocked:
                    affordable = 0
        return {"finish": finish, "per_child": minimum, "affordable": affordable,
                "parent_tokens": tokens, "opening_tokens": opening}

    def repair(self, node, role, error, count, rejected=None):
        kind = "invalid_contract" if role == "director" else "invalid_reply"
        reason = clean(str(error)[:320])
        entry = {"role": role, "kind": kind, "reason": reason}
        node.setdefault("protocol_errors", []).append(entry)
        self.emit(node, "protocol", reason, role=role, kind=kind)
        if self.study or count >= self.cfg["limits"]["max_repairs"]:
            node["stop_kind"] = kind
            raise Stop("failed", f"{role} protocol error. {reason}", retry=False)
        detail = {"reason": reason, "attempt": count + 1}
        if rejected is not None and len(encode(rejected)) <= 12000:
            detail["previous"] = clean(rejected)
        return detail

    async def invoke(self, node, scope, role, **extra):
        while True:
            try:
                return await self.dispatch(node, scope, role, **extra)
            except BadResponse as exc:
                if self.remote and self.ledger.blocked:
                    raise Exhausted("Provider usage could not be reconciled. Further requests blocked.") from exc
                count = extra.get("repair", {}).get("attempt", 0)
                extra["repair"] = self.repair(node, role, exc, count, getattr(exc, "rejected", None))

    async def dispatch(self, node, scope, role, **extra):
        async with self.slots:
            self.check_agents([role])
            if not scope.remaining()["max_subagents"]:
                raise Exhausted("Budget exhausted for max_subagents")
            serial = 1 + self.scope.used["max_subagents"]
            agent = f"{role}-{serial}"
            model = self.cfg["roles"][role]
            owner = self.owners[role]
            goal_view = compact_goal(node["goal"]) if self.remote else node["goal"]
            context = {"goal": goal_view, "level": node["level"], "remaining": scope.remaining(), **extra}
            if role in SEARCH_ROLES and node["id"] in self.briefs:
                context["parent"] = self.briefs[node["id"]]
            if role in ("director", "builder") and "unverified_candidate" in node:
                context["candidate"] = node["unverified_candidate"]
            if role == "director" and node.get("exploration"):
                context["exploration"] = node["exploration"]
            if role == "planner":
                context["delegation"] = self.capacity(scope, node, planning=True)
            if "hypothesis" in node and extra.get("phase") != "evidence" and (
                    not self.remote or role in SEARCH_ROLES):
                context.update(hypothesis=node["hypothesis"], test=node["test"])
            if "contract" in node and extra.get("phase") != "evidence":
                if self.remote:
                    goal_view.pop("contract", None)
                context["contract"] = node["contract"]
            plan = isinstance(self.agents, Plan)
            metrics = {}
            if self.remote:
                if plan:
                    self.agents.budget.check()
                    if self.ledger.blocked or self.ledger.available(scope) <= 0:
                        raise Exhausted("Token budget unavailable for a subscription call")
                    await asyncio.to_thread(self.agents.admit, model)
                    allowance = self.agents.budget
                    if allowance.limit is not None:
                        context["remaining"]["plan_points"] = round(allowance.limit - allowance.spent(), 8)
                body = self.agents.prepare(role, model, copy.deepcopy(context))
                ticket = self.ledger.reserve(body, scope)
                metrics = dict(instruction_chars=len(body["messages"][0]["content"]),
                               context_chars=len(body["messages"][1]["content"]))
            else:
                context["agent_id"] = owner
            scope.reserve("max_subagents")
            self.active_agents.add(owner)
            if "repair" in extra:
                metrics["repair"] = extra["repair"]["attempt"]
                node["repairs"] = node.get("repairs", 0) + 1
            self.emit(node, "agent", f"{owner} · {role} · {model}", agent=agent, agent_id=owner,
                      role=role, model=model, **metrics)
            transmitted = self.agents.arguments(role, context) if self.study else context
            phase = extra.get("phase", role)
            self.monitor.request(node, agent, role, transmitted, phase)
            try:
                if self.remote:
                    envelope = {}
                    try:
                        envelope = await asyncio.to_thread(self.agents.send, body)
                    finally:
                        row = self.ledger.settle(ticket, model, agent, envelope.get("usage"))
                        row.update(agent_id=owner, task=node["id"], role=role, decision=phase, **metrics)
                        try:
                            if plan:
                                await asyncio.to_thread(self.agents.settle, row, envelope, node["id"])
                        finally:
                            label = "Subscription" if plan else "API"
                            message = label + (" usage recorded" if row["measured"] else " usage unknown")
                            self.emit(node, "usage", message, **row)
                    if self.ledger.blocked:
                        raise Exhausted("Missing, inconsistent or unexpectedly high token usage. Further requests blocked.")
                    reply = self.agents.parse(envelope)
                else:
                    reply = await asyncio.to_thread(self.agents.ask, role, model, copy.deepcopy(context))
                reply = copy.deepcopy(reply)
                self.monitor.ms = round((time.monotonic() - self.started) * 1000)
                try:
                    validate_reply(role, context, reply)
                    if "known_solution" in reply:
                        self.web.assess(reply["known_solution"], context["web"]["results"])
                    if "alternative" in reply:
                        self.alternatives.validate(reply["alternative"])
                    files = self.attachments.stage(agent, reply.get("artifacts", []))
                    self.monitor.response(node, agent, role, reply, phase)
                except (ValueError, SyntaxError, RecursionError) as exc:
                    bad = BadResponse(str(exc)[:320])
                    if isinstance(reply, dict) and isinstance(exc, Invalid) and len(encode(reply)) <= 512000:
                        self.monitor.message(node["id"], "invalid", agent, "orchestrator",
                                             reply, phase=phase, call=agent)
                        bad.rejected = reply
                    raise bad from exc
                self.attachments.commit(node, files)
                reply.pop("artifacts", None)
                if "alternative" in reply:
                    task = self.monitor.tasks[node["id"]]
                    idea = self.alternatives.offer(task, node, agent, reply.pop("alternative"))
                    if idea:
                        self.emit(node, "alternative", "Proposed another strategy", proposal=idea)
                if "assumptions" in reply:
                    assumptions = reply.pop("assumptions")
                    node.setdefault("assumptions", []).extend({"claim": s, "sender": agent} for s in assumptions)
                return reply, agent
            except Exception as exc:
                self.monitor.ms = round((time.monotonic() - self.started) * 1000)
                self.monitor.message(node["id"], "error", agent, "orchestrator",
                                     type(exc).__name__, phase=phase, call=agent)
                raise

    async def review(self, node, scope, phase, **content):
        result = await self.ask(node, scope, "reviewer", phase=phase, **content)
        reason = result["reason"]
        binding = {"obligation": obligation(node)} if phase in ("contract", "proof") else {}
        self.emit(node, "review", reason, stage=phase, accepted=result["accept"], **binding)
        return result["accept"], reason

    async def run(self, problem):
        require(self.started is None, "Create a new instance for each run")
        source = goal(copy.deepcopy(problem))
        require(not self.study or "contract" in source, "A computational study requires an input contract")
        if "contract" in source:
            method(source["contract"], 0)
        if self.output:
            self.output.mkdir(parents=True, exist_ok=False)
            (self.output / "proofs").mkdir()
        self.started = time.monotonic()
        self.monitor.start()
        root = await self.solve(source, "R", 0, self.scope, ())
        status = root["status"]
        if status == "verified" and "contract" not in source:
            status = "conditional"
        result = {"version": 4, "mode": "research", "status": status,
                  "imports": self.knowledge.imports,
                  "regressions": self.knowledge.export(),
                  "basis": "input" if "contract" in source else "proposed",
                  "usage": {"agents": len(self.active_agents),
                            **{k.removeprefix("max_"): v for k, v in self.scope.used.items()},
                            **self.ledger.summary()},
                  "settings": {k: self.cfg[k] for k in ("backend", "models", "roles", "limits", "prices", "distinct_reviewer_model")},
                  "root": root, "events": self.events}
        result["settings"]["role_agents"] = self.owners
        calls = [e for e in self.events if e["phase"] == "agent"]
        result["usage"]["repairs"] = sum("repair" in e for e in calls)
        if self.remote:
            for key in ("instruction_chars", "context_chars"):
                result["usage"][key] = sum(e[key] for e in calls)
        result["usage"]["repair_tokens"] = (sum(row["total_tokens"] for row in self.ledger.calls
                                              if row.get("repair")) if not self.ledger.uncertain else None)
        result["usage"]["reused"] = sum(e["phase"] == "reuse" for e in self.events)
        if self.web.provider != "off":
            result["usage"].update(web_searches=self.web.used, web_provider=self.web.provider)
            result["settings"]["web"] = {"provider": self.web.provider, "max_searches": self.web.limit,
                                          "trusted": self.web.trusted}
        if isinstance(self.agents, Plan):
            self.agents.summary(result["usage"])
            result["settings"]["plan_budget"] = self.cfg["plan_budget"]
        if self.custom:
            result["settings"]["backend"] = "custom"
            if not getattr(self.agents, "offline", False) and not isinstance(self.agents, Chat):
                for key in result["usage"]:
                    if (key.endswith("_tokens") and key != "max_tokens") or key in ("cost_usd", "api_calls"):
                        result["usage"][key] = None
        if self.study:
            result["settings"].update(backend="study", programs=self.agents.fingerprints)
        from .tree import findings
        result["findings"] = findings(root)
        result["usage"]["reused_methods"] = sum(m["origin"] == "reuse_method" for m in result["findings"]["methods"])
        if self.output:
            from .report import html_report
            from .tree import write_tree
            write_tree(result, self.output, self.attachments.files)
            (self.output / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            (self.output / "report.html").write_text(html_report(result), encoding="utf-8")
        self.monitor.finish(result)
        return result

    @staticmethod
    def brief(node, why):
        """Carry the immediate scientific dependency in full, without sibling transcripts."""
        return {"id": node["id"], "why": why, "hypothesis": node["hypothesis"],
                "test": node["test"]}

    @staticmethod
    def results(node):
        return [{k: c[k] for k in ("goal", "why", "contract", "answer", "explanation")}
                for c in node["children"]]

    def preserve(self, node, reply, role):
        node.pop("requires_synthesis", None)
        node["unverified_candidate"] = read_candidate(reply)
        if role != "builder":
            self.emit(node, "combined", f"{role} also handled construction",
                      agent=self.monitor.origins[node["id"]][role],
                      agent_id=self.owners[role], role="builder")
        self.emit(node, "candidate", "Candidate recorded pending verification")

    async def explore(self, node, scope, lineage, obstacle):
        """One opportunity to use new information before escalating a missing rule."""
        reply = await self.ask(node, scope, "builder", phase="explore", obstacle=obstacle,
                               children=self.results(node), previous=None, attempt=1)
        if "answer" in reply:
            self.preserve(node, reply, "builder")
        if "need" in reply:
            await self.divide(node, scope, lineage, tasks_for(reply["need"]))
            return await self.explore(node, scope, lineage, obstacle)
        if "answer" not in reply:
            node["exploration"] = {"obstacle": reply["obstacle"]}
            if "evidence" in reply:
                node["exploration"]["evidence"] = evidence_text(reply)
        return "answer" in reply or "evidence" in reply

    async def solve(self, item, name, level, scope, ancestors, parent=None, why=None, brief=None):
        prior = []
        signature = encode([item["problem"], item["success"], item["data"], level])
        while True:
            number = len(prior) + 1
            node = {"id": trial_id(name, number), "level": level, "goal": item,
                    "children": [], "attempts": [], "audits": [], "meta": None, "artifacts": []}
            if brief:
                self.briefs[node["id"]] = brief
            self.emit(node, "start", item["problem"], level=level, task=name, parent=parent, trial=number, why=why)
            retry = False
            try:
                if signature in ancestors:
                    raise Stop("unverifiable", "Detected a circular dependency", retry=False)
                # A direct answer may never need a planner, even if that role pins a different model.
                self.check_agents(r for r in self.owners if r != "planner"
                                  and (r != "director" or "contract" not in item))
                try:
                    extra = self.next_strategy(node, name) if prior else {}
                    if prior and "unverified_candidate" in prior[-1]:
                        pending = prior[-1]["unverified_candidate"]
                        if len(encode(pending)) <= 12000:
                            extra["unverified_candidate"] = pending
                    proposal = await self.ask(node, scope, "hypothesizer", number=number,
                                              failures=[feedback(n) for n in prior], **extra)
                    propose(node, proposal, prior)
                except (BadResponse, Invalid) as exc:
                    raise Stop("failed", f"Invalid proposal. {exc}") from exc
                self.emit(node, "hypothesis", node["hypothesis"], test=node["test"], number=number)
                lineage = (*ancestors, signature)
                if "answer" in proposal:
                    node["hypothesis_timing"] = "co_proposed"
                    self.preserve(node, proposal, "hypothesizer")
                decision = self.combined(node, "hypothesizer", proposal)
                if decision is not None:
                    try:
                        decision_fields(decision, level)
                    except Invalid as exc:
                        detail = self.repair(node, "director", exc, 0, decision)
                        decision = await self.ask(node, scope, "director", feedback=None, repair=detail)
                    scope.narrow(decision.get("limits", {}))
                if "need" in proposal:
                    await self.divide(node, scope, lineage, tasks_for(proposal["need"]))
                    if "contract" not in item and decision is None:
                        await self.explore(node, scope, lineage, "Use the requested results to construct a candidate.")
                await self.formalize(node, scope, lineage, decision)
                if node["origin"] != "input":
                    node["validation"] = {"kind": node["contract"]["kind"], "obligation": obligation(node),
                                          "scope": target_id(node), "status": "reviewed", **support(node)}
                    self.emit(node, "validation", "Validation method reviewed for this target")
                # Only siblings wait on each other. Ancestors cannot block a descendant.
                key = obligation(node)
                async with self.siblings.setdefault((parent, key), asyncio.Lock()):
                    cached = self.knowledge.certificates.get(key)
                    initial = self.ready_candidate(node)
                    if cached:
                        self.emit(node, "plan", "Recheck an existing witness against this contract")
                    elif self.study:
                        self.emit(node, "plan", "Single pinned study with independent programs")
                    elif "unverified_candidate" not in node and not node["children"]:
                        initial = await self.divide(node, scope, lineage)
                    await self.prove(node, scope, cached, initial)
                    node.pop("unverified_candidate", None)
                    node.update(status="verified", reason="Certificate passed verification and independent review")
                    self.knowledge.remember(node)
            except Stop as exc:
                node.update(status=exc.status, reason=str(exc))
                retry = reconsider(exc, number, scope)
            except Exhausted as exc:
                node.update(status="exhausted", reason=str(exc))
                node.setdefault("stop_kind", "budget")
            except Exception as exc:
                node.update(status="error", reason=f"{type(exc).__name__}: {str(exc)[:500]}")
            node.pop("requires_synthesis", None)
            self.briefs.pop(node["id"], None)
            node["claims"] = claims(node)
            self.emit(node, "finish", node["reason"], status=node["status"], retry=retry)
            if not retry:
                node["prior"] = prior
                return node
            prior.append(node)
            self.emit(node, "reconsider", "Return to hypothesis generation", reason=node["reason"])

    async def challenge(self, node, scope):
        """Established regressions are checked before spending on another adversary."""
        audit = {"contract": node["contract"], "probes": [], "cleared": False}
        node["audits"].append(audit)
        for case in self.knowledge.cases(node):
            defect = await self.probe(node, scope, audit, case, case["id"])
            if defect:
                return defect
        reply = await self.ask(node, scope, "adversary")
        probes = reply["probes"]
        if type(reply.get("examined")) is int and reply["examined"] >= 0:
            audit["examined"] = reply["examined"]
        for probe in probes:
            defect = await self.probe(node, scope, audit, probe)
            if defect:
                return defect
        audit["cleared"] = True
        self.emit(node, "audit", "No confirmed false positive in this round")
        return None

    async def probe(self, node, scope, audit, probe, regression=None):
        item = {"answer": probe["answer"], "reason": text_field(probe, "reason")}
        if regression:
            item["regression"] = regression
        audit["probes"].append(item)
        proof = payload(node, item["answer"])
        try:
            code = self.compiler.build(copy.deepcopy(proof))
        except (ValueError, SyntaxError, TypeError, RecursionError) as exc:
            item.update(passed=False, diagnostic=str(exc)[:300], compiled=False)
            return "Could not compile a required regression" if regression else None
        async with self.slots:
            passed, diagnostic = await asyncio.to_thread(
                self.verifier.check, proof, code, self.cfg["limits"]["verify_seconds"])
        item.update(compiled=True, passed=passed, diagnostic=diagnostic, sha256=digest(code))
        self.emit(node, "regression" if regression else "probe", diagnostic, passed=passed, case=regression)
        if not passed:
            if regression and not diagnostic.startswith(("Failed clause:", "Case ")):
                return "Regression requires a definite rejection. " + diagnostic
            return None
        if regression and regression not in self.knowledge.disputed:
            reason = item["reason"]
            item.update(legitimate=False, review=reason)
        else:
            # The reviewer sees neither the accusation nor any earlier opinion.
            legitimate, reason = await self.review(node, scope, "challenge", answer=item["answer"])
            item.update(legitimate=legitimate, review=reason)
            if legitimate:
                if regression:
                    self.knowledge.negatives.pop(regression, None)
                    self.emit(node, "overturned", reason, case=regression)
                return None
        ident = self.knowledge.record(node, item["answer"], reason)
        evidence = "False positive " + encode(item["answer"])[:1400] + " — " + reason[:500]
        self.emit(node, "counterexample", evidence, case=ident)
        return evidence

    async def formalize(self, node, scope, lineage, decision=None):
        item, level = node["goal"], node["level"]
        if "contract" in item:
            node.update(contract=item["contract"], origin="input")
            self.emit(node, "contract", "Contract pinned in input")
            defect = await self.challenge(node, scope)
            if defect:
                raise Stop("unverifiable", "Pinned contract requires correction. " + defect, retry=False)
            return
        imported = self.knowledge.methods.get(target_id(node))
        if imported and (decision is None or "obstacle" in decision):
            link, rule = imported
            decision = {"contract": copy.deepcopy(rule)}
            self.emit(node, "reuse_method", "Reconsider a reviewed method", source=link)
        else:
            imported = None
        feedback = None
        explored = bool(node.get("unverified_candidate") or node.get("exploration"))
        for round_id in range(scope.cap["max_retries"] + 1):
            if round_id or decision is None:
                decision = await self.ask(node, scope, "director", feedback=feedback)
                scope.narrow(decision.get("limits", {}))
            if "contract" not in decision and not explored:
                explored = True
                obstacle = text_field(decision, "obstacle")
                self.emit(node, "obstacle", obstacle)
                if await self.explore(node, scope, lineage, obstacle):
                    decision = await self.ask(node, scope, "director",
                                              feedback={"obstacle": obstacle, "new_evidence": True})
                    scope.narrow(decision.get("limits", {}))
            if "contract" not in decision:
                obstacle = text_field(decision, "obstacle")
                break
            node["contract"] = method(decision["contract"], level)
            obstacle = await self.challenge(node, scope)
            if not obstacle:
                approved, obstacle = await self.review(node, scope, "contract")
                if approved:
                    node["origin"] = "director"
                    if imported and round_id == 0:
                        node["origin"] = "reuse_method"
                        node["method_source"] = link
                        node.setdefault("assumptions", []).extend(link["assumptions"])
                    self.emit(node, "contract", "Proposed contract passed review")
                    return
            feedback = {"rejected": node.pop("contract"), "reason": obstacle}
            if round_id >= scope.cap["max_retries"]:
                break
        node["obstacle"] = obstacle
        self.emit(node, "obstacle", obstacle)
        try:
            nested = scope.descend(True, {})
        except Exhausted as exc:
            node["stop_kind"] = "formalization_failed"
            raise Stop("failed", f"{obstacle} · {exc}") from exc
        with self.delegation(node, scope, [nested], meta=True):
            sub = await self.solve(meta_target(item, obstacle), node["id"] + ".M", level + 1, nested,
                                   lineage, node["id"], obstacle, self.brief(node, obstacle))
        node["meta"] = sub
        if sub["status"] != "verified":
            node["stop_kind"] = sub.get("stop_kind", "formalization_failed")
            raise Stop(sub["status"], f"No contract obtained at {sub['id']}: {sub['reason']}",
                       retry=node["stop_kind"] not in ("invalid_reply", "invalid_contract"))
        node["contract"] = method(sub["answer"], level)
        node["origin"] = "meta"
        node["audits"].extend(sub.pop("target_audits"))
        self.emit(node, "contract", "Contract recovered from the meta-task")

    async def divide(self, node, scope, lineage, tasks=None):
        early = tasks is not None
        if not early:
            plan = await self.ask(node, scope, "planner")
            tasks = plan["tasks"]
            if not tasks:
                self.emit(node, "plan", "Leaf")
                return self.combined(node, "planner", plan)
        if "unverified_candidate" in node:
            node["requires_synthesis"] = True
        prepared = []
        if len(tasks) > scope.remaining()["max_subdivisions"]:
            raise Exhausted("Plan exceeds max_subdivisions")
        for task in tasks:
            require(type(task) is dict, "Invalid subtask")
            why = text_field(task, "why")
            spec = {k: v for k, v in task.items() if k not in ("why", "limits")}
            spec.setdefault("data", node["goal"]["data"])
            prepared.append((goal(spec, child=True), why, task.get("limits", {})))
        branches = [scope.descend(False, caps) for _, _, caps in prepared]
        with self.delegation(node, scope, branches, before_rule=early, tasks=prepared):
            scope.reserve("max_subdivisions", len(tasks))
            self.emit(node, "plan", f"{len(tasks)} dependencies", why=[t[1] for t in prepared])
            jobs = [self.solve(child, f"{node['id']}.{idx}", 0, child_scope, lineage, node["id"], why,
                               self.brief(node, why))
                    for idx, ((child, why, _), child_scope) in enumerate(zip(prepared, branches), 1)]
            children = await asyncio.gather(*jobs)
        node["children"] = children
        for child, (_, why, _) in zip(children, prepared):
            child["why"] = why
        for state in ("error", "exhausted", "unverifiable", "failed"):
            for child in children:
                if child["status"] == state:
                    node["stop_kind"] = child.get("stop_kind", "dependency")
                    raise Stop(state, f"Blocked by {child['id']}: {child['reason']}",
                               retry=node["stop_kind"] not in ("invalid_reply", "invalid_contract"))

    @contextmanager
    def delegation(self, node, scope, branches, meta=False, before_rule=False, tasks=None):
        capacity = self.capacity(scope, node, meta, before_rule=before_rule)
        openings = {}
        if self.remote:
            if meta:
                obstacle = node["obstacle"]
                tasks = [(meta_target(node["goal"], obstacle), obstacle, {})]
            openings = {child: self.opening_tokens(child, node, goal, why, meta)
                        for child, (goal, why, _) in zip(branches, tasks, strict=True)}
            capacity["group_opening_tokens"] = sum(openings.values())
            if capacity["parent_tokens"] + sum(openings.values()) > self.ledger.available():
                capacity["affordable"] = 0
        self.emit(node, "budget", "Delegation budget", branches=len(branches), **capacity)
        if len(branches) > capacity["affordable"]:
            raise Exhausted("Insufficient capacity for child openings and pending parent decisions")
        with scope.delegation(branches, capacity["finish"], capacity["per_child"]):
            with self.ledger.protect(capacity["parent_tokens"], openings):
                yield

    def next_strategy(self, node, task):
        idea = self.alternatives.take(task)
        if not idea:
            return {}
        node.setdefault("strategies", []).append(idea)
        self.emit(node, "strategy", "Selected a proposed alternative", proposal=idea)
        return {"strategy": idea}

    async def prove(self, node, scope, cached=None, candidate=None):
        children = self.results(node)
        previous = None
        for idx in range(1, scope.cap["max_retries"] + 2):
            attempt = {"number": idx, "accepted": False}
            try:
                if cached and idx == 1:
                    origin, answer = cached
                    attempt["reuse"] = origin
                    reply = {"answer": answer, "explanation": "Recheck this witness against the current rule."}
                elif candidate is not None and idx == 1:
                    reply = candidate
                else:
                    extra = self.next_strategy(node, self.monitor.tasks[node["id"]]) if previous else {}
                    attempt.update(extra)
                    reply = await self.ask(node, scope, "builder", children=children, previous=previous,
                                           attempt=idx, **extra)
                node["unverified_candidate"] = read_candidate(reply)
                attempt.update(node["unverified_candidate"])
                answer = attempt["answer"]
                proof = payload(node, answer)
                code = self.compiler.build(copy.deepcopy(proof))
            except (BadResponse, SyntaxError, ValueError, TypeError, RecursionError) as exc:
                node.pop("unverified_candidate", None)
                attempt.update(stage="compile", reason=str(exc)[:500])
                node["attempts"].append(attempt)
            else:
                node["attempts"].append(attempt)
                attempt.update(sha256=digest(code), file=proof_path(node["id"], idx))
                if self.output:
                    (self.output / attempt["file"]).write_bytes(code)
                self.emit(node, "compile", "Certificate compiled", attempt=idx, sha256=attempt["sha256"])
                async with self.slots:
                    valid, reason = await asyncio.to_thread(self.verifier.check, proof, code,
                                                           self.cfg["limits"]["verify_seconds"])
                attempt.update(stage="verify", reason=reason)
                self.emit(node, "verify", reason, accepted=valid, attempt=idx)
                if valid:
                    ok, reason = await self.review(node, scope, "proof", answer=answer,
                                                   explanation=attempt["explanation"], children=children)
                    # Allow the meta-task to repair an insufficient contract.
                    if ok and node["level"] > 0:
                        target = {"id": node["id"], "goal": node["goal"]["target"], "target_check": True,
                                  "artifacts": node["artifacts"],
                                  "level": node["level"] - 1, "contract": answer,
                                  "audits": node.setdefault("target_audits", [])}
                        defect = await self.challenge(target, scope)
                        if defect:
                            ok, reason = False, defect
                        else:
                            ok, reason = await self.review(target, scope, "contract")
                    attempt.update(stage="review", accepted=ok, reason=reason)
                    if ok:
                        node.update(answer=answer, explanation=attempt["explanation"])
                        if "reuse" in attempt:
                            node["reuse"] = attempt["reuse"]
                            node.setdefault("assumptions", []).extend(attempt["reuse"]["assumptions"])
                            self.emit(node, "reuse", "Certificate rechecked and independently reviewed",
                                      source=node["reuse"])
                        return
            node.pop("unverified_candidate", None)
            if "reuse" in attempt:
                self.knowledge.certificates.pop(obligation(node), None)
            previous = {k: attempt[k] for k in ("answer", "stage", "reason") if k in attempt}
            self.emit(node, "reject", attempt["reason"], stage=attempt["stage"], attempt=idx)
        raise Stop("failed", f"Attempts exhausted. {previous['reason']}")
