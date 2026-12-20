"""Local review gate. This command checks a branch and never publishes or merges."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from .kernel import require
from .observe import PRIVATE_DIRS
from .paper import manuscript


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def check(base):
    branch = git("branch", "--show-current")
    require(re.fullmatch(r"research/[a-z0-9]+(?:-[a-z0-9]+)*", branch), "Use research/<slug>")
    folder = Path("problems") / branch.partition("/")[2]
    require(not git("status", "--porcelain"), "Commit local changes first")
    changed = git("diff", "--name-only", base + "...HEAD").splitlines()
    require(changed and all(f.startswith(folder.as_posix() + "/") for f in changed),
            "A research PR must contain exactly one study directory")
    result = json.loads((folder / "results/report.json").read_text(encoding="utf-8"))
    require(result["version"] in (3, 4) and result.get("mode") == "research",
            "New submissions require a research run with a hypothesis history")
    tracked = set(git("ls-files", "--", folder.as_posix()).splitlines())
    require(not any(PRIVATE_DIRS.intersection(Path(f).parts) for f in tracked), "Private trace must stay local")
    for path in (folder / "results").rglob("*"):
        if PRIVATE_DIRS.intersection(path.parts):
            continue
        require(not path.is_symlink() and (path.is_dir() or path.as_posix() in tracked),
                f"Untracked or linked evidence at {path}")
    require((folder / "REPORT.md").read_text(encoding="utf-8") == manuscript(folder),
            "Rebuild REPORT.md from the current analysis and evidence")
    return {"branch": branch, "report": str(folder / "REPORT.md"), "files": len(changed)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="origin/main")
    print(json.dumps(check(parser.parse_args().base)))
