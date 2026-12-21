"""Bind the editorial narrative to a replayed evidence bundle without running study programs."""

import json
import re
from pathlib import Path

from .archive import links
from .config import goal
from .tree import check_tree, inline, outcome_text, task_index
from .kernel import encode, require
from .proof import digest
from .replay import checked_findings, replay
from .study import Programs, Researchers, WITNESS_ROLES


def read(path):
    return path.read_text(encoding="utf-8")


def legacy_fingerprints(directory):
    """Check historical program bytes without instantiating a runnable provider."""
    return {role: digest((directory / f"{role}.py").read_bytes()) for role in WITNESS_ROLES}


def manuscript(directory):
    directory = Path(directory)
    data = json.loads(read(directory / "problem.json"))
    src = directory / "results"
    notes = read(directory / "analysis.md").strip()
    for section in ("Abstract", "Method", "Results", "Limitations", "Sources"):
        require(f"\n## {section}\n" in notes, f"Missing editorial section {section}")
    result = json.loads(read(src / "report.json"))
    if result["version"] == 5:
        checked_findings(src)
        root = result["root"]
        require(encode(goal(data)) == encode(root["goal"]), "Study question changed")
        if result["settings"]["backend"] == "study":
            require(Researchers(directory).fingerprints == result["settings"]["programs"], "Study programs changed")
        path = f"problems/{directory.name}"
        lines = [notes, "", "## Verification record", "", f'**Research · {result["status"]}**',
                 "", inline(root["goal"]["success"]), "", inline(root.get("reason", ""))]
        if result["status"] == "solved":
            lines += ["", "    " + encode(root["answer"]), "", "Validation source · " + inline(root["origin"]),
                      "", "Review the criterion and assumptions before generalizing this answer."]
            command = f"python -m marr replay {path}/problem.json {path}/results"
        else:
            lines += ["", "The central question remains uncertified. Inspect the individual findings."]
            command = f"python -m marr findings {path}/results"
        for i, row in enumerate([*result["previous"], result], 1):
            lines += ["", f"### Round {i}", "", usage_text(row["usage"])]
        lines += ["", "## Task reports and artifacts", "", links(result["problems"], "results/"),
                  "", "## Evidence and reproduction", "", "```sh", command, "```",
                  "", "Replay checks recorded computations. Human review covers interpretation and data provenance."]
        return "\n".join(lines) + "\n"
    if result["version"] in (3, 4):
        return record(directory, data, result, notes)
    # Legacy evidence stays intact. Only the reproduction commands use the current CLI.
    receipt = replay(data, src)
    require(receipt["status"] == "verified", "An editorial submission needs a pinned criterion")
    require(legacy_fingerprints(directory) == result["settings"].get("programs"), "Study programs differ from the recorded run")
    root = result["root"]
    require(root["audits"] and root["audits"][-1]["probes"], "Missing concrete challenges")
    probes = root["audits"][-1]["probes"]
    usage = result["usage"]
    code = root["attempts"][-1]["file"]
    ident = digest(encode(data).encode())
    prefix = "problems/" + directory.name
    controls = []
    for p in probes:
        outcome = "Accepted by the predicate and reviewer" if p["passed"] else "Rejected"
        controls.append(f'- {p["reason"]} **{outcome}.**')
    require(usage["api_calls"] == 0 and usage["total_tokens"] == 0, "Unexpected program accounting")
    review = root["attempts"][-1]["reason"]
    proof_hash = root["attempts"][-1]["sha256"]
    return notes + f"""

## Verification record

The [pinned question and success criterion](problem.json) passed executable verification. The independent reviewer received the data and proposed answer without the builder's explanation or the adversary's opinion.

{review}

### Boundary checks

{chr(10).join(controls)}

### Reproduction

Run the following from a clean checkout of this branch. The first command replays the evidence. The second runs the research programs and needs a fresh destination. Review the code and any study dependencies before running it.

```sh
python -m marr replay {prefix}/problem.json {prefix}/results
python -m marr study {prefix} --out runs/{directory.name}
```

The study used {usage['subagents']} local role invocations, zero model API calls and zero billed model tokens. This count excludes research design, writing and editorial work. The certificate checks the mathematical statement against the supplied input. Source selection, transcription and interpretation remain subject to human review.

[Evidence](results/report.json) · [Event log](results/events.jsonl) · [Executable certificate](results/{code}) · [Adversary](adversary.py) · [Builder](builder.py) · [Reviewer](reviewer.py)

| Reproducibility identifier | SHA-256 |
| --- | --- |
| Canonical input | `{ident}` |
| Executable certificate | `{proof_hash}` |
"""


def usage_text(usage):
    def value(key):
        x = usage.get(key)
        return str(x) if x is not None else "unknown"
    web = (f"{value('web_searches')} searches via {value('web_provider')}. "
           if usage.get("web_provider") else "")
    reuse = f"{value('reused')} reused certificates. " if "reused" in usage else ""
    agents = f"{value('agents')} agents · " if "agents" in usage else ""
    if usage.get("repairs"):
        agents += f"{value('repairs')} protocol repair calls · "
    if "instruction_chars" in usage:
        reuse += (f"MARR sent {value('instruction_chars')} instruction and {value('context_chars')} context characters. "
                  f"Input included {value('cached_tokens')} cached tokens out of {value('input_tokens')}. "
                  f"Output included {value('reasoning_tokens')} reasoning tokens out of {value('output_tokens')}. "
                  f"Repairs used {value('repair_tokens')} tokens within the total. ")
    if "subscription" in usage:
        sub = usage["subscription"]
        points = sub.get("points")
        change = "unknown" if points is None else f"{points} percentage points"
        return (web + reuse + agents + f"{value('plan_calls')} subscription calls · {value('total_tokens')} CLI tokens. "
                f"Observed plan consumption was {change}. Account activity can include other sessions. "
                "Subscription charges and external costs are unknown.")
    return (web + reuse + agents + f"{value('subagents')} role calls · {value('api_calls')} model API calls · "
            f"{value('total_tokens')} tokens · estimated USD {value('cost_usd')}. "
            "External tools, subscriptions and editorial work are outside the ledger.")


def record(directory, data, result, notes):
    root, mode, settings = result["root"], result["mode"], result["settings"]
    status, usage = result["status"], result["usage"]
    source = directory / "results"
    success = status in ("verified", "conditional")
    if success:
        replay(data, source)
        require(root["audits"] and root["audits"][-1]["probes"], "Missing concrete challenges")
    else:
        require(status in ("unverifiable", "failed", "exhausted") and root["status"] == status
                and encode(root["goal"]) == encode(goal(data)), "Incomplete or inconsistent record")
        if "findings" in result:
            checked_findings(source)
        else:
            check_tree(result, source)
    path = f"problems/{directory.name}"
    lines = [notes, "", "## Verification record", "",
             f'**{mode.capitalize()} · {status}**', "", outcome_text(root), ""]
    if status == "verified":
        lines.append("The answer passed the fixed input criterion. Its correspondence to the question needs human review.")
    elif status == "conditional":
        lines.append("The certificate passed a proposed rule. Semantic approval and a separate pinned run are pending.")
    else:
        if "findings" in result:
            lines.append("No answer was certified for the central question. See the inventory for independently checked subcases.")
        else:
            lines.append("No answer was certified. The task inventory was checked. This outcome does not establish impossibility.")
    if mode == "research":
        lines.extend(["", "## Hypothesis history", ""])
        for n in [*root["prior"], root]:
            lines.append(f'- **{n["id"]}** · {inline(n.get("hypothesis", "No proposal"))} '
                         f'({n["status"]}) — {outcome_text(n)}')
            if n.get("hypothesis_timing") == "co_proposed":
                lines.append("  - Exploratory test. The hypothesis and candidate were proposed together.")
            if "unverified_candidate" in n:
                lines.append("  - The task report retains an unverified candidate for further work.")
        lines.extend(["", "Failure to solve the task does not by itself refute the proposed hypothesis."])
        if "claims" in root:
            lines.extend(["", "Prediction check on the selected witness · " +
                          inline(root["claims"].get("hypothesis", "untested")) +
                          ". A task certificate alone cannot establish the hypothesis."])
    if "findings" in result:
        lines.extend(["", "[Checked witnesses and reviewed methods](results/findings.json) · "
                      f"Root outcome remains {inline(status)}. Recheck with `python -m marr findings {path}/results`."])
    if usage.get("reused"):
        lines.extend(["", "This run rechecked existing witnesses. See each task report for its source. "
                      "Omit archive imports to request fresh construction."])
    lines.extend(["", "## Task reports and artifacts", "", task_index(result),
                  "", "## Evidence and reproduction", "", usage_text(usage), "",
                  "[Input](problem.json) · [Run record](results/report.json) · [Events](results/events.jsonl)",
                  "", f'Canonical input SHA-256 `{digest(encode(data).encode())}`'])
    if success:
        proof = root["attempts"][-1]
        lines.extend(["", f'[Certificate](results/{proof["file"]}) · SHA-256 `{proof["sha256"]}`',
                      "", "### Boundary checks", ""])
        for probe in root["audits"][-1]["probes"]:
            outcome = "Accepted after review" if probe["passed"] else "Rejected"
            lines.append(f'- {inline(probe["reason"])} **{outcome}.**')
        lines.extend(["", "Replay checks the accepted path and the task inventory. Inspect earlier trials separately.",
                      "", "```sh", f"python -m marr replay {path}/problem.json {path}/results", "```"])
    if settings["backend"] == "study":
        require(usage["api_calls"] == 0 and usage["total_tokens"] == 0, "Unexpected program accounting")
        if mode != "research":
            require(legacy_fingerprints(directory) == settings.get("programs"), "Study programs changed")
            lines.extend(["", "Archived run. Use the original revision to repeat the historical protocol."])
            return "\n".join(lines) + "\n"
        programs = Programs(directory)
        require(programs.fingerprints == settings.get("programs"), "Study programs changed")
        web_flag = ""
        if "web" in settings:
            web_flag = '--web-config "$WEB_CONFIG" '
            lines.extend(["", "Set WEB_CONFIG to a reviewed copy of the web policy under settings.web in the "
                          "run record. New searches may incur separate charges and return different records."])
        def source(role):
            script = programs.scripts[role]
            link = script.name if script.parent == programs.directory else f"../../marr/examples/{script.name}"
            return f"[{role.capitalize()}]({link})"
        agent_flag = f'--max-agents {settings["limits"]["max_agents"]} ' if "max_agents" in settings["limits"] else ""
        lines.extend(["", " · ".join(map(source, programs.roles)), "",
                      "Inspect the programs and dependencies before recomputing in a new directory.", "",
                      "```sh", f"python -m marr study {path} {web_flag}{agent_flag}"
                      f'--max-hypotheses {settings["limits"]["max_hypotheses"]} '
                      f'--max-subagents {settings["limits"]["max_subagents"]} --out runs/{directory.name}', "```"])
    else:
        lines.extend(["", "Consult the run record for models, budgets and decisions. "
                      "Replay does not repeat model calls or attest to the source data."])
    return "\n".join(lines) + "\n"


def pull_request(directory, repo, revision):
    """Produce a portable PR body with links to the contributor's exact GitHub revision."""
    require(re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo)
            and re.fullmatch(r"[0-9a-f]{40}", revision), "Expected owner/repo and a full commit SHA")
    directory = Path(directory)
    require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", directory.name), "Invalid problem slug")
    body = manuscript(directory)
    require(read(directory / "REPORT.md") == body, "Regenerate REPORT.md before requesting review")
    result = json.loads(read(directory / "results/report.json"))
    require(result["version"] in (3, 4, 5) and result.get("mode") == "research",
            "Use a v1 research record or a legacy study with hypothesis history")
    prefix = f"https://github.com/{repo}/blob/{revision}/problems/{directory.name}/"
    def section(name):
        return body.split(f"\n## {name}\n", 1)[1].split("\n## ", 1)[0].strip()
    root = result["root"]
    status = result["status"]
    check = (f'python -m marr replay problems/{directory.name}/problem.json problems/{directory.name}/results'
             if status in ("conditional", "verified", "solved") else f"python -m marr paper problems/{directory.name}")
    inventory = (f" · [Verified work and reviewed methods]({prefix}results/findings.json)"
                 if "findings" in result else "")
    return f"""## {inline(root['goal']['problem'])}

**{result['mode'].capitalize()} · {status}**

{section("Abstract")}

[Read the report]({prefix}REPORT.md) · [Inspect the inputs]({prefix}problem.json) · [Check the run]({prefix}results/report.json){inventory}

## Task reports and artifacts

{links(result["problems"], prefix + "results/") if result["version"] == 5 else task_index(result, prefix + "results/")}

## Method

{section("Method")}

## What needs review

{section("Limitations")}

Please check the criterion, the independent method and the source material before deciding whether to integrate this work.

## Reproduce the check

Check out `{revision}` and inspect the code first.

```sh
{check}
```

{usage_text(result['usage'])}
"""
