"""Compare two pinned MARR trees using only local Python programs."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from analysis import report

HERE = Path(__file__).resolve().parent
# Git tree IDs, independent of the working directory and merge strategy.
TREES = {"0.5.0": "2cc37640b3edcc49ac0eec6e1450b239b5f19773",
         "0.6.0": "bbc8b94eb3a35e7484b1f8c89fddebdbebd3c9c8",
         "problems": "891881b4b52e4d7c8cfd4e2d2faa666824391a3c"}


def extract(tree, folder):
    proc = subprocess.run(["git", "--no-replace-objects", "archive", "--format=zip", tree],
                          cwd=HERE.parent, capture_output=True)
    if proc.returncode:
        raise SystemExit(f"Missing Git tree {tree}. See evaluation/README.md for fetch instructions.")
    with ZipFile(BytesIO(proc.stdout)) as archive:
        archive.extractall(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New run directory")
    parser.add_argument("--full", action="store_true", help="Add the three Build studies (needs pytz 2026.6)")
    args = parser.parse_args()
    suite = "full" if args.full else "metro"
    out = args.out.resolve()
    rows = []
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        extract(TREES["problems"], root / "problems")
        # The pinned trees use relative imports. Load each in isolation under the current module name.
        for version in ("0.5.0", "0.6.0"):
            extract(TREES[version], root / version / "marr")
        out.mkdir(parents=True, exist_ok=False)
        with (out / "rows.jsonl").open("x", encoding="utf-8") as log:
            for version in ("0.5.0", "0.6.0"):
                print(f"Running MARR {version} ({suite})", flush=True)
                cmd = [sys.executable, "-I", "-B", HERE / "worker.py", root / version,
                       root / "problems", out, suite]
                with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, encoding="utf-8") as worker:
                    for line in worker.stdout:
                        row = json.loads(line)
                        if row["version"] != version:
                            raise ValueError("Unexpected engine version")
                        rows.append(row)
                        log.write(line)
                        log.flush()
                    if worker.wait():
                        raise SystemExit(f"Run interrupted. Inspect partial evidence in {out}")
    markdown, effects = report(rows, args.full)
    (out / "results.json").write_text(json.dumps({"trees": TREES, "suite": suite, "runs": rows,
        "contrasts": effects}, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (out / "RESULTS.md").write_text(markdown, encoding="utf-8")
    print(f"Checked {len(rows)} runs. See {out / 'RESULTS.md'}")


if __name__ == "__main__":
    main()
