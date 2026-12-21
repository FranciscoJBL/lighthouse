"""A round owns spending authority. The problem graph outlives the round."""

import asyncio
from copy import deepcopy

from .chat import Chat
from .config import Exhausted
from .delivery import deliver
from .kernel import require
from .meter import Ledger
from .plans import Plan


class Round:
    def __init__(self, cfg, agents):
        self.cfg = cfg
        if agents is None:
            require(cfg["backend"] in ("plan", "chat"), "Select a provider or supply local programs")
            agents = Plan(cfg) if cfg["backend"] == "plan" else Chat(cfg)
        else:
            require(cfg["backend"] == "custom" and getattr(agents, "offline", False) is True,
                    "Custom research programs must declare offline = True. Use a native provider for metered work.")
        self.agents = agents
        self.remote = isinstance(agents, (Chat, Plan))
        self.ledger = Ledger(cfg)
        self.calls = []
        self.stop = None

    def usage(self):
        stats = self.ledger.summary()
        if isinstance(self.agents, Plan):
            self.agents.summary(stats)
        repairs = [c for c in self.calls if c["repair"]]
        stats.update(agents=len({c["agent_id"] for c in self.calls}), subagents=len(self.calls),
                     repairs=len(repairs), repair_tokens=None if self.ledger.uncertain else
                     sum(c.get("total_tokens", 0) for c in repairs))
        if self.remote:
            for field in ("instruction_chars", "context_chars"):
                stats[field] = sum(c[field] for c in self.calls)
        else:
            stats["local_calls"] = self.calls
        return stats

    async def invoke(self, role, ctx, ticket, notify, *, blobs, nodes):
        """Serialize admission and settlement on the event loop. Never discard paid output."""
        client, ledger = self.agents, self.ledger
        model = self.cfg["roles"][role]
        plan = isinstance(client, Plan)
        if self.stop:
            raise Exhausted(self.stop)
        if plan:
            client.budget.check()
            if ledger.blocked or ledger.available() <= 0:
                raise Exhausted("No remaining token allowance")
            await asyncio.to_thread(client.admit, model)
            if client.budget.limit is not None:
                ctx["plan_points"] = round(client.budget.limit - client.budget.spent(), 8)
        def fits():
            return not self.remote or sum(ledger.envelope(client.prepare(role, model, ctx))) <= ledger.available()

        deliver(ctx, blobs, nodes, self.cfg["limits"]["evidence_bytes"], fits)
        if self.remote:
            body = client.prepare(role, model, ctx)
            reservation = ledger.reserve(body)
            ticket.update(instruction_chars=len(body["messages"][0]["content"]),
                          context_chars=len(body["messages"][1]["content"]))
        self.calls.append(ticket)
        notify("request", ctx)
        if not self.remote:
            return await asyncio.to_thread(client.ask, role, model, deepcopy(ctx))
        envelope = {}
        try:
            envelope = await asyncio.to_thread(client.send, body)
        finally:
            row = ledger.settle(reservation, model, ticket["agent"], envelope.get("usage"))
            row.update(ticket)
            if plan:
                try:
                    await asyncio.to_thread(client.settle, row, envelope, ticket["task"])
                except Exhausted as exc:
                    self.stop = str(exc)
                self.stop = self.stop or client.budget.block
            if not row["measured"] or row.get("total_tokens") == 0:
                ledger.blocked = True
                self.stop = "Unreconciled or zero provider usage. Check the account before continuing."
            elif ledger.blocked or ledger.spent >= ledger.limit:
                ledger.blocked = True
                self.stop = self.stop or f"Token guard reached ({ledger.spent} / {ledger.limit})"
            ticket.update(row)
            notify("usage", row)
        return client.parse(envelope)
