"""Research a graph of problems. Only validated candidates reach a verifier."""

import asyncio
import copy
import json
from pathlib import Path
import time

from . import archive
from .artifacts import Attachments
from .chat import BadResponse
from .config import Exhausted, config, goal
from .coordination import Knowledge, fingerprint, obligation, target_id
from .decisions import binding, check_spec, dependency, parse_candidate, proof, signature, text
from .delivery import page
from .evidence import Discovery, assess_review
from .kernel import Invalid, encode, require, verify
from .observe import Monitor, clean
from .proof import Compiler, Verifier, digest, proof_path
from .rounds import Round


class RejectedContract(Invalid):
    """The candidate was retained before the proposed check failed."""


class Research:
    def __init__(self, settings=None, agents=None, output=None, progress=None, *,
                 resume=None, reuse=(), reuse_methods=(), regressions=(), dispute=()):
        self.cfg = config({} if settings is None else settings)
        self.round = Round(self.cfg, agents)
        self.out = Path(output) if output else None
        self.monitor = Monitor(self.out, "research", self.cfg.get("trace", "full"))
        self.progress, self.resume = progress, resume
        self.web = Discovery(self.cfg.get("web", {}))
        self.knowledge = Knowledge()
        self.knowledge.load(reuse, regressions, dispute, reuse_methods)
        self.nodes, self.ids, self.blobs = {}, {}, {}
        self.events, self.previous = [], []
        self.attachments = Attachments()
        self.owners = {}
        self.started = None
        self.serial = 0
        self.seen = set()

    @property
    def number(self):
        return len(self.previous) + 1

    def emit(self, n, phase, message, **details):
        self.monitor.ms = int((time.monotonic() - self.started) * 1000)
        event = dict(seq=len(self.events)+1, ms=self.monitor.ms, round=self.number, node=n["id"],
                     phase=phase, message=message, **details)
        self.events.append(event)
        if self.progress:
            self.progress(copy.deepcopy(event))

    def publish(self, n):
        update = clean(dict(id=n["id"], parent=n["parents"][0] if n["parents"] else None,
            parents=n["parents"], depth=n["depth"], kind="formalization" if n["level"] else "task",
            problem=n["goal"]["problem"], success=n["goal"]["success"], phase=n["status"],
            status=n["status"], reason=n.get("reason"), references=n["references"],
            dependencies=list(n["dependencies"]), hypotheses=n["hypotheses"], attempts=len(n["attempts"]),
            history=n["history"], files=[a["name"] for a in n["artifacts"]],
            method_source=n.get("method_source", n.get("origin")), answer=n.get("answer"), validation=n.get("contract"), evidence=n.get("literature"),
            unverified_candidate=n.get("candidate") if n["status"] != "solved" else None,
            started=n["started"], **{k: n[k] for k in ("api", "subscription", "reuse") if k in n}))
        if self.monitor.nodes.get(n["id"]) != update:
            trials = [clean(dict(h, id=f"{n['id']}.H{i}", parent=n["id"], kind="hypothesis",
                                 number=i, phase="hypothesis", depth=n["depth"], started=n["started"],
                                 status=h.get("outcome", "untested")))
                      for i, h in enumerate(n["hypotheses"], 1)]
            self.monitor.publish(update, *trials)

    def remember(self, n, phase, reason):
        n["reason"] = reason
        n["history"].append(dict(phase=phase, reason=reason, round=self.number))
        self.emit(n, phase, reason)

    def add(self, spec, parent=None):
        key = "R" if parent is None else "P" + str(len(self.nodes))
        n = dict(spec, id=key, parents=[parent["id"]] if parent else [], dependencies={},
                 depth=parent["depth"] + 1 if parent else 0, status="investigating",
                 attempts=[], history=[], references=[], artifacts=[], hypotheses=[], started=self.monitor.ms)
        self.nodes[key] = n
        self.ids[signature(n)] = key
        if "contract" in n["goal"]:
            n.update(contract=check_spec(n["goal"]["contract"], n["level"]), origin="input")
        elif target_id(n) in self.knowledge.methods:
            source, rule = self.knowledge.methods[target_id(n)]
            n.update(contract=rule, origin="import", imported_method=source)
        self.emit(n, "start", n["goal"]["problem"])
        self.publish(n)
        return n

    def attach(self, parent, requests):
        require(type(requests) is list and requests, "Expected a nonempty need list")
        prepared = []
        for request in requests:
            spec, why = dependency(parent, request)
            key = self.ids.get(signature(spec))
            # A cross-edge is legal unless the proposed dependency already reaches its requester.
            stack, seen = [key] if key else [], set()
            while stack:
                k = stack.pop()
                require(k != parent["id"], "Circular dependency. Resolve directly or choose another approach.")
                if k not in seen:
                    seen.add(k)
                    stack.extend(self.nodes[k]["dependencies"])
            prepared.append((spec, request, why))
        for spec, request, why in prepared:
            key = self.ids.get(signature(spec))
            child = self.nodes[key] if key else self.add(spec, parent)
            if parent["id"] not in child["parents"]:
                child["parents"].append(parent["id"])
            parent["dependencies"][child["id"]] = request
            self.monitor.message(parent["id"], "handoff", parent["id"], child["id"], {"why": why})
            self.publish(child)
        self.remember(parent, "need", "Requested work on unresolved dependencies")

    def resource(self, key, offset, length=None):
        require(type(key) is str and type(offset) is int and offset >= 0, "Expected ID and integer byte offset")
        if key == "tree":
            raw = encode(archive.graph(self.nodes)).encode()
        elif key in self.nodes:
            raw = encode(self.nodes[key]).encode()
        else:
            require(key in self.blobs, "Unknown reference")
            raw = self.blobs[key]
        require(offset <= len(raw), "Offset past end")
        window = self.cfg["limits"]["evidence_bytes"]
        if length is None:
            # Leave room for the preceding page during long reads.
            length = window if len(raw) <= window else max(1, window//2)
        require(type(length) is int and length > 0, "Expected a positive byte length")
        return page(key, offset, len(raw), raw[offset:offset+min(length, window)])

    def evidence_view(self, candidate):
        key = candidate["evidence"]
        return dict(candidate, evidence_id=key, evidence={"read": key, "bytes": len(self.blobs[key])})

    def context(self, n, role):
        ctx = dict(goal=n["goal"], level=n["level"], id=n["id"])
        if n["level"]:
            ctx["target"] = n["target"]
            parent = self.nodes[n["parents"][0]]
            if "candidate" in parent:
                ctx["target_candidate"] = self.evidence_view(parent["candidate"])
        if self.round.remote:
            ctx["remaining_tokens"] = max(0, self.round.ledger.available())
        if "contract" in n:
            ctx["goal"] = {k: v for k, v in n["goal"].items() if k != "contract"}
            ctx["contract"] = n["contract"]
        if "candidate" in n:
            ctx["candidate"] = self.evidence_view(n["candidate"])
        ctx["dependencies"] = [self.summary(self.nodes[key]) for key in n["dependencies"]]
        if role == "verifier":
            if n["status"] == "literature":
                ctx.update(phase="literature", evidence=n["literature"])
            else:
                ctx.update(phase="validation", validation=n["attempts"][-1]["reason"],
                           artifacts=n["artifacts"], references=n["references"])
        else:
            ctx.update(references=n["references"], recent=n["history"][-3:])
            if n["parents"]:
                ctx["requests"] = [{"parent": k, "why": self.nodes[k]["dependencies"][n["id"]]["why"]}
                                   for k in n["parents"]]
            if n["hypotheses"]:
                ctx["hypothesis"] = n["hypotheses"][-1]
            if self.web.provider != "off":
                ctx["web"] = {"remaining": self.web.limit-self.web.used, "results": n.get("searches", [])}
        if n.get("disputes"):
            ctx["disputed_negatives"] = n["disputes"]
        if n.get("reuse"):
            ctx["reuse"] = n["reuse"]
        return {**ctx, **n.get("extra", {})}

    @staticmethod
    def summary(n):
        row = dict(id=n["id"], status=n["status"], problem=n["goal"]["problem"][:500],
                   reason=n.get("reason", "")[:500], references=n["references"])
        if "answer" in n:
            row["answer"] = {"read": n["id"]}
        return row

    def store(self, n, raw):
        key = digest(raw)
        self.blobs[key] = raw
        if key not in n["references"]:
            n["references"].append(key)
        return key

    def candidate(self, n, reply):
        c, evidence = parse_candidate(reply, self.blobs)
        if n["level"]:
            try:
                check_spec(c["answer"], n["level"] - 1)
            except (ValueError, SyntaxError) as exc:
                raise Invalid(f"This dependency requires an executable contract in answer. {exc}") from exc
        c["evidence"] = self.store(n, encode(evidence).encode())
        for ref in c["refs"]:
            self.store(n, self.blobs[ref])
        n["candidate"] = c
        self.remember(n, "candidate", "Candidate retained for validation")

    def set_method(self, n, rule, origin="proposed"):
        if "contract" in n["goal"]:
            require(rule == n["goal"]["contract"], "Pinned contract cannot change")
            return
        if "contract" in n and rule == n["contract"]:
            return
        n.update(contract=check_spec(rule, n["level"]), origin=origin)
        if origin != "dependency":
            n.pop("method_source", None)

    def prepare(self, n):
        """Continue locally before requesting any more work."""
        if n["status"] != "investigating" or n.get("extra"):
            return
        if "contract" not in n:
            for key in n["dependencies"]:
                child = self.nodes[key]
                if child["level"] == n["level"]+1 and child["status"] == "solved" and not n.get("method_failed"):
                    self.set_method(n, child["answer"], "dependency")
                    n["method_source"] = key
                    break
        if "contract" not in n:
            return
        if "candidate" not in n and not n["attempts"]:
            reused = self.knowledge.certificates.get(obligation(n))
            if reused:
                link, value = reused
                n.setdefault("author", "researcher-1")
                n["reuse"] = link
                evidence = self.knowledge.imported_evidence.get(obligation(n))
                if evidence:
                    n["candidate"], blobs = evidence
                    for raw in blobs.values():
                        self.store(n, raw)
                else:
                    self.candidate(n, dict(answer=value, evidence=link, assumptions=link["assumptions"]))
        if "candidate" not in n or n.get("needs_revision"):
            return
        self.validate(n)

    def validate(self, n):
        n["disputes"] = []
        for case in self.knowledge.cases(n):
            probe = dict(n["candidate"], answer=case["answer"])
            payload = proof(n, probe, self.blobs)
            ok, reason = Verifier().check(payload, Compiler().build(payload))
            if ok and case["id"] not in self.knowledge.disputed:
                raise Invalid("Method accepts a recorded counterexample. " + case["reason"])
            if ok:
                n["disputes"].append(case)
            if not ok:
                require(reason.startswith(("Failed clause:", "Case ")), "Inconclusive regression")
        payload = proof(n, n["candidate"], self.blobs)
        code = Compiler().build(payload)
        ok, reason = Verifier().check(payload, code, self.cfg["limits"]["verify_seconds"])
        path = proof_path(n["id"], len(n["attempts"])+1)
        if self.out:
            (self.out / path).write_bytes(code)
        self.emit(n, "compile", "Compiled certificate", file=path, sha256=digest(code))
        a = dict(by=n["author"], passed=ok, reason=reason, sha256=digest(code), file=path,
                 contract=n["contract"], candidate=n["candidate"],
                 dependencies=sorted(k for k in n["dependencies"] if self.nodes[k]["status"] == "solved"))
        n["attempts"].append(a)
        self.remember(n, "validate", reason)
        if ok:
            n["status"] = "verifying"
        else:
            n["needs_revision"] = True

    def review(self, n, reply):
        require(type(reply.get("accept")) is bool, "Expected boolean accept")
        reason = text(reply.get("reason"), "reason")
        require(not (reply["accept"] and (reply.get("invalid_method") is True or "counterexample" in reply)),
                "Reject a method you identify as invalid or give a counterexample for")
        if n["status"] == "literature":
            record = n["literature"]
            assess_review(record, reply)
            n["status"] = "known" if record["confidence"] == "high" else "investigating"
            self.remember(n, "literature", record["reason"])
            return
        a = n["attempts"][-1]
        require(a["passed"] and "review" not in a, "Review requires an unreviewed passing validation")
        if reply["accept"] and n.get("disputes"):
            require(reply.get("resolve") == [c["id"] for c in n["disputes"]],
                    "Explicitly resolve the disputed negatives by ID in resolve, or reject the method")
        if not reply["accept"] and "counterexample" in reply:
            example = dict(n["candidate"], answer=reply["counterexample"])
            payload = proof(n, example, self.blobs)
            ok, _ = Verifier().check(payload, Compiler().build(payload))
            require(ok, "Provide an actual false positive or omit counterexample")
        a["review"] = dict(accept=reply["accept"], reason=reason, binding=binding(n, a), by="verifier",
                           resolved=reply.get("resolve", []))
        self.remember(n, "review", reason)
        if reply["accept"]:
            n.update(status="solved", answer=a["candidate"]["answer"])
            for item in n["hypotheses"]:
                if "check" in item:
                    prediction = verify(dict(level=0, contract=item["check"], data=n["goal"]["data"], answer=n["answer"]))
                    item["outcome"] = ("test_passed" if prediction["accepted"] else "test_failed"
                                       if prediction["reason"].startswith("Failed clause:") else "inconclusive")
        else:
            n.update(status="investigating", needs_revision=True)
            if "counterexample" in reply:
                self.knowledge.record(n, reply["counterexample"], reason)
            if n.get("origin") == "dependency":
                n["method_failed"] = True
            if n.get("origin") != "input" and reply.get("invalid_method") is True:
                rejected = encode({"contract": n.pop("contract")}).encode()
                n["extra"] = {"rejected_id": self.store(n, rejected)}
                n.pop("origin")
                n.pop("method_source", None)

    async def process(self, n, role, reply, call, ctx):
        require(type(reply) is dict and len(encode(reply)) <= 512000,
                "Return one JSON object up to 512000 encoded bytes. Use references for large evidence.")
        if "read" in reply:
            require(set(reply) <= {"read", "offset", "length", "note"}, "Request a resource by itself")
            key = reply["read"]
            extra = {k: ctx[k] for k in ("note", "formats", "repair") if k in ctx}
            if key == "formats":
                extra["formats"] = True
                for field in ("resource", "previous_resources"):
                    if field in ctx:
                        extra[field] = ctx[field]
            else:
                extra["resource"] = self.resource(key, reply.get("offset", 0), reply.get("length"))
                if "resource" in ctx:
                    extra["previous_resources"] = [ctx["resource"], *ctx.get("previous_resources", [])]
            if "note" in reply:
                extra["note"] = text(reply["note"], "note")
            n["extra"] = extra
            return
        if role == "verifier":
            self.review(n, reply)
            return
        if "search" in reply:
            query = text(reply["search"], "search")
            number = self.web.reserve(query)
            self.monitor.message(n["id"], "search", call, "web", query)
            data = await asyncio.to_thread(self.web.fetch, query, number)
            self.monitor.message(n["id"], "results", "web", call, data)
            n.setdefault("searches", []).append(data)
            return
        if "known_solution" in reply:
            require(self.web.provider != "off", "Enable retrieval to establish a known result")
            record = self.web.assess(reply["known_solution"], n.get("searches", []))
            require(record["score"] == 2, record["reason"])
            n.update(status="literature", literature=record)
            return
        if "artifacts" in reply:
            batch = self.attachments.stage(call, reply["artifacts"])
            self.attachments.commit(n, batch)
            for data in batch[0].values():
                self.store(n, data)
        if "hypothesis" in reply:
            proposal = {"hypothesis": text(reply["hypothesis"], "hypothesis")}
            if "test" in reply:
                proposal["test"] = text(reply["test"], "test")
            if "check" in reply:
                proposal["check"] = check_spec(dict(kind="python", format="Prediction", predicate=reply["check"]), 0)
            proposal["timing"] = "exploratory" if "answer" in reply or "candidate" in n else "prior"
            if not n["hypotheses"] or n["hypotheses"][-1] != proposal:
                n["hypotheses"].append(proposal)
        if "dead_end" in reply or reply.get("status") == "dead_end":
            reason = text(reply.get("dead_end", reply.get("reason")), "dead_end")
            n["status"] = "dead_end"
            self.remember(n, "dead_end", reason)
            return
        if "evidence" in reply and "answer" not in reply and "candidate" in n:
            prior = n["candidate"]
            reply = {**{k: prior[k] for k in ("answer", "refs", "assumptions")}, **reply}
        if "answer" in reply:
            self.candidate(n, reply)
            n.pop("reuse", None)
        if "contract" in reply:
            try:
                self.set_method(n, reply["contract"])
            except (Invalid, SyntaxError, RecursionError) as exc:
                raise RejectedContract(str(exc)) from exc
        if "need" in reply:
            self.attach(n, reply["need"])
            if any(e.get("purpose") != "validation" for e in reply["need"]):
                n["needs_revision"] = True
            elif "contract" not in n:
                # A newly reviewed method can check the existing witness directly.
                n.pop("needs_revision", None)
            return
        if "answer" in reply or "contract" in reply:
            n.pop("needs_revision", None)
        else:
            require("hypothesis" in reply or "artifacts" in reply,
                    "Expected an answer, contract, dependency, evidence artifact or dead_end")
        if "candidate" in n and "contract" not in n:
            self.remember(n, "method", "Supply a check for the retained candidate or request validation as a dependency")

    def correction(self, n, error, decision=None):
        hints = {
            "String too long": "Witness strings allow 16384 characters each. Use a compact witness and refs for files.",
            "Certificate too large": "The certificate payload allows 512000 encoded bytes. Reduce the witness.",
            "Contract too large": "Contracts allow 160000 encoded bytes.",
            "Missing or oversized predicate": "Supply a predicate between 1 and 8192 characters.",
        }
        reason = clean(hints.get(str(error), str(error)))[:500]
        n["extra"] = {"repair": reason}
        if type(decision) is dict:
            if isinstance(error, RejectedContract):
                decision = {k: decision[k] for k in ("contract", "need") if k in decision}
            try:
                raw = encode(decision).encode()
            except (ValueError, RecursionError):
                raw = b""
            if raw and len(raw) <= 512000:
                n["extra"]["rejected_id"] = self.store(n, raw)
        self.remember(n, "repair", reason)

    async def turn(self, n, owner):
        role = "verifier" if owner == "verifier" else "researcher"
        self.serial += 1
        call = f"{role}-{self.serial}"
        ctx = self.context(n, role)
        ticket = dict(agent=call, agent_id=owner, role=role, task=n["id"], decision=n["status"],
                      repair="repair" in ctx)

        def notify(kind, value):
            if kind == "request":
                self.monitor.owners[call] = owner
                self.monitor.message(n["id"], kind, "orchestrator", call, value, call=call)
                self.emit(n, "agent", f"{owner} · {call}", **ticket)
            else:
                field = "subscription" if "provider" in value else "api"
                n.setdefault(field, []).append(value)
                self.emit(n, "usage", "Provider usage", **value)

        reply = None
        try:
            reply = await self.round.invoke(role, ctx, ticket, notify, blobs=self.blobs, nodes=self.nodes)
            self.monitor.message(n["id"], "reply", call, "orchestrator", reply, call=call)
            if role == "researcher":
                n["author"] = owner
            pending = n.pop("extra", {})
            # Unmetered deterministic programs cannot be allowed to spin on unchanged work.
            if not self.round.remote:
                state = fingerprint([n["id"], role, reply, ctx.get("candidate"), ctx.get("dependencies"),
                                     ctx.get("contract"), ctx.get("references"), ctx.get("resource"),
                                     ctx.get("formats"), ctx.get("note"), ctx.get("previous_resources")])
                if state in self.seen:
                    raise Exhausted("Local program repeated the same decision without progress")
                self.seen.add(state)
            await self.process(n, role, reply, call, ctx)
            if "read" in reply and "rejected_id" in pending:
                n["extra"]["rejected_id"] = pending["rejected_id"]
        except Exhausted as exc:
            self.round.stop = str(exc)
        except (BadResponse, SyntaxError, RecursionError, ValueError) as exc:
            if not self.round.remote and ctx.get("repair") == clean(str(exc))[:500]:
                self.round.stop = "Local program repeated an invalid response"
            self.correction(n, exc, reply)
        except (RuntimeError, OSError, KeyError, IndexError, TypeError) as exc:
            self.round.stop = f"Provider error. {str(exc)[:300]}"
        self.publish(n)

    def restore(self, source):
        path = Path(self.resume)
        old = json.loads((path / "report.json").read_text(encoding="utf-8"))
        require(old["version"] == 5 and old["status"] in ("paused", "dead_end")
                and encode(old["root"]["goal"]) == encode(source), "Resume needs the same unfinished problem")
        self.blobs, proofs = archive.inspect(old, path)
        self.nodes = old["problems"]
        self.serial = old["serial"]
        self.knowledge.imports.extend(old.get("imports", []))
        self.previous = [*old["previous"], {"digest": old["digest"], "usage": old["usage"],
                                             "status": old["status"], "settings": old["settings"]}]
        for case in old["regressions"]:
            self.knowledge.negatives.setdefault(case["id"], case)
        for key, n in sorted(self.nodes.items(), key=lambda kv: kv[1]["depth"]):
            self.ids[signature(n)] = key
            if n["status"] == "paused":
                n["status"] = n.pop("next")
            elif n["status"] == "dead_end" and key == "R":
                n.update(status="investigating", needs_revision=True)
            if key == "R":
                self.remember(n, "resume", "New round authorized. Previous findings retained.")
            self.attachments.total += sum(a["size"] for a in n["artifacts"])
            self.publish(n)
        if self.out:
            for name in proofs:
                (self.out / name).write_bytes((path / name).read_bytes())

    async def run(self, problem):
        require(self.started is None, "Create a fresh Research instance for each round")
        source = goal(copy.deepcopy(problem))
        if "contract" in source:
            check_spec(source["contract"], 0)
        if self.out:
            self.out.mkdir(parents=True, exist_ok=False)
            for name in ("proofs", "tasks", "knowledge"):
                (self.out / name).mkdir()
        self.started = time.monotonic()
        self.monitor.start()
        if self.resume:
            self.restore(source)
        else:
            self.add(dict(goal=source, level=0))
        root = self.nodes["R"]
        limits = self.cfg["limits"]
        if limits["max_agents"] < 2:
            self.round.stop = "Two independent agents are required"
        # A worklist keeps graph depth independent of the Python call stack.
        while root["status"] not in archive.TERMINAL:
            ready = []
            for n in list(self.nodes.values()):
                if n["status"] in archive.TERMINAL:
                    continue
                if any(self.nodes[k]["status"] not in archive.TERMINAL for k in n["dependencies"]):
                    continue
                try:
                    self.prepare(n)
                except (Invalid, SyntaxError, TypeError, RecursionError, ValueError) as exc:
                    self.correction(n, exc)
                self.publish(n)
                ready.append(n)
            if self.round.stop:
                for n in self.nodes.values():
                    if n["status"] not in archive.TERMINAL:
                        n.update(next=n["status"], status="paused")
                        self.remember(n, "pause", self.round.stop)
                        self.publish(n)
                break
            require(ready, "No reachable problem")
            pool = set(range(1, limits["max_agents"]))
            jobs, reviewing = [], False
            for n in sorted(ready, key=lambda x: x["status"] == "investigating"):
                if n["status"] in ("verifying", "literature"):
                    if reviewing:
                        continue
                    owner, reviewing = "verifier", True
                else:
                    if not pool:
                        break
                    slot = self.owners.get(n["id"])
                    if slot is None:
                        slot = self.owners[n["id"]] = min(pool)
                    if slot not in pool:
                        continue
                    pool.remove(slot)
                    owner = f"researcher-{slot}"
                jobs.append(self.turn(n, owner))
                if len(jobs) >= limits["max_parallel"]:
                    break
            await asyncio.gather(*jobs)
        usage = self.round.usage()
        usage.update(subdivisions=len(self.nodes)-1, web_searches=self.web.used, web_provider=self.web.provider,
                     reused=sum("reuse" in n for n in self.nodes.values()),
                     reused_methods=sum("imported_method" in n for n in self.nodes.values()))
        public = {k: self.cfg[k] for k in ("backend", "models", "roles", "limits", "prices",
                  "distinct_reviewer_model", "plan_budget") if k in self.cfg}
        if "web" in self.cfg:
            public["web"] = self.cfg["web"]
        if hasattr(self.round.agents, "fingerprints"):
            public.update(backend="study", programs=self.round.agents.fingerprints)
        result = dict(version=5, mode="research", round=self.number, previous=self.previous, serial=self.serial,
                      root=root, problems=self.nodes, knowledge=sorted(self.blobs), status=root["status"],
                      usage=usage, settings=public, events=self.events, findings=archive.index(self.nodes),
                      imports=self.knowledge.imports, regressions=list(self.knowledge.negatives.values()))
        result["digest"] = fingerprint(result)
        if self.out:
            archive.write(result, self.out, self.blobs)
        self.monitor.finish(result)
        return result
