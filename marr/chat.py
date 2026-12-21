"""Stateless JSON chat client with instructions scoped to the current decision."""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from .kernel import encode, require
from .decisions import guidance


class BadResponse(RuntimeError):
    pass


def decode_reply(text):
    """Remove a single unambiguous outer fence. Never infer values or choose between objects."""
    if not isinstance(text, str):
        raise BadResponse("Expected JSON text")
    fence = re.fullmatch(r"\s*```(?:json)?\s*\n(.*?)\n\s*```\s*", text, re.I | re.S)

    def distinct(items):
        result = dict(items)
        if len(result) != len(items):
            raise BadResponse("Duplicate JSON key")
        return result

    try:
        result = json.loads(fence[1] if fence else text, object_pairs_hook=distinct)
        if type(result) is not dict:
            raise BadResponse("Expected one JSON object")
        encode(result)  # Reject non-finite numbers, including overflowing exponents.
        return result
    except json.JSONDecodeError as exc:
        raise BadResponse(f"Invalid JSON at line {exc.lineno}, column {exc.colno}. {exc.msg}") from exc
    except (ValueError, RecursionError) as exc:
        raise BadResponse("Expected one valid JSON object") from exc


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Chat:
    def __init__(self, cfg):
        self.endpoint = cfg.get("endpoint", "")
        url = urllib.parse.urlsplit(self.endpoint)
        require(bool(url.hostname) and not url.username and not url.password and not url.query
                and not url.fragment and (url.scheme == "https" or (url.scheme == "http" and
                url.hostname in ("localhost", "127.0.0.1", "::1"))), "Invalid provider URL")
        key_env = cfg.get("key_env")
        self.key = os.getenv(key_env) if key_env else None
        require(not key_env or self.key, "Provider key environment variable is missing")
        self.timeout = cfg["limits"]["request_seconds"]
        self.output = cfg["limits"]["max_output_tokens"]

    def prepare(self, role, model, ctx):
        instruction = guidance(role, ctx)
        return {"model": model, "max_completion_tokens": self.output, "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": encode(ctx)}]}

    def send(self, body):
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        request = urllib.request.Request(self.endpoint, data=encode(body).encode(), headers=headers)
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=self.timeout) as res:
                raw = res.read(2_000_001)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Provider HTTP {exc.code}") from None
        except OSError:
            raise RuntimeError("Provider unavailable or connection failed") from None
        if len(raw) > 2_000_000:
            raise RuntimeError("Oversized provider response")
        envelope = json.loads(raw)
        require(type(envelope) is dict, "Invalid provider response")
        return envelope

    @staticmethod
    def parse(envelope):
        try:
            return decode_reply(envelope["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise BadResponse("Expected a JSON object in choices[0].message.content") from exc
