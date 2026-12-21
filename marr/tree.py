"""A deterministic directory and a readable report for each trial of every task."""

import json
import posixpath
import re
from pathlib import Path

from .artifacts import MAX_FILE, MAX_RUN, relative
from .config import Limits
from .coordination import check_link, claims, obligation, support, target_id
from .engine import normalized, trial_id
from .kernel import encode, require
from .proof import digest, proof_path


def inline(text):
    # Agent text is never interpreted as a Markdown link, heading or HTML tag.
    return re.sub(r"([\\`*_{}\[\]()<>#!|~])", r"\\\1", " ".join(str(text).split()))


def branches(node):
    for i, child in enumerate(node.get("prior", []), 1):
        yield f"prior/{i}", "Earlier trial", child
    if node["meta"]:
        yield "formalization", "Formalization", node["meta"]
    for i, child in enumerate(node["children"], 1):
        yield f"subcases/{i}", "Subcase", child


def entries(node, folder="tasks", label="Central problem", depth=0):
    yield folder, label, node, depth
    for sub, title, child in branches(node):
        yield from entries(child, folder + "/" + sub, title, depth + 1)


def findings(root):
    """Index independently checkable work, including descendants of earlier trials."""
    inventory = {"witnesses": [], "methods": []}
    for folder, _, n, _ in entries(root):
        if n["status"] != "verified" and "validation" not in n:
            continue
        row = {"node": n["id"], "report": folder + "/REPORT.md", "obligation": obligation(n),
               "scope": target_id(n)}
        if n["status"] == "verified":
            inventory["witnesses"].append(dict(row, **support(n), status=claims(n)["solution"],
                                                proof=n["attempts"][-1]["sha256"]))
        if "validation" in n:
            negative = any(p.get("compiled") and not p["passed"] and
                           p["diagnostic"].startswith(("Failed clause:", "Case "))
                           for p in n["audits"][-1]["probes"])
            calibrated = n["origin"] == "meta"
            inventory["methods"].append(dict(n["validation"], **row,
                                              origin=n["origin"], rejected_example=negative or calibrated,
                                              calibration=n["meta"]["id"] if calibrated else None,
                                              source=n.get("method_source")))
    return inventory


def outcome_text(node):
    if node["status"] == "failed" and node["attempts"] and not node.get("stop_kind"):
        stages = {"review": "independent review", "verify": "executable verification",
                  "compile": "compilation"}
        last = node["attempts"][-1]
        stage = stages.get(last.get("stage"), "construction")
        count = len(node["attempts"])
        noun = "attempt" if count == 1 else "attempts"
        return f"The final candidate failed {stage} after {count} {noun}."
    return inline(node["reason"])


def mini(node, folder, status):
    status = node.get("claims", {}).get("solution", status)
    body = [f'# {node["id"]} · {inline(node["goal"]["problem"])}', "",
            f'**Outcome** · {status}', "", outcome_text(node), "",
            "## Success criterion", "", inline(node["goal"]["success"])]
    for key, title in (("why", "Dependency"), ("hypothesis", "Hypothesis"),
                       ("test", "Falsification test"), ("obstacle", "Obstacle"),
                       ("explanation", "Argument")):
        if key in node:
            body.extend(["", "## " + title, "", inline(node[key])])
    if node.get("exploration"):
        body.extend(["", "## Exploration", "", inline(node["exploration"]["obstacle"])])
        if "evidence" in node["exploration"]:
            body.extend(["", inline(node["exploration"]["evidence"])])
    if node.get("hypothesis_timing") == "co_proposed":
        body.extend(["", "The hypothesis and candidate were proposed together. This test is exploratory."])
    if "unverified_candidate" in node:
        pending = node["unverified_candidate"]
        body.extend(["", "## Unverified candidate", "", inline(pending["explanation"]), "",
                     "    " + json.dumps(pending["answer"], ensure_ascii=False)])
    if "stop_kind" in node:
        body.extend(["", "Stop reason · " + inline(node["stop_kind"])])
    if "validation" in node:
        body.extend(["", "## Validation method", "",
                     "Independently reviewed for this target. The answer has its own verdict.", "",
                     "    " + encode(node["contract"])])
        if "method_source" in node:
            source = node["method_source"]
            body.extend(["", f'Method rechecked from {inline(source["run"])} / {inline(source["node"])}.'])
    if "protocol_errors" in node:
        body.extend(["", "## Protocol diagnostics", "", f'Repair calls · {node.get("repairs", 0)}', ""])
        for error in node["protocol_errors"]:
            body.append(f'- {inline(error["role"])} · {inline(error["reason"])}')
    for entry in node.get("evidence", []):
        body.extend(["", "## Prior evidence", "",
                     f'**{inline(entry["confidence"])} · {entry["score"]}/3** · {inline(entry["claim"])}',
                     "", inline(entry["reason"]), ""])
        for source in entry["references"]:
            body.append(f'- {inline(source["authority"])} · {inline(source["title"])} · {inline(source["url"])}')
    if "claims" in node:
        scope = node["claims"]
        body.extend(["", "## Scope of evidence", "", f'- Solution · {inline(scope["solution"])}'])
        if "hypothesis" in scope:
            body.append(f'- Hypothesis · {inline(scope["hypothesis"])} on the selected answer')
            if "check" in node:
                body.append("- Prediction check · " + inline(node["check"]))
        for a in scope["assumptions"]:
            body.append(f'- Assumption from {inline(a["sender"])} · {inline(a["claim"])}')
        if "reuse" in node:
            link = node["reuse"]
            body.extend(["", "## Reused certificate", "",
                         f'Witness from {inline(link["run"])} / {inline(link["node"])}. '
                         f'Proof digest {inline(link["proof"])}. Checked and reviewed again here.'])
        for label, key in (("Offered", "alternatives"), ("Selected", "strategies")):
            for row in node.get(key, []):
                body.append(f'- {label} · {inline(row["sender"])} · {inline(row["strategy"])} '
                            f'· Test · {inline(row["test"])}')
    if "answer" in node:
        answer = json.dumps(node["answer"], ensure_ascii=False, indent=2)
        body.extend(["", "## Answer", "", "    " + answer.replace("\n", "\n    ")])
    if node["attempts"]:
        body.extend(["", "## Construction and review", ""])
        for attempt in node["attempts"]:
            num = attempt["number"]
            link = ""
            if "file" in attempt:
                path = posixpath.relpath(proof_path(node["id"], num), folder)
                link = f" · [Certificate]({path})"
            outcome = "Accepted" if attempt["accepted"] else "Unaccepted"
            diagnostic = attempt.get("reason", "Interrupted")
            if diagnostic.startswith("Failed clause: "):
                body.extend([f"- Attempt {num} · The candidate failed this condition{link}", "",
                             "      " + diagnostic.removeprefix("Failed clause: "), ""])
            else:
                body.append(f"- Attempt {num} · {outcome} · {inline(diagnostic)}{link}")
    parts = list(branches(node))
    if parts:
        body.extend(["", "## Related tasks", ""])
        for sub, title, child in parts:
            body.append(f'- [{title} {child["id"]}]({sub}/REPORT.md) · {outcome_text(child)}')
    body.extend(["", "## Artifacts", ""])
    if not node["artifacts"]:
        body.append("No files were attached to this task.")
    for a in node["artifacts"]:
        body.append(f'- [{a["name"]}]({relative(a)}) · {a["agent"]} · {a["size"]:,} bytes · SHA-256 `{a["sha256"]}`')
    body.extend(["", "Attachments are untrusted data. The certificate checks the encoded answer.",
                 "", f'[Run record]({posixpath.relpath("report.json", folder)})'])
    return "\n".join(body) + "\n"


def task_index(result, prefix="results/"):
    lines = []
    for folder, label, node, depth in entries(result["root"]):
        pad = "  " * depth
        link = prefix + folder + "/"
        state = result["status"] if not depth else node["status"]
        state = node.get("claims", {}).get("solution", state)
        title = inline(node.get("hypothesis", node["goal"]["problem"]) if label == "Earlier trial"
                       else node["goal"]["problem"])
        lines.append(f'{pad}- [{label} {node["id"]}]({link}REPORT.md) · {state} · `{folder}/` · {title[:130]}')
        for a in node["artifacts"]:
            lines.append(f'{pad}  - [{a["name"]}]({link}{relative(a)}) · {a["agent"]}')
    return "\n".join(lines)


def write_tree(result, directory, files):
    if result["version"] == 4:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "regressions.json").write_text(encode(result["regressions"]), encoding="utf-8")
    if "findings" in result:
        (directory / "findings.json").write_text(encode(result["findings"]), encoding="utf-8")
    for folder, _, node, depth in entries(result["root"]):
        path = directory / folder
        path.mkdir(parents=True, exist_ok=False)
        status = result["status"] if not depth else node["status"]
        (path / "REPORT.md").write_bytes(mini(node, folder, status).encode())
        for a in node["artifacts"]:
            name = relative(a)
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as dest:
                dest.write(files[name])


def validate_history(result):
    mode = result["mode"]
    # Older archives used plain task IDs and had no hypothesis step.
    require(mode in ("research", "build"), "Invalid archived run mode")
    cap = Limits.parse(result["settings"]["limits"]).max_hypotheses

    def walk(node, base, level):
        prior = node["prior"]
        require(type(prior) is list and len(prior) < cap, "Invalid hypothesis count")
        require(mode == "research" or not prior, "Build mode cannot change hypotheses")
        seen = set()
        for number, trial in enumerate([*prior, node], 1):
            name = base if mode == "build" else trial_id(base, number)
            require(trial["id"] == name and trial["level"] == level, "Inconsistent trial identity")
            if trial is not node:
                require("prior" not in trial and trial["goal"] == node["goal"]
                        and trial["status"] in ("failed", "unverifiable"), "Invalid earlier trial")
            if mode == "build":
                require("hypothesis" not in trial and "test" not in trial, "Unexpected hypothesis")
            elif trial["status"] == "verified":
                require(all(type(trial.get(k)) is str and trial[k].strip() for k in ("hypothesis", "test"))
                        and normalized(trial["hypothesis"]) not in seen, "Missing or repeated hypothesis")
            if "hypothesis" in trial:
                seen.add(normalized(trial["hypothesis"]))
            if trial["meta"]:
                walk(trial["meta"], name + ".M", level + 1)
            for i, child in enumerate(trial["children"], 1):
                walk(child, name + "." + str(i), 0)

    walk(result["root"], "R", 0)


def check_tree(result, directory):
    """Check the complete task inventory, including files from rejected proposals."""
    validate_history(result)
    directory = Path(directory)
    if "findings" in result:
        index = directory / "findings.json"
        require(not index.is_symlink() and index.is_file() and
                index.read_text(encoding="utf-8") == encode(result["findings"]) == encode(findings(result["root"])),
                "Missing or altered findings index")
    if result["version"] == 4:
        regressions = directory / "regressions.json"
        require(not regressions.is_symlink() and regressions.is_file()
                and regressions.read_text(encoding="utf-8") == encode(result["regressions"]),
                "Missing or altered regression inventory")
        sources = {n["id"]: n for _, _, n, _ in entries(result["root"])}
        for node in sources.values():
            require(node["claims"] == claims(node), "Claim scope changed")
            for attempt in node["attempts"]:
                if "reuse" in attempt:
                    check_link(node, attempt, sources, result["imports"])
            if node["status"] == "verified":
                require(node.get("reuse") == node["attempts"][-1].get("reuse"), "Reuse record changed")
    root = directory / "tasks"
    require(not (directory / "proofs").is_symlink(), "Linked proof directory")
    require(root.is_dir() and not root.is_symlink(), "Missing or linked task tree")
    actual, expected, owners = set(), set(), set()
    total = 0
    for path in root.rglob("*"):
        require(not path.is_symlink(), "Symlink in task tree")
        if not path.is_dir():
            require(path.is_file(), "Invalid file in task tree")
            actual.add(path)
    for folder, _, node, depth in entries(result["root"]):
        path = directory / folder
        report = path / "REPORT.md"
        status = result["status"] if not depth else node["status"]
        require(report in actual and report.read_bytes() == mini(node, folder, status).encode(),
                f"Missing or stale task report in {folder}")
        expected.add(report)
        for i, attempt in enumerate(node["attempts"], 1):
            if "file" in attempt:
                rel = proof_path(node["id"], i)
                proof = directory / rel
                require(attempt["file"] == rel and not proof.is_symlink() and proof.is_file()
                        and digest(proof.read_bytes()) == attempt["sha256"], "Missing or changed proof")
        for a in node["artifacts"]:
            name = relative(a)
            target = path / name
            require(target in actual and name.lower() not in owners, "Missing or duplicate artifact")
            expected.add(target)
            owners.add(name.lower())
            total += target.stat().st_size
            require(target.stat().st_size == a["size"] <= MAX_FILE and total <= MAX_RUN
                    and digest(target.read_bytes()) == a["sha256"], "Artifact content changed")
    require(actual == expected, "Unexpected files in task tree")
