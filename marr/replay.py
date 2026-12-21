"""Offline replay. Report JSON is data and cannot supply commands or file paths."""

import json
from pathlib import Path
from .config import goal
from .coordination import fingerprint, hex_id, obligation, target_id
from .kernel import encode, require
from .validation import method
from .proof import Compiler, Verifier, digest, proof_path, render
from .tree import check_tree, entries, findings, support


def replay(source, directory):
    directory = Path(directory)
    result = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    if result["version"] == 5:
        from .archive import inspect
        require(result["status"] == "solved" and encode(goal(source)) == encode(result["root"]["goal"]),
                "Incomplete result or changed problem")
        _, certificates = inspect(result, directory)
        return dict(status="solved", basis=result["root"]["origin"], certificates=certificates,
                    answer=result["root"]["answer"])
    return _complete(source, directory, result)


def meta_target(item, obstacle):
    return {"problem": "Find an executable contract for the given target.",
            "success": "Cover the target criterion and pass the calibration cases.",
            "target": item, "obstacle": obstacle, "data": item["data"]}


def payload(node, answer):
    return {"level": node["level"], "data": node["goal"]["data"],
            "contract": node["contract"], "answer": answer}


def _complete(source, directory, result):
    source = goal(source)
    anchored = "contract" in source
    state = "verified" if anchored else "conditional"
    require(result["version"] in (2, 3, 4) and result["status"] == state, "Incomplete report or invalid state")
    require(result["basis"] == ("input" if anchored else "proposed"), "Inconsistent provenance")
    root = result["root"]
    require(encode(root["goal"]) == encode(source), "Input problem changed")
    return _check(result, directory, partial=False)


def checked_findings(directory):
    """Recheck useful units of work without upgrading an incomplete root."""
    directory = Path(directory)
    result = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    if result["version"] == 5:
        from .archive import inspect
        inspect(result, directory)
        return result, result["findings"]
    if result["status"] in ("conditional", "verified"):
        _complete(result["root"]["goal"], directory, result)
    else:
        require(result["version"] == 4 and "findings" in result and
                result["status"] == result["root"]["status"] in ("failed", "unverifiable", "exhausted", "error"),
                "Incomplete archive requires an indexed research run")
        goal(result["root"]["goal"])
        _check(result, directory, partial=True)
    inventory = findings(result["root"])
    if "findings" not in result:
        require(not inventory["methods"], "Unindexed method")
    return result, inventory


def _check(result, directory, partial):
    root = result["root"]
    if result["version"] >= 3:
        check_tree(result, directory)
    verifier, visited, checked = Verifier(), [], set()
    approvals = {(e["node"], e["stage"], e.get("obligation")) for e in result.get("events", [])
                 if e.get("phase") == "review" and e.get("accepted") is True}

    def check_method(n, name, level):
        spec = method(n["contract"], level)
        require(n["audits"] and n["audits"][-1]["cleared"] is True
                and encode(n["audits"][-1]["contract"]) == encode(spec), "Missing final adversarial audit")
        for audit in n["audits"]:
            method(audit["contract"], level)
            for probe in audit["probes"]:
                if "regression" in probe:
                    require(probe["regression"] == fingerprint([target_id(n), probe["answer"]]),
                            "Regression belongs to a different target")
                test = {**payload(n, probe["answer"]), "contract": audit["contract"]}
                try:
                    code = Compiler().build(test)
                except (ValueError, SyntaxError, TypeError, RecursionError):
                    require(probe["compiled"] is False and not probe["passed"], "Incorrect compile record")
                    require("regression" not in probe or not audit["cleared"], "Uncompiled regression")
                    continue
                require(probe["compiled"] and digest(code) == probe["sha256"], "Changed adversarial probe")
                accepted, diagnostic = verifier.check(test, code)
                require(accepted is probe["passed"], "Adversarial probe outcome changed")
                if not accepted and audit["cleared"]:
                    definite = diagnostic.startswith(("Failed clause:", "Case "))
                    if "regression" in probe:
                        require(definite, "Inconclusive regression")
                    if "validation" in n:
                        require(definite == probe["diagnostic"].startswith(("Failed clause:", "Case ")),
                                "Probe rejection changed")
                if accepted and audit["cleared"]:
                    require(probe["legitimate"] is True, "Unresolved counterexample")
        if "contract" in n["goal"]:
            require(n is root and n["origin"] == "input" and n["meta"] is None
                    and encode(root["goal"]["contract"]) == encode(spec), "Pinned contract changed")
        elif n["meta"] is not None:
            require(n["origin"] == "meta" and encode(n["meta"]["answer"]) == encode(spec),
                    f"Contract does not match the meta-task at {name}")
            require(encode(n["meta"]["goal"]) == encode(meta_target(n["goal"], n["obstacle"])),
                    "Meta-task targets a different problem")
            walk(n["meta"], name + ".M", level + 1)
        elif n["origin"] == "reuse_method":
            link = n["method_source"]
            require(hex_id(link["run"]) and link["run"] in result["imports"]
                    and link["obligation"] == obligation(n), "Invalid method source")
        else:
            require(n["origin"] == "director", "Missing contract origin")
        if n["origin"] == "input":
            require("validation" not in n, "A pinned rule is not a discovered method")
        elif "findings" in result:
            owner = n["meta"]["id"] if n["origin"] == "meta" else name
            record = n.get("validation", {})
            inputs = support(n)
            require(set(record) == {"kind", "status", "obligation", "scope", "dependencies", "assumptions"}
                    and record.get("kind") == spec["kind"] and record.get("status") == "reviewed"
                    and record.get("obligation") == obligation(n) and record.get("scope") == target_id(n)
                    and set(record["dependencies"]) <= set(inputs["dependencies"])
                    and all(c in inputs["assumptions"] for c in record["assumptions"])
                    and (owner, "contract", obligation(n)) in approvals, "Missing independent method review")

    def walk(n, name, level):
        if result["version"] >= 3:
            name = n["id"]
        require(name == n["id"] and level == n["level"] and n["status"] == "verified",
                f"Invalid node at {name}")
        require(name not in checked, "Duplicate proof identity")
        check_method(n, name, level)
        if "findings" in result:
            require((name, "proof", obligation(n)) in approvals, "Missing independent proof review")
        for i, child in enumerate(n["children"], 1):
            goal(child["goal"], child=True)
            walk(child, name + "." + str(i), 0)
        attempts = n["attempts"]
        require(type(attempts) is list and attempts, "Missing attempts")
        for i, att in enumerate(attempts, 1):
            require(att["number"] == i and att["accepted"] is (i == len(attempts)), "Invalid attempt sequence")
            if att["stage"] == "compile":
                require(i < len(attempts), "Missing final compiled proof")
                continue
            relative = proof_path(name, i)
            require(att["file"] == relative, "Certificate path changed")
            code = (directory / relative).read_bytes()
            require(digest(code) == att["sha256"], "File changed " + relative)
            proof = payload(n, att["answer"])
            require(render(proof) == code, "Certificate could not be reproduced: " + relative)
            require(att["stage"] in ("verify", "review"), "Invalid verification stage")
            ok, why = verifier.check(proof, code)
            require(ok == (att["stage"] == "review"), f"{relative} did not reproduce the verdict. {why}")
            visited.append(relative)
        require(encode(n["answer"]) == encode(attempts[-1]["answer"]), "Answer does not match proof")

        checked.add(name)

    if not partial:
        walk(root, "R", 0)
    if result["version"] >= 3:
        # A successful trial can have an unfinished predecessor with completed work of its own.
        for _, _, n, _ in entries(root):
            if n["id"] in checked:
                continue
            if n["status"] == "verified":
                if not n["level"] and n is not root:
                    goal(n["goal"], child=True)
                walk(n, n["id"], n["level"])
            elif "validation" in n:
                check_method(n, n["id"], n["level"])
    if not partial:
        return {"status": result["status"], "certificates": visited, "answer": root["answer"]}


def pin(source, directory, destination):
    """Export the proposed contract for review before a separate run."""
    replay(source, directory)
    report = json.loads((Path(directory) / "report.json").read_text(encoding="utf-8"))
    pinned = {**source, "contract": report["root"]["contract"]}
    with Path(destination).open("x", encoding="utf-8") as file:
        json.dump(pinned, file, ensure_ascii=False, indent=2)
        file.write("\n")
