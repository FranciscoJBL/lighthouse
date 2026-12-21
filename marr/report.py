"""Shared rendering helpers for reports and manuscripts."""

import json
import re
from html import escape


def inline(text):
    # Agent text is never interpreted as a Markdown link, heading or HTML tag.
    return re.sub(r"([\\`*_{}\[\]()<>#!|~])", r"\\\1", " ".join(str(text).split()))


def e(x):
    return escape(str(x))


def code(obj):
    return "<pre>" + e(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2)) + "</pre>"


def block(title, body, opened=False):
    return f'<details{" open" if opened else ""}><summary>{title}</summary><div class="in">{body}</div></details>'


def usage_panel(u):
    def fmt(x):
        return "Unknown" if x is None else f"{x:,}"
    details = ""
    if "instruction_chars" in u:
        details = (f'<p>Input {fmt(u["input_tokens"])} tokens including {fmt(u["cached_tokens"])} cached. '
                   f'Output {fmt(u["output_tokens"])} including {fmt(u["reasoning_tokens"])} reasoning. '
                   f'Repairs accounted for {fmt(u["repair_tokens"])} of the total.</p>'
                   f'<p>MARR supplied {fmt(u["instruction_chars"])} instruction characters and '
                   f'{fmt(u["context_chars"])} context characters.</p>')
    if "subscription" in u:
        sub = u["subscription"]
        def points(v):
            return "Unknown" if v is None else e(v) + " pp"
        cap = points(sub["limit"]) if sub["limit"] is not None else "Tokens only"
        return (f'<div class="metrics"><div><strong>{fmt(u["total_tokens"])}</strong><span>CLI tokens</span></div>'
                f'<div><strong>{points(sub["points"])}</strong><span>Observed account change · {cap}</span></div>'
                f'<div><strong>{u["plan_calls"]}</strong><span>Subscription calls</span></div></div>'
                + details + block("Plan windows and role usage", code(u)))
    cost = "Unknown" if u["cost_usd"] is None else "USD " + e(u["cost_usd"])
    return (f'<div class="metrics"><div><strong>{fmt(u["total_tokens"])}</strong><span>Tokens used · '
            f'{fmt(u["max_tokens"])} limit</span></div><div><strong>{cost}</strong><span>Estimated API cost</span>'
            f'</div><div><strong>{fmt(u["api_calls"])}</strong><span>API calls</span></div></div>'
            + details + block("Token counts and per-call charges", code(u)))
