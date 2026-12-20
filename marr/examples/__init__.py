"""Step-zero programs for the exact public inputs that predate hypothesis generation."""

import json
from pathlib import Path

from ..kernel import encode, require
from ..proof import digest


def hypothesis_program(directory):
    local = directory / "hypothesizer.py"
    if local.exists():
        return local
    # Keep published studies immutable and never guess a hypothesis for a new question.
    known = {
        "c600e94782f470090c184d88bc3f41b3f85687f870566ef8bd8eaa8cd21aaf8e": "census.py",
        "ffc8e14add6d6f34fd73a250d375e1f0e7ea5cb01b2c5640cfdd510f0feeef67": "metro.py",
        "aec18e2f6e199d6d9a3b9c03a47c6d4cb22e15be3a19292996566d77ded71c88": "hours.py",
    }
    source = json.loads((directory / "problem.json").read_text(encoding="utf-8"))
    key = digest(encode(source).encode())
    require(key in known, "A local research study needs hypothesizer.py for step zero")
    return Path(__file__).with_name(known[key])
