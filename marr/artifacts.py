"""Untrusted attachments are data. Never use an agent-supplied path or execute a file."""

import base64
import re

from .kernel import require
from .proof import digest

# Old task reports still refer to attachments by their original producer.
OWNERS = {"researcher", "verifier", "hypothesizer", "director", "planner", "builder", "adversary", "reviewer"}
MAX_FILE = 256 * 1024
MAX_RUN = 16 * 1024 * 1024
MAX_FILES = 16
DEVICE = re.compile(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])", re.I)


def filename(name):
    require(type(name) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", name)
            and not name.endswith(".") and not DEVICE.fullmatch(name.split(".")[0]),
            "Expected a portable artifact filename without directories")
    return name


def relative(record):
    agent = record["agent"]
    require(type(agent) is str and re.fullmatch(r"[a-z]+-[1-9][0-9]{0,5}", agent)
            and agent.split("-")[0] in OWNERS, "Invalid attachment owner")
    return "artifacts/" + agent + "/" + filename(record["name"])


class Attachments:
    """Stage a complete reply atomically. The task hierarchy is known after retries finish."""

    def __init__(self):
        self.files = {}
        self.total = 0

    def capture(self, node, agent, items):
        self.commit(node, self.stage(agent, items))

    def stage(self, agent, items):
        require(type(items) is list and len(items) <= MAX_FILES, "Invalid artifact list")
        staged, seen, records = {}, set(), []
        total = self.total
        for item in items:
            require(type(item) is dict and set(item) in ({"name", "text"}, {"name", "base64"}),
                    "Supply a name and either text or base64")
            name = filename(item["name"])
            require(name.lower() not in seen, "Duplicate artifact in one reply")
            seen.add(name.lower())
            field = "text" if "text" in item else "base64"
            require(type(item[field]) is str, "Invalid artifact content")
            raw = (item["text"].encode("utf-8") if field == "text"
                   else base64.b64decode(item["base64"], validate=True))
            total += len(raw)
            require(len(raw) <= MAX_FILE and total <= MAX_RUN, "Artifact byte limit exceeded")
            record = {"agent": agent, "name": name, "size": len(raw), "sha256": digest(raw)}
            staged[relative(record)] = raw
            records.append(record)
        return staged, records, total

    def commit(self, node, batch):
        staged, records, total = batch
        self.files.update(staged)
        self.total = total
        node["artifacts"].extend(records)
