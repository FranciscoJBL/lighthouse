"""Standalone offline HTML report."""

import json
from html import escape

from . import __version__

LABEL = {"verified": "Verified", "conditional": "Conditional",
         "unverifiable": "Unverifiable", "failed": "Failed",
         "exhausted": "Budget exhausted", "error": "Execution error"}
COLOR = {"verified": "ok", "conditional": "warn"}


def e(x):
    return escape(str(x))


def code(obj):
    return "<pre>" + e(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2)) + "</pre>"


def contract_html(spec):
    if spec["kind"] == "python":
        return "<p>" + e(spec["format"]) + "</p>" + code(spec["predicate"])
    return code(spec)


def badge(status):
    return f'<span class="badge {COLOR.get(status, "bad")}">{e(LABEL[status])}</span>'


def block(title, body, opened=False):
    return f'<details{" open" if opened else ""}><summary>{title}</summary><div class="in">{body}</div></details>'


def branch(n):
    parts = [f'<p>{e(n.get("why", n["goal"]["success"]))}</p>']
    if "hypothesis" in n:
        parts.append("<p><strong>Hypothesis</strong> " + e(n["hypothesis"])
                     + "</p><p><strong>Test</strong> " + e(n["test"]) + "</p>")
    if n.get("hypothesis_timing") == "co_proposed":
        parts.append("<p>Exploratory test. The hypothesis and candidate were proposed together.</p>")
    if "unverified_candidate" in n:
        parts.append(block("Unverified candidate", code(n["unverified_candidate"]), True))
    for key, name in (("exploration", "Exploration"), ("stop_kind", "Stop reason"), ("protocol_errors", "Protocol diagnostics"),
                      ("validation", "Reviewed method"), ("method_source", "Method source"),
                      ("claims", "Scope of evidence"), ("reuse", "Rechecked witness"),
                      ("alternatives", "Proposed alternatives"), ("strategies", "Selected strategies")):
        if key in n:
            parts.append(block(name, code(n[key]), key == "claims"))
    for entry in n.get("evidence", []):
        parts.append(block("Prior evidence · " + e(entry["score"]) + "/3", code(entry)))
    for earlier in n.get("prior", []):
        parts.append(block("Earlier hypothesis", branch(earlier)))
    if n.get("artifacts"):
        parts.append(block("Artifact inventory", code(n["artifacts"])))
    if n.get("obstacle"):
        parts.append(f'<p class="note">{e(n["obstacle"])}</p>')
    if n.get("meta"):
        parts.append(branch(n["meta"]))
    if "contract" in n:
        origin = {"meta": "meta-task", "input": "input", "director": "director"}.get(n.get("origin"), "proposed")
        parts.append(block("Executable contract · " + origin, contract_html(n["contract"])))
    if n["id"] != "R" and n.get("audits"):
        parts.append(block("Adversarial checks", audits(n)))
    for child in n["children"]:
        parts.append(branch(child))
    if n["attempts"]:
        items = []
        for attempt in n["attempts"]:
            label = "Accepted" if attempt["accepted"] else "Rejected"
            status = "ok" if attempt["accepted"] else "bad"
            info = "<p>" + e(attempt.get("explanation", "")) + "</p>"
            if "answer" in attempt:
                info += code(attempt["answer"])
            info += "<p>" + e(attempt.get("reason", "Interrupted")) + "</p>"
            if "file" in attempt:
                info += f'<p class="hash">{e(attempt["file"])} · SHA-256 {e(attempt["sha256"])}</p>'
            items.append(block(f'<span class="badge {status}">{label}</span> Attempt {attempt["number"]}', info))
        parts.append("".join(items))
    if n["status"] != "verified":
        parts.append("<p>" + e(n["reason"]) + "</p>")
    tag = badge(n["claims"]["solution"]) if "claims" in n else badge(n["status"])
    title = f'<b>{e(n["id"])}</b> {e(n["goal"]["problem"])} {tag}'
    return block(title, "".join(parts), n["id"] == "R")


CSS = """
*{box-sizing:border-box}body{margin:0;background:#f5f5ef;color:#162f34;font:16px/1.55 system-ui,sans-serif}
main{max-width:960px;padding:32px 25px 75px;margin:auto}header,footer,.metrics{display:flex;justify-content:space-between;gap:15px;flex-wrap:wrap}
header,footer{border-bottom:1px solid #b9c9c6;padding:0 0 18px;align-items:center}
header strong{font:800 24px system-ui;letter-spacing:.14em}small,footer,.hash,.label{font:12px/1.5 ui-monospace,monospace;letter-spacing:.04em}
h1{font:normal clamp(31px,5vw,52px)/1.1 Georgia,serif;margin-bottom:12px;letter-spacing:-.025em}
h2{font:normal 28px Georgia,serif;margin:34px 0 15px}p{margin:10px 0 15px}p,summary,td,pre,small{overflow-wrap:anywhere}
.badge{display:inline-block;font:650 12px system-ui;padding:4px 10px;border-radius:20px;vertical-align:middle}
.ok{background:#d7efe2;color:#15553d}.warn{background:#ffedbb;color:#795419}.bad{background:#fce3d7;color:#8a3212}
.metrics{margin:24px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(150px,45%),1fr));border-block:1px solid #b9c9c6;padding:16px 0}
.metrics span{display:block;font-size:12px;color:#456164}.metrics strong{font:normal 31px Georgia,serif}
.result{background:#103f44;color:#f2faf8;border-radius:14px;padding:24px 27px}
.result pre{background:#1c5054;color:white;font-size:15px}.result .label{color:#afe7d1}
details{border:1px solid #ccd8d4;background:#fff;border-radius:9px;margin:10px 0}
summary{padding:14px 16px;cursor:pointer;font-size:15px}summary b{font:600 14px monospace;color:#14756a;margin-right:4px}
summary .badge{margin:0 5px}.in{padding:0 16px 6px}.note{border-left:3px solid #d6a639;padding:5px 15px}
pre{background:#eff3f2;color:#133739;font:13px/1.6 ui-monospace,monospace;white-space:pre-wrap;padding:16px;border-radius:7px}
table{width:100%;border-collapse:collapse;font-size:13px}td{text-align:left;border-bottom:1px solid #dbe5e2;padding:7px 4px;vertical-align:top}
td:first-child,td:nth-child(2){font:12px/1.5 monospace;color:#376863}footer{margin-top:35px;border:0}
@media(max-width:540px){main{padding:20px 14px}.in{padding:0 8px 6px}summary{padding:12px 9px}.result{padding:16px}.metrics{gap:8px}.metrics strong{font-size:21px;overflow-wrap:anywhere}pre{padding:10px}}
"""



def audits(node):
    parts = []
    for idx, audit in enumerate(node.get("audits", []), 1):
        found = not audit["cleared"]
        confirmed = any(p.get("legitimate") is False for p in audit["probes"])
        label = "False positive confirmed" if confirmed else ("Incomplete" if found else "No confirmed false positive")
        detail = ""
        if "examined" in audit:
            unit = "candidate" if audit["examined"] == 1 else "candidates"
            detail = f'<p>The adversary examined {audit["examined"]:,} {unit}.</p>'
        for item in audit["probes"]:
            verdict = "Passed the predicate" if item.get("passed") else "Rejected by the predicate"
            detail += f'<strong>{verdict}</strong>{code(json.dumps(item["answer"], ensure_ascii=False))}'
            detail += "<p>" + e(item["reason"]) + "</p>"
            if "review" in item:
                detail += "<p><strong>Independent review</strong> · " + e(item["review"]) + "</p>"
        detail += block("Inspect predicate", contract_html(audit["contract"]))
        shade = "bad" if found else "ok"
        parts.append(block(f'<span class="badge {shade}">{label}</span> Round {idx}', detail, confirmed))
    return "".join(parts)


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
        cap = points(sub["limit"]) if sub["limit"] is not None else "Calls only"
        return (f'<div class="metrics"><div><strong>{fmt(u["total_tokens"])}</strong><span>CLI tokens</span></div>'
                f'<div><strong>{points(sub["points"])}</strong><span>Observed account change · {cap}</span></div>'
                f'<div><strong>{u["plan_calls"]}</strong><span>Subscription calls</span></div></div>'
                + details + block("Plan windows and role usage", code(u)))
    cost = "Unknown" if u["cost_usd"] is None else "USD " + e(u["cost_usd"])
    return (f'<div class="metrics"><div><strong>{fmt(u["total_tokens"])}</strong><span>Tokens used · '
            f'{fmt(u["max_tokens"])} limit</span></div><div><strong>{cost}</strong><span>Estimated API cost</span>'
            f'</div><div><strong>{fmt(u["api_calls"])}</strong><span>API calls</span></div></div>'
            + details + block("Token counts and per-call charges", code(u)))


def html_report(r):
    inventory = (' · <a href="findings.json">Checked witnesses and reviewed methods</a>'
                 if "findings" in r else "")
    n, usage, lim = r["root"], r["usage"], r["settings"]["limits"]
    outcome = e(n.get("explanation", n["reason"]))
    ans = code(json.dumps(n["answer"], ensure_ascii=False)) if "answer" in n else ""
    count = sum(evt["phase"] == "compile" for evt in r["events"])
    agents = (f'<div><strong>{usage["agents"]} / {lim["max_agents"]}</strong><span>Distinct agents</span></div>'
              if "agents" in usage else "")
    if r["status"] == "conditional":
        note = "The certificate passes the proposed predicate. Review its correspondence to the stated goal before pinning it."
    elif r["status"] == "verified":
        note = "The certificate satisfies the contract pinned in the input. The conclusion is limited to that contract."
    else:
        note = "No solution was certified within these limits. This does not establish impossibility."
    rows = "".join(f'<tr><td>{v["seq"]}</td><td>{e(v["node"])}</td><td>{e(v["phase"])}</td><td>{e(v["message"])}</td></tr>'
                   for v in r["events"])
    mode = {"study": "Independent study programs", "chat": "Models via API",
            "plan": "Subscription CLI", "custom": "Custom agent provider"}[r["settings"]["backend"]]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>MARR · Verification log</title><style>{CSS}</style><main>
<header><strong>MARR</strong><small>VERIFICATION LOG</small>{badge(r["status"])}</header>
<h1>{e(n["goal"]["problem"])}</h1><p>{e(n["goal"]["success"])}</p>
<div class="metrics">{agents}<div><strong>{usage["subagents"]} / {lim["max_subagents"]}</strong><span>Agent calls</span></div>
<div><strong>{usage["subdivisions"]} / {lim["max_subdivisions"]}</strong><span>Subdivisions</span></div>
<div><strong>{count}</strong><span>Compiled certificates</span></div></div>
<section class="result"><span class="label">RESULT</span>{ans}<p>{outcome}</p></section>
<p class="note">{note}</p>{("<h2>Adversarial checks</h2>" + audits(n)) if n.get("audits") else ""}
<h2>Run usage</h2>{usage_panel(usage)}<h2>Task tree</h2><p><a href="tasks/REPORT.md">Open task reports and attachments</a>{inventory}</p>
{branch(n)}<h2>Reproducibility</h2>
{block("Original problem",code(n["goal"]))}{block("Models and budgets",code(r["settings"]))}
{block("Event log · "+str(len(r["events"])), "<table>"+rows+"</table>")}
<footer><span>MARR {__version__}</span><span>{e(r["mode"])} · {mode}</span></footer></main></html>"""
