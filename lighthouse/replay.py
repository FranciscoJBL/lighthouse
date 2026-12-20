"""Offline replay. Report JSON is data and cannot supply commands or file paths."""

import json
from pathlib import Path
from .config import goal
from .coordination import fingerprint, target_id
from .engine import meta_target, payload
from .kernel import contract, encode, require
from .proof import Compiler, Verifier, digest, proof_path, render
from .tree import check_tree


def replay(source, directory, *, _record=None):
    directory = Path(directory)
    result = _record if _record is not None else json.loads((directory / "report.json").read_text(encoding="utf-8"))
    source = goal(source)
    anchored = "contract" in source
    state = "verified" if anchored else "conditional"
    require(result["version"] in (2, 3, 4) and result["status"] == state, "Incomplete report or invalid state")
    require(result["basis"] == ("input" if anchored else "proposed"), "Inconsistent provenance")
    root = result["root"]
    require(encode(root["goal"]) == encode(source), "Input problem changed")
    if result["version"] >= 3:
        check_tree(result, directory)
    verifier, visited = Verifier(), []

    def walk(n, name, level):
        root_node = name == "R"
        if result["version"] >= 3:
            # The tree check derives every ID including hypothesis suffixes.
            name = n["id"]
        require(name == n["id"] and level == n["level"] and n["status"] == "verified",
                f"Invalid node at {name}")
        spec = contract(n["contract"], level)
        require(n["audits"] and n["audits"][-1]["cleared"] is True
                and encode(n["audits"][-1]["contract"]) == encode(spec), "Missing final adversarial audit")
        for audit in n["audits"]:
            contract(audit["contract"], level)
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
                if "regression" in probe and audit["cleared"] and not accepted:
                    require(diagnostic.startswith(("Failed clause:", "Case ")), "Inconclusive regression")
                if accepted and audit["cleared"]:
                    require(probe["legitimate"] is True, "Unresolved counterexample")
        if "contract" in n["goal"]:
            require(root_node and n["origin"] == "input" and n["meta"] is None
                    and encode(source["contract"]) == encode(spec), "Pinned contract changed")
        elif n["meta"] is not None:
            require(n["origin"] == "meta" and encode(n["meta"]["answer"]) == encode(spec),
                    f"Contract does not match the meta-task at {name}")
            require(encode(n["meta"]["goal"]) == encode(meta_target(n["goal"], n["obstacle"])),
                    "Meta-task targets a different problem")
            walk(n["meta"], name + ".M", level + 1)
        else:
            require(n["origin"] == "director", "Missing contract origin")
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

    walk(root, "R", 0)
    return {"status": state, "certificates": visited, "answer": root["answer"]}


def pin(source, directory, destination):
    """Export the proposed contract for review before a separate run."""
    replay(source, directory)
    report = json.loads((Path(directory) / "report.json").read_text(encoding="utf-8"))
    pinned = {**source, "contract": report["root"]["contract"]}
    with Path(destination).open("x", encoding="utf-8") as file:
        json.dump(pinned, file, ensure_ascii=False, indent=2)
        file.write("\n")
