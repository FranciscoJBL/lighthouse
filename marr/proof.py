"""A separate verifier checks compiler output and runs it in a new process."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from .kernel import Invalid, encode, require
from .validation import validate_payload


def render(payload):
    raw = encode(payload)
    require(len(raw) <= 512000, "Certificate too large")
    base = Path(__file__).with_name("kernel.py").read_text(encoding="utf-8")
    if validate_payload(payload):
        base += "\n" + Path(__file__).with_name("validation.py").read_text(encoding="utf-8")
        base += "\nverify = verify_extended\n"
    # Keep the entire payload in one quoted string literal.
    return (base + "\n\nPAYLOAD = json.loads(" + repr(raw) + ")\n"
            "if __name__ == '__main__':\n"
            "    result = verify(PAYLOAD)\n"
            "    print(encode(result))\n"
            "    raise SystemExit(0 if result['accepted'] else 1)\n").encode("utf-8")


class Compiler:
    def build(self, payload):
        code = render(payload)
        compile(code, "certificate.py", "exec")
        return code


def digest(code):
    return hashlib.sha256(code).hexdigest()


def proof_path(name, attempt):
    key = name if len(name) <= 200 else digest(name.encode())
    return f"proofs/{key}-{attempt}.py"


class Verifier:
    def check(self, payload, code, timeout=5):
        # Rebuild from data before executing any bytes supplied by a report.
        if render(payload) != code:
            return False, "Code does not match contract and answer"
        try:
            proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-"], input=code,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, "Certificate verification timed out"
        try:
            result = json.loads(proc.stdout)
            if (proc.returncode not in (0, 1)
                    or result["accepted"] is not (proc.returncode == 0)):
                raise Invalid("Inconsistent process result")
            return result["accepted"], result["reason"]
        except (ValueError, KeyError, TypeError) as exc:
            raise RuntimeError("Verifier process returned no verdict") from exc
