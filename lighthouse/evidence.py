"""Budgeted public discovery and an explicit, conservative prior-evidence policy."""

import html
import json
import os
import re
import urllib.parse
import urllib.request

from . import __version__
from .chat import NoRedirect
from .kernel import require

SEARCH_ROLES = {"hypothesizer", "director", "planner", "builder"}
CONSENSUS = re.compile(
    r"\b(consensus|consensual|scientific agreement|accepted by|unanimous\w*|"
    r"resolution|systematic review|meta-analysis|guideline[s]?|adopted by|standardized|"
    r"consenso|resoluci[oó]n|revisi[oó]n sistem[aá]tica)\b", re.I)


def plain(value, limit=1400):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", str(value))).split())[:limit]


def sources(provider, response, number):
    items = (response["message"]["items"] if provider == "crossref"
             else response.get("web", {}).get("results", []))
    records = []
    for i, row in enumerate(items[:6], 1):
        if provider == "crossref":
            doi = row.get("DOI", "").lower()
            if not re.fullmatch(r"10\.\d{4,9}/\S+", doi) or not row.get("title"):
                continue
            url = "https://doi.org/" + urllib.parse.quote(doi, safe="/")
            authority = plain(row.get("publisher", ""), 160)
            title, summary = row["title"][0], row.get("abstract", "")
            warning = bool(row.get("update-to") or row.get("updated-by") or
                           row.get("type") in ("posted-content", "peer-review"))
        else:
            url = row.get("url", "")
            parsed = urllib.parse.urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                continue
            authority = parsed.hostname
            title, summary = row.get("title", ""), row.get("description", "")
            warning = False
        title, summary = plain(title, 240), plain(summary)
        warning = warning or bool(re.search(r"\b(retract\w*|withdrawn|expression of concern)\b", title, re.I))
        records.append({"id": f"S{number}.{i}", "url": url, "authority": authority,
                        "title": title, "summary": summary, "warning": warning})
    return records


class Discovery:
    def __init__(self, settings):
        require(type(settings) is dict and set(settings) <= {"provider", "max_searches", "trusted", "key_env"},
                "Invalid web settings")
        self.provider = settings.get("provider", "off")
        require(self.provider in ("off", "crossref", "brave"), "Unknown search provider")
        self.limit = settings.get("max_searches", 4)
        require(type(self.limit) is int and 0 <= self.limit <= 50, "Invalid search budget")
        registry = settings.get("trusted", {})
        require(type(registry) is dict and all(type(k) is str and k.strip() and type(v) is str
                                              and v.strip() for k, v in registry.items()),
                "Trusted sources must map exact publishers or hosts to organization IDs")
        self.trusted = {k.casefold(): v.strip().casefold() for k, v in registry.items()}
        self.used = 0
        self.key = None
        if self.provider == "brave":
            self.key = os.getenv(settings.get("key_env", "BRAVE_SEARCH_API_KEY"))
            require(self.key, "Missing Brave Search API key")

    def reserve(self, query):
        require(self.provider != "off" and self.used < self.limit, "Search allowance exhausted")
        require(type(query) is str and 0 < len(query.strip()) <= 300, "Invalid search query")
        self.used += 1
        return self.used

    def fetch(self, query, number):
        headers = {"Accept": "application/json", "User-Agent": f"Lighthouse-Research/{__version__}"}
        if self.provider == "crossref":
            base = "https://api.crossref.org/works"
            args = {"query.bibliographic": query, "rows": 6}
            if re.fullmatch(r"10\.\d{4,9}/\S+", query):
                base += "/" + urllib.parse.quote(query, safe="/")
                args = {}
        else:
            base = "https://api.search.brave.com/res/v1/web/search"
            args = {"q": query, "count": 6, "text_decorations": "false"}
            headers["X-Subscription-Token"] = self.key
        request = urllib.request.Request(base + ("?" + urllib.parse.urlencode(args) if args else ""), headers=headers)
        try:
            with urllib.request.build_opener(NoRedirect).open(request, timeout=12) as response:
                raw = response.read(3_000_001)
            if len(raw) > 3_000_000:
                return {"error": "Result exceeded the download limit", "items": []}
            data = json.loads(raw)
            if not args:
                data = {"message": {"items": [data["message"]]}}
            return {"items": sources(self.provider, data, number)}
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            return {"error": "Search unavailable or malformed result", "items": []}

    def assess(self, proposal, results):
        """Eligibility is based on retrieved records, never on an agent's self-rating."""
        require(type(proposal) is dict and set(proposal) == {"claim", "consensus", "support"}
                and all(type(v) is str and 0 < len(v.strip()) <= 2000 for v in proposal.values()),
                "Expected claim and two retrieved reference IDs")
        index = {entry["id"]: entry for group in results for entry in group["items"]}
        refs = [index[k] for k in (proposal["consensus"], proposal["support"]) if k in index]
        record = {"claim": proposal["claim"], "references": refs, "score": 0, "confidence": "unconfirmed"}
        if not refs or any(r["warning"] for r in refs):
            record["reason"] = "Source missing or flagged"
            return record
        record["score"] = 1
        orgs = {self.trusted.get(r["authority"].casefold()) for r in refs}
        if (len(orgs) < 2 or None in orgs or refs[0]["url"] == refs[1]["url"]
                or refs[0]["title"].casefold() == refs[1]["title"].casefold()):
            record["reason"] = "Two distinct trusted organizations must corroborate this result"
        elif any(len(r["summary"]) < 80 for r in refs):
            record["reason"] = "Insufficient text to review the claim"
        elif not CONSENSUS.search(refs[0]["title"] + " " + refs[0]["summary"]):
            record["reason"] = "No explicit consensus or synthesis signal in the first reference"
        else:
            record.update(score=2, confidence="candidate", reason="Independent assessment required")
        return record


def assess_review(record, verdict):
    require(record["score"] == 2, "Candidate is not eligible for review")
    checks = ("accept", "scope_matches", "consensus", "independent_support", "no_conflict")
    accepted = all(verdict.get(key) is True for key in checks)
    reason = verdict.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        accepted, reason = False, "Missing independent rationale"
    for source, field in zip(record["references"], ("consensus_excerpt", "support_excerpt")):
        quote = verdict.get(field)
        if (type(quote) is not str or not 16 <= len(quote.strip()) <= 260
                or quote.strip() not in (source["title"] + " " + source["summary"])):
            if accepted:
                reason = "A supporting quotation could not be matched to a retrieved source"
            accepted = False
        else:
            source["excerpt"] = quote.strip()
    record["reason"] = reason[:2000]
    record["checks"] = {key: verdict.get(key) is True for key in checks}
    if accepted:
        record.update(score=3, confidence="high")
