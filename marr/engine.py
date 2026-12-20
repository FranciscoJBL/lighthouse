"""Recursive orchestration with run-wide agents and isolated decisions."""

import asyncio
from contextlib import contextmanager
import copy
import json
import time
from pathlib import Path

from .artifacts import Attachments
from .chat import BadResponse, Chat
from .config import PAIRS, Exhausted, Scope, assign_agents, config, goal
from .coordination import Alternatives, Knowledge, claims, hypothesis_check, obligation
from .study import Programs
from .kernel import Invalid, contract, encode, require
from .meter import Ledger
from .plans import Plan
from .observe import Monitor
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


def text_field(obj, key):
    value = obj.get(key)
    require(type(value) is str and 0 < len(value.strip()) <= 12000, f"Missing or oversized {key}")
    return value


def payload(node, answer):
    return {"level": node["level"], "data": node["goal"]["data"],
            "contract": node["contract"], "answer": answer}


def feedback(node):
    """Give the next proposal a compact account of every earlier outcome on this goal."""
    last = node["attempts"][-1] if node["attempts"] else {}
    stage = "dependencies" if node["children"] else "formalization"
    if not node.get("audits") and not node.get("obstacle"):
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
    if not statement or not test:
        raise Stop("failed", "A hypothesis needs a statement and a test")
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
                 reuse=(), regressions=(), dispute=()):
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
        self.ledger = Ledger(self.cfg)
        self.knowledge = Knowledge()
        self.knowledge.load(reuse, regressions, dispute)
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
        if self.monitor.pending.get(node["id"], {}).get(other):
            return None
        return other

    def combined(self, node, role, reply):
        other = self.companion(node, role)
        if not other or other not in reply:
            return None
        part = reply[other]
        require(type(part) is dict, f"Invalid combined {other} response")
        self.emit(node, "combined", f"{role} also handled {other}", agent=self.monitor.origins[node["id"]][role],
                  agent_id=self.owners[role], role=other)
        return part

    async def ask(self, node, scope, role, **extra):
        results = []
        other = self.companion(node, role)
        if other:
            extra["also"] = other
        enabled = role in SEARCH_ROLES and self.web.provider != "off"
        self.monitor.prepare(node["id"], role, extra)
        while True:
            if enabled:
                extra["web"] = {"provider": self.web.provider, "remaining": self.web.limit - self.web.used,
                                "results": results}
            reply, sender = await self.invoke(node, scope, role, **extra)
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

    def capacity(self, scope, node, meta=False, planning=False):
        # Protect all separate calls. Optional combined replies can release spare capacity.
        closing = ["builder", "reviewer"]
        if node["level"]:
            closing.extend(["adversary", "reviewer"])
        if meta:
            closing.append("planner")
        finish = len(closing)
        minimum = 7 + 2 * int(meta)
        remaining = scope.remaining()
        left = remaining["max_subagents"] - int(planning)
        affordable = max(0, (left - finish) // minimum)
        if not meta:
            affordable = min(affordable, remaining["max_subdivisions"])
        if not remaining["max_depth"] or (meta and not remaining["max_meta_depth"]):
            affordable = 0
        # Unlike a pinned root, all children need a director.
        if len(set(self.owners.values())) > self.cfg["limits"]["max_agents"]:
            affordable = 0
        # Reserve only known parent envelopes. Unknown future answers and
        # dependencies still pass through the ordinary per-request admission gate.
        tokens = 0
        if isinstance(self.agents, (Chat, Plan)):
            known = {k: node[k] for k in ("goal", "level", "hypothesis", "test", "contract") if k in node}
            for role in closing:
                other = self.companion(node, role)
                context = dict(known, also=other) if other else known
                body = self.agents.prepare(role, self.cfg["roles"][role], context)
                tokens += sum(self.ledger.envelope(body))
            if tokens >= self.ledger.available():
                affordable = 0
        return {"finish": finish, "per_child": minimum, "affordable": affordable, "parent_tokens": tokens}

    async def invoke(self, node, scope, role, **extra):
        async with self.slots:
            self.check_agents([role])
            if not scope.remaining()["max_subagents"]:
                raise Exhausted("Budget exhausted for max_subagents")
            serial = 1 + self.scope.used["max_subagents"]
            agent = f"{role}-{serial}"
            model = self.cfg["roles"][role]
            owner = self.owners[role]
            context = {"goal": node["goal"], "level": node["level"], "remaining": scope.remaining(), **extra}
            if role == "planner":
                context["delegation"] = self.capacity(scope, node, planning=True)
            if "hypothesis" in node and extra.get("phase") != "evidence":
                context.update(hypothesis=node["hypothesis"], test=node["test"])
            if "contract" in node and extra.get("phase") != "evidence":
                context["contract"] = node["contract"]
            plan = isinstance(self.agents, Plan)
            remote = isinstance(self.agents, (Chat, Plan))
            if remote:
                if plan:
                    self.agents.budget.check()
                    if self.ledger.blocked or self.ledger.available() <= 0:
                        raise Exhausted("Token budget unavailable for a subscription call")
                    await asyncio.to_thread(self.agents.admit, model)
                    allowance = self.agents.budget
                    if allowance.limit is not None:
                        context["remaining"]["plan_points"] = round(allowance.limit - allowance.spent(), 8)
                body = self.agents.prepare(role, model, copy.deepcopy(context))
                ticket = self.ledger.reserve(body)
            else:
                context["agent_id"] = owner
            scope.reserve("max_subagents")
            self.active_agents.add(owner)
            self.emit(node, "agent", f"{owner} · {role} · {model}", agent=agent, agent_id=owner,
                      role=role, model=model)
            transmitted = self.agents.arguments(role, context) if self.study else context
            phase = extra.get("phase", role)
            self.monitor.request(node, agent, role, transmitted, phase)
            try:
                if remote:
                    envelope = {}
                    try:
                        envelope = await asyncio.to_thread(self.agents.send, body)
                    finally:
                        row = self.ledger.settle(ticket, model, agent, envelope.get("usage"))
                        row["agent_id"] = owner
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
                require(type(reply) is dict and len(encode(reply)) <= 512000, f"Invalid response from {role}")
                reply = copy.deepcopy(reply)
                require("search" not in reply or set(reply) == {"search"}, "A search must be sent alone")
                self.monitor.ms = round((time.monotonic() - self.started) * 1000)
                self.monitor.response(node, agent, role, reply, phase)
                if "alternative" in reply:
                    task = self.monitor.tasks[node["id"]]
                    idea = self.alternatives.offer(task, node, agent, reply.pop("alternative"))
                    if idea:
                        self.emit(node, "alternative", "Proposed another strategy", proposal=idea)
                if "assumptions" in reply:
                    assumptions = reply.pop("assumptions")
                    require(type(assumptions) is list and len(assumptions) <= 8 and all(
                        type(s) is str and 0 < len(s.strip()) <= 1024 for s in assumptions), "Invalid assumptions")
                    node.setdefault("assumptions", []).extend({"claim": s, "sender": agent} for s in assumptions)
                self.attachments.capture(node, agent, reply.pop("artifacts", []))
                return reply, agent
            except Exception as exc:
                self.monitor.ms = round((time.monotonic() - self.started) * 1000)
                self.monitor.message(node["id"], "error", agent, "orchestrator",
                                     type(exc).__name__, phase=phase, call=agent)
                raise

    async def review(self, node, scope, phase, **content):
        result = await self.ask(node, scope, "reviewer", phase=phase, **content)
        require(type(result.get("accept")) is bool, "Reviewer must return a boolean")
        reason = text_field(result, "reason")
        self.emit(node, "review", reason, stage=phase, accepted=result["accept"])
        return result["accept"], reason

    async def run(self, problem):
        require(self.started is None, "Create a new instance for each run")
        source = goal(copy.deepcopy(problem))
        require(not self.study or "contract" in source, "A computational study requires an input contract")
        if "contract" in source:
            contract(source["contract"], 0)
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
                result["usage"].update(input_tokens=None, cached_tokens=None, output_tokens=None,
                                       total_tokens=None, cost_usd=None, api_calls=None)
        if self.study:
            result["settings"].update(backend="study", programs=self.agents.fingerprints)
        if self.output:
            from .report import html_report
            from .tree import write_tree
            write_tree(result, self.output, self.attachments.files)
            (self.output / "report.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            (self.output / "report.html").write_text(html_report(result), encoding="utf-8")
        self.monitor.finish(result)
        return result

    async def solve(self, item, name, level, scope, ancestors, parent=None, why=None):
        prior = []
        signature = encode([item["problem"], item["success"], item["data"], level])
        while True:
            number = len(prior) + 1
            node = {"id": trial_id(name, number), "level": level, "goal": item,
                    "children": [], "attempts": [], "audits": [], "meta": None, "artifacts": []}
            self.emit(node, "start", item["problem"], level=level, task=name, parent=parent, trial=number, why=why)
            retry = False
            try:
                if signature in ancestors:
                    raise Stop("unverifiable", "Detected a circular dependency", retry=False)
                self.check_agents(r for r in self.owners if r != "director" or "contract" not in item)
                try:
                    extra = self.next_strategy(node, name) if prior else {}
                    proposal = await self.ask(node, scope, "hypothesizer", number=number,
                                              failures=[feedback(n) for n in prior], **extra)
                    propose(node, proposal, prior)
                except (BadResponse, Invalid) as exc:
                    raise Stop("failed", f"Invalid proposal. {exc}") from exc
                self.emit(node, "hypothesis", node["hypothesis"], test=node["test"], number=number)
                lineage = (*ancestors, signature)
                decision = self.combined(node, "hypothesizer", proposal)
                await self.formalize(node, scope, lineage, decision)
                # Only siblings wait on each other. Ancestors cannot block a descendant.
                key = obligation(node)
                async with self.siblings.setdefault((parent, key), asyncio.Lock()):
                    cached = self.knowledge.certificates.get(key)
                    candidate = None
                    if cached:
                        self.emit(node, "plan", "Recheck an existing witness against this contract")
                    elif self.study:
                        self.emit(node, "plan", "Single pinned study with independent programs")
                    else:
                        candidate = await self.divide(node, scope, lineage)
                    await self.prove(node, scope, cached, candidate)
                    node.update(status="verified", reason="Certificate passed verification and independent review")
                    self.knowledge.remember(node)
            except Stop as exc:
                node.update(status=exc.status, reason=str(exc))
                retry = reconsider(exc, number, scope)
            except Exhausted as exc:
                node.update(status="exhausted", reason=str(exc))
            except Exception as exc:
                node.update(status="error", reason=f"{type(exc).__name__}: {str(exc)[:500]}")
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
        probes = reply.get("probes")
        require(type(probes) is list and len(probes) <= 3, "Expected up to three adversarial probes")
        if type(reply.get("examined")) is int and reply["examined"] >= 0:
            audit["examined"] = reply["examined"]
        for probe in probes:
            require(type(probe) is dict and "answer" in probe, "Missing probe answer")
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
        feedback = None
        for round_id in range(scope.cap["max_retries"] + 1):
            if round_id or decision is None:
                decision = await self.ask(node, scope, "director", feedback=feedback)
            scope.narrow(decision.get("limits", {}))
            if "contract" not in decision:
                obstacle = text_field(decision, "obstacle")
                break
            try:
                node["contract"] = contract(decision["contract"], level)
            except (SyntaxError, ValueError, RecursionError) as exc:
                obstacle = f"Invalid contract: {str(exc)[:300]}"
                break
            obstacle = await self.challenge(node, scope)
            if not obstacle:
                approved, obstacle = await self.review(node, scope, "contract")
                if approved:
                    node["origin"] = "director"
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
            raise Stop("unverifiable", f"{obstacle} · {exc}") from exc
        with self.delegation(node, scope, [nested], meta=True):
            sub = await self.solve(meta_target(item, obstacle), node["id"] + ".M", level + 1, nested,
                                   lineage, node["id"], obstacle)
        node["meta"] = sub
        if sub["status"] != "verified":
            state = sub["status"] if sub["status"] in ("error", "exhausted") else "unverifiable"
            raise Stop(state, f"No contract obtained at {sub['id']}: {sub['reason']}")
        node["contract"] = contract(sub["answer"], level)
        node["origin"] = "meta"
        node["audits"].extend(sub.pop("target_audits"))
        self.emit(node, "contract", "Contract recovered from the meta-task")

    async def divide(self, node, scope, lineage):
        plan = await self.ask(node, scope, "planner")
        tasks = plan.get("tasks")
        require(type(tasks) is list, "Plan must include tasks")
        if not tasks:
            self.emit(node, "plan", "Leaf")
            return self.combined(node, "planner", plan)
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
        with self.delegation(node, scope, branches):
            scope.reserve("max_subdivisions", len(tasks))
            self.emit(node, "plan", f"{len(tasks)} dependencies", why=[t[1] for t in prepared])
            jobs = [self.solve(child, f"{node['id']}.{idx}", 0, child_scope, lineage, node["id"], why)
                    for idx, ((child, why, _), child_scope) in enumerate(zip(prepared, branches), 1)]
            children = await asyncio.gather(*jobs)
        node["children"] = children
        for child, (_, why, _) in zip(children, prepared):
            child["why"] = why
        for state in ("error", "exhausted", "unverifiable", "failed"):
            for child in children:
                if child["status"] == state:
                    raise Stop(state, f"Blocked by {child['id']}: {child['reason']}")

    @contextmanager
    def delegation(self, node, scope, branches, meta=False):
        capacity = self.capacity(scope, node, meta)
        self.emit(node, "budget", "Delegation budget", branches=len(branches), **capacity)
        with scope.delegation(branches, capacity["finish"], capacity["per_child"]):
            with self.ledger.protect(capacity["parent_tokens"]):
                yield

    def next_strategy(self, node, task):
        idea = self.alternatives.take(task)
        if not idea:
            return {}
        node.setdefault("strategies", []).append(idea)
        self.emit(node, "strategy", "Selected a proposed alternative", proposal=idea)
        return {"strategy": idea}

    async def prove(self, node, scope, cached=None, candidate=None):
        children = [{k: c[k] for k in ("goal", "why", "contract", "answer", "explanation")}
                    for c in node["children"]]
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
                require("answer" in reply, "Builder omitted answer")
                answer = reply["answer"]
                attempt["answer"] = answer
                attempt["explanation"] = text_field(reply, "explanation")
                proof = payload(node, answer)
                code = self.compiler.build(copy.deepcopy(proof))
            except (BadResponse, SyntaxError, ValueError, TypeError, RecursionError) as exc:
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
                            self.emit(node, "reuse", "Certificate rechecked and independently reviewed",
                                      source=node["reuse"])
                        return
            if "reuse" in attempt:
                self.knowledge.certificates.pop(obligation(node), None)
            previous = {k: attempt[k] for k in ("answer", "stage", "reason") if k in attempt}
            self.emit(node, "reject", attempt["reason"], stage=attempt["stage"], attempt=idx)
        raise Stop("failed", f"Attempts exhausted. {previous['reason']}")
