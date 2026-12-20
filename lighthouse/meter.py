"""Per-run usage ledger. Reserve and settle on the event loop, outside worker threads."""

from contextlib import contextmanager
from decimal import Decimal

from .config import Exhausted


def currency(amount):
    return format(amount.quantize(Decimal("0.000000000001")), "f") if amount else "0.00"


class Ledger:
    def __init__(self, cfg):
        self.limit = cfg["limits"]["max_tokens"]
        self.plan = cfg["backend"] == "plan"
        self.prices = cfg["prices"]
        self.held = self.reserved = self.spent = self.uncertain = 0
        self.blocked = False
        self.calls = []

    @staticmethod
    def envelope(body):
        # Admission bound for byte-level tokenizers with a bounded message envelope.
        from .kernel import encode
        prompt = len(encode(body).encode("utf-8")) + 256
        output = body["max_completion_tokens"]
        return prompt, output

    def available(self):
        return self.limit - self.spent - self.reserved - self.held

    @contextmanager
    def protect(self, amount):
        if amount > self.available():
            raise Exhausted("Token allowance cannot cover the parent's closing calls")
        self.held += amount
        try:
            yield
        finally:
            self.held -= amount

    def reserve(self, body):
        prompt, output = self.envelope(body)
        amount = prompt + output
        if self.blocked or amount > self.available():
            raise Exhausted("Token budget cannot cover another request")
        self.reserved += amount
        return prompt, output

    def settle(self, ticket, model, agent, usage):
        prompt_bound, output_bound = ticket
        self.reserved -= sum(ticket)
        row = {"agent": agent, "model": model, "reserved": sum(ticket)}
        self.calls.append(row)
        try:
            x, y = usage["prompt_tokens"], usage["completion_tokens"]
            cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
            total = usage.get("total_tokens", x + y)
            if not (all(type(n) is int and n >= 0 for n in (x, y, cached, total))
                    and cached <= x and x + y == total):
                raise ValueError
        except (AttributeError, KeyError, ValueError, TypeError):
            self.blocked = True
            self.uncertain += sum(ticket)
            row.update(measured=False, cost_usd=None)
            return row
        self.spent += total
        # CLI wrappers add their own prompts and do not expose a hard output ceiling.
        exceeded = self.spent > self.limit if self.plan else (x > prompt_bound or y > output_bound)
        if exceeded:
            self.blocked = True
        cost = None
        if model in self.prices:
            rates = {k: Decimal(str(v)) for k, v in self.prices[model].items()}
            cost = currency(((x - cached) * rates["input"] + cached * rates.get("cached", rates["input"])
                             + y * rates["output"]) / 1000000)
        row.update(measured=True, input_tokens=x, cached_tokens=cached, output_tokens=y,
                   total_tokens=total, cost_usd=cost)
        return row

    def summary(self):
        known = not self.uncertain
        priced = all(c["cost_usd"] is not None for c in self.calls)
        cost = currency(sum(Decimal(c["cost_usd"]) for c in self.calls)) if priced else None
        stats = {key: sum(c[key] for c in self.calls) if known else None
                 for key in ("input_tokens", "cached_tokens", "output_tokens", "total_tokens")}
        return {**stats, "cost_usd": cost, "max_tokens": self.limit, "api_calls": len(self.calls),
                "unconfirmed_reservation": self.uncertain, "known_tokens": self.spent,
                "blocked": self.blocked, "calls": self.calls}
