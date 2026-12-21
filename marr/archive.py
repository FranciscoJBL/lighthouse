"""Portable problem graph, content-addressed evidence and offline checks for v1."""

import json
import re
from pathlib import Path

from .artifacts import relative
from .config import Limits, goal
from .coordination import fingerprint, hex_id, obligation, target_id
from .decisions import binding, check_spec, dependency, proof, signature
from .kernel import encode, require
from .proof import Compiler, Verifier, digest, proof_path
from .report import code, e, usage_panel
from .tree import inline

TERMINAL = {"solved", "dead_end", "known"}


def folder(key):
    require(re.fullmatch(r"R|P[1-9][0-9]*", key), "Invalid problem ID")
    return "tasks" if key == "R" else "tasks/subcases/" + key


def index(nodes):
    found = {"witnesses": [], "methods": []}
    for _, n in sorted(nodes.items()):
        if n["status"] != "solved":
            continue
        last = n["attempts"][-1]
        row = dict(node=n["id"], report=folder(n["id"]) + "/REPORT.md",
                   scope=target_id(n), obligation=obligation(n), basis=n["origin"],
                   dependencies=last["dependencies"], assumptions=last["candidate"]["assumptions"],
                   evidence=last["candidate"]["evidence"], refs=last["candidate"]["refs"], proof=last["sha256"])
        found["witnesses"].append(dict(row, status="solved"))
        if n["level"]:
            found["methods"].append(dict(row, status="reviewed", target=n["target"],
                                         rejected_example=True, kind=n["answer"]["kind"]))
    return found


def links(nodes, prefix=""):
    rows = []
    for n in nodes.values():
        key = n["id"]
        parents = ", ".join(n["parents"]) or "central question"
        rows.append(f'- [{key}]({prefix}{folder(key)}/REPORT.md) · {inline(n["goal"]["problem"])} '
                    f'· **{n["status"]}** · {parents}')
        for a in n["artifacts"]:
            rows.append(f'  - [{inline(a["name"])}]({prefix}{folder(key)}/{relative(a)})')
    return "\n".join(rows)


def mini(node):
    key = node["id"]
    base = "../" if key == "R" else "../../../"
    lines = [f'# {key} · {inline(node["goal"]["problem"])}', "",
             "**" + node["status"] + "** · " + inline(node.get("reason", "")), "",
             "## Success criterion", "", inline(node["goal"]["success"])]
    if node.get("hypotheses"):
        lines += ["", "## Hypotheses", ""]
        for item in node["hypotheses"]:
            lines.append("- " + inline(item["hypothesis"]) + " · " + inline(item.get("test", ""))
                         + " · " + item["timing"] + " · " + item.get("outcome", "untested"))
    if node.get("literature"):
        record = node["literature"]
        lines += ["", "## Literature", "", inline(record["claim"]), "", inline(record["reason"])]
        for ref in record["references"]:
            lines += ["", inline(ref["title"]), "", "    " + encode(ref)]
    if "answer" in node:
        lines += ["", "## Answer", "", "    " + encode(node["answer"])]
    if "contract" in node:
        lines += ["", "## Validation", "", "Source · " + inline(node["origin"]), "",
                  "    " + encode(node["contract"])]
    if node["dependencies"]:
        lines += ["", "## Dependencies", ""]
        for child, edge in sorted(node["dependencies"].items()):
            lines.append(f'- [{child}]({base}{folder(child)}/REPORT.md) · {inline(edge["why"])}')
    lines += ["", "## Evidence and decisions", ""]
    if node.get("candidate") and node["status"] != "solved":
        lines += ["Unverified candidate", "", "    " + encode(node["candidate"]), ""]
    for a in node["attempts"]:
        label = "Accepted" if a.get("review", {}).get("accept") else "Pending or rejected"
        lines.append(f'- [{label}]({base}{a["file"]}) · {inline(a.get("review", {}).get("reason", a["reason"]))}')
        for s in a["candidate"]["assumptions"]:
            lines.append("  - Assumption · " + inline(s))
    for event in node["history"]:
        lines.append("- " + inline(event["phase"]) + " · " + inline(event["reason"]))
    for ref in node["references"]:
        lines.append(f'- [Evidence {ref[:12]}]({base}knowledge/{ref})')
    for a in node["artifacts"]:
        lines.append(f'- [{inline(a["name"])}]({relative(a)}) · `{a["sha256"]}`')
    lines += ["", "Treat attachments as inert data. Review the criterion and assumptions before reuse."]
    return "\n".join(lines) + "\n"


def html(result):
    nodes = result["problems"]
    rows = []
    for key, n in nodes.items():
        rows.append(f'<article><small>{key} · {e(n["status"])}</small><h2>{e(n["goal"]["problem"])}</h2>'
                    f'<p>{e(n["goal"]["success"])}</p><strong>{e(n.get("reason",""))}</strong>'
                    + (code(n["answer"]) if "answer" in n else "")
                    + (f'<p>Validation source · {e(n["origin"])}</p>' if "origin" in n else "")
                    + (code(n["candidate"]["assumptions"]) if n.get("candidate", {}).get("assumptions") else "")
                    + f'<p><a href="{folder(key)}/REPORT.md">Evidence and decisions</a></p></article>')
    return ('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>MARR · Research report</title><style>body{font:16px/1.55 system-ui;background:#f1f5f9;'
            'color:#153248;margin:3em auto;padding:0 1em;max-width:900px}article,section{background:white;'
            'padding:1.5em;margin:1em 0;border-radius:14px}small,a{color:#066857}pre{white-space:pre-wrap}'
            'body{overflow-wrap:anywhere}.metrics{display:flex;flex-wrap:wrap;gap:1em}span{display:block}'
            '</style><small>MARR / 1.0</small><h1>Research report · ' + e(result["status"]) +
            '</h1><a href="findings.json">Findings</a> · <a href="graph.json">Knowledge graph</a>'
            '<section><h2>Round ' + str(result["round"]) + '</h2>' + usage_panel(result["usage"]) +
            '</section>' + "".join(rows))


def graph(nodes):
    return {k: {"problem": n["goal"]["problem"], "status": n["status"],
                "dependencies": list(n["dependencies"]), "references": n["references"],
                "parents": n["parents"], "level": n["level"], "hypotheses": n["hypotheses"]} for k, n in nodes.items()}


def write(result, out, blobs):
    for ref, data in blobs.items():
        (out / "knowledge" / ref).write_bytes(data)
    for n in result["problems"].values():
        path = out / folder(n["id"])
        path.mkdir(parents=True, exist_ok=True)
        (path / "REPORT.md").write_text(mini(n), encoding="utf-8")
        for a in n["artifacts"]:
            dest = path / relative(a)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(blobs[a["sha256"]])
    for name, data in (("findings", result["findings"]), ("graph", graph(result["problems"])),
                       ("regressions", result["regressions"]), ("report", result)):
        (out / (name + ".json")).write_text(encode(data), encoding="utf-8")
    (out / "events.jsonl").write_text("".join(encode(e) + "\n" for e in result["events"]), encoding="utf-8")
    (out / "report.html").write_text(html(result), encoding="utf-8")


def inspect(result, path):
    """Never import code or follow paths from a checkpoint."""
    root = Path(path)
    nodes = result["problems"]
    require(result["version"] == 5 and nodes["R"] == result["root"]
            and result["status"] == nodes["R"]["status"], "Changed root")
    require(result["digest"] == fingerprint({k: v for k, v in result.items() if k != "digest"}),
            "Run record changed")
    require(nodes["R"]["level"] == 0 and "target" not in nodes["R"], "Changed problem type")
    timeout = Limits.parse(result["settings"]["limits"]).verify_seconds
    files = set()

    def read(name):
        dest = root
        for part in Path(name).parts:
            dest /= part
            require(not dest.is_symlink(), "Linked archive entry")
        files.add(str(name))
        return dest.read_bytes()

    blobs = {}
    for ref in result["knowledge"]:
        require(hex_id(ref), "Invalid evidence ID")
        data = read("knowledge/" + ref)
        require(digest(data) == ref, "Changed evidence")
        blobs[ref] = data
    incoming = {k: [] for k in nodes}
    visited = []
    for key, n in sorted(nodes.items()):
        path = folder(key)
        require(n["id"] == key and n["status"] in TERMINAL | {"paused", "error"}, "Invalid problem state")
        if n["status"] == "known":
            require("literature" in n and n["literature"]["confidence"] == "high"
                    and n["literature"]["score"] == 3, "Unreviewed source claim")
        if n["status"] == "paused":
            require(n.get("next") in ("investigating", "verifying", "literature"), "Invalid pending decision")
            if n["next"] == "literature":
                require(n.get("literature", {}).get("score") == 2, "Missing source review material")
        else:
            require("next" not in n, "Unexpected pending decision")
        if "candidate" in n:
            c = n["candidate"]
            require({c["evidence"], *c["refs"]} <= set(n["references"]), "Detached candidate")
        require(read(path + "/REPORT.md") == mini(n).encode(), "Stale problem report")
        goal(n["goal"])
        require(set(n["references"]) <= blobs.keys(), "Missing supporting evidence")
        for a in n["artifacts"]:
            data = read(path + "/" + relative(a))
            require(data == blobs[a["sha256"]] and len(data) == a["size"], "Changed artifact")
        for child, edge in n["dependencies"].items():
            expected, _ = dependency(n, edge)
            require(signature(expected) == signature(nodes[child]), "Incorrect dependency")
            incoming[child].append(key)
        if "contract" in n["goal"]:
            require(n["goal"]["contract"] == n["contract"] and n["origin"] == "input", "Changed pinned check")
        if "contract" in n:
            check_spec(n["contract"], n["level"])
        if n.get("origin") == "dependency":
            child = nodes[n["method_source"]]
            require(child["id"] in n["dependencies"] and child["status"] == "solved"
                    and child["level"] == n["level"] + 1 and child["answer"] == n["contract"],
                    "Unverified method source")
        accepted = False
        for i, a in enumerate(n["attempts"], 1):
            require(not accepted and a["file"] == proof_path(key, i), "Invalid attempt sequence")
            code_bytes = read(a["file"])
            require(digest(code_bytes) == a["sha256"], "Changed certificate")
            candidate = a["candidate"]
            require({candidate["evidence"], *candidate["refs"]} <= set(n["references"]), "Missing candidate evidence")
            if "contract" in n["goal"]:
                require(a["contract"] == n["goal"]["contract"], "Changed fixed method")
            trial = dict(n, contract=a["contract"])
            require(set(a["dependencies"]) <= n["dependencies"].keys()
                    and re.fullmatch(r"researcher-[1-9][0-9]*", a["by"]), "Invalid validation provenance")
            payload = proof(trial, candidate, blobs)
            require(Compiler().build(payload) == code_bytes, "Certificate differs from candidate")
            ok, _ = Verifier().check(payload, code_bytes, timeout)
            require(ok is a["passed"], "Validation verdict changed")
            if "review" in a:
                review = a["review"]
                require(ok and review["by"] == "verifier" and a["by"].startswith("researcher-")
                        and review["binding"] == binding(trial, a), "Review detached from validation")
                accepted = review["accept"] is True
            visited.append(a["file"])
        require((n["status"] == "solved") == accepted, "Missing independent acceptance")
        if accepted:
            require(a["dependencies"] == sorted(k for k in n["dependencies"] if nodes[k]["status"] == "solved")
                    and all(nodes[k]["status"] in TERMINAL for k in n["dependencies"]), "Pending dependencies")
            require(encode(n["answer"]) == encode(a["candidate"]["answer"]) and n["contract"] == a["contract"]
                    and n["candidate"] == a["candidate"], "Changed answer or method")
        if n.get("next") == "verifying":
            require(n["attempts"] and "review" not in a and a["passed"] and n["contract"] == a["contract"]
                    and n["candidate"] == a["candidate"], "Unverified pending review")
    for key in nodes:
        require(set(nodes[key]["parents"]) == set(incoming[key]), "Invalid parent references")
    pending = ["R"]
    reached = set()
    while pending:
        key = pending.pop()
        require(key not in reached, "Repeated problem")
        reached.add(key)
        for child in nodes[key]["dependencies"]:
            incoming[child].remove(key)
            if not incoming[child]:
                pending.append(child)
    require(reached == nodes.keys(), "Cycle or disconnected problem")
    for area in ("tasks", "proofs", "knowledge"):
        base = root / area
        require(base.is_dir() and not base.is_symlink(), "Invalid archive directory")
        for p in base.rglob("*"):
            require(not p.is_symlink() and (p.is_dir() or p.relative_to(root).as_posix() in files),
                    "Unexpected archive content")
    require(result["findings"] == index(nodes), "Altered findings")
    for name, data in (("findings", result["findings"]), ("graph", graph(nodes)),
                       ("regressions", result["regressions"])):
        require(read(name + ".json") == encode(data).encode(), "Changed " + name)
    return blobs, visited
