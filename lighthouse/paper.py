"""Bind the editorial narrative to a replayed evidence bundle without running study programs."""

import json
from pathlib import Path

from .kernel import encode, require
from .proof import digest
from .replay import replay
from .study import Programs


def read(path):
    return path.read_text(encoding="utf-8")


def manuscript(directory):
    directory = Path(directory)
    data = json.loads(read(directory / "problem.json"))
    src = directory / "results"
    receipt = replay(data, src)
    result = json.loads(read(src / "report.json"))
    require(receipt["status"] == "verified", "An editorial submission needs a pinned criterion")
    programs = Programs(directory)
    require(programs.fingerprints == result["settings"].get("programs"), "Study programs differ from the recorded run")
    notes = read(directory / "analysis.md").strip()
    for section in ("Abstract", "Method", "Results", "Limitations", "Sources"):
        require(f"\n## {section}\n" in notes, f"Missing editorial section {section}")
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
python -m lighthouse replay {prefix}/problem.json {prefix}/results
python -m lighthouse study {prefix} --out runs/{directory.name}
```

The study used {usage['subagents']} local role invocations, zero model API calls and zero billed model tokens. This count excludes research design, writing and editorial work. The certificate checks the mathematical statement against the supplied input. Source selection, transcription and interpretation remain subject to human review.

[Evidence](results/report.json) · [Event log](results/events.jsonl) · [Executable certificate](results/{code}) · [Adversary](adversary.py) · [Builder](builder.py) · [Reviewer](reviewer.py)

| Reproducibility identifier | SHA-256 |
| --- | --- |
| Canonical input | `{ident}` |
| Executable certificate | `{proof_hash}` |
"""
