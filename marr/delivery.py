"""Fit decision evidence to the working window and the actual provider envelope."""

import base64
import json

from .kernel import encode


def page(key, offset, size, part):
    info = dict(id=key, offset=offset, size=size, next_offset=offset+len(part))
    try:
        return dict(info, text=part.decode())
    except UnicodeDecodeError:
        return dict(info, base64=base64.b64encode(part).decode())


def unpack(item):
    return item["text"].encode() if "text" in item else base64.b64decode(item["base64"], validate=True)


def deliver(ctx, blobs, nodes, window, fits):
    """Prefer the explicit request, its recent context, the failed field, then useful witnesses.

    The window counts source bytes. The admission check also includes JSON escaping,
    instructions, provider metadata and output. Leave a reference when an object cannot fit.
    """
    history = ctx.pop("previous_resources", [])
    rejected = ctx.pop("rejected_id", None)
    if rejected:
        ctx["rejected"] = {"read": rejected, "bytes": len(blobs[rejected])}
    current = ctx.get("resource")
    if current:
        part = unpack(current)[:window]
        while True:
            ctx["resource"] = page(current["id"], current["offset"], current["size"], part)
            if fits() or len(part) <= 1:
                break
            part = part[:len(part)//2]
        window -= len(part)
        # A checkpoint from the original v1 reader may contain only a pending tail.
        start = current["offset"]
        if "next_offset" not in current and 0 < start <= window and current["id"] in blobs:
            raw = blobs[current["id"]]
            history = [page(current["id"], 0, len(raw), raw[:start])]
        for item in history:
            size = len(unpack(item))
            if not size or size > window or item == ctx["resource"]:
                continue
            previous = ctx.setdefault("previous_resources", [])
            previous.append(item)
            if not fits():
                previous.pop()
                break
            window -= size
        if not ctx.get("previous_resources"):
            ctx.pop("previous_resources", None)

    def include(record, field, value, size):
        nonlocal window
        if size > window:
            return
        pointer = record[field]
        record[field] = value
        if fits():
            window -= size
        else:
            record[field] = pointer

    # Explicit reads already provide the requested data. Never send a second copy.
    reading = {item["id"] for item in ctx.get("previous_resources", [])}
    if current:
        reading.add(current["id"])
    if rejected and rejected not in reading and len(blobs[rejected]) <= window:
        include(ctx, "rejected", json.loads(blobs[rejected]), len(blobs[rejected]))
    for field in ("candidate", "target_candidate"):
        if field in ctx:
            record = ctx[field]
            key = record["evidence_id"]
            raw = blobs[key]
            if key not in reading and len(raw) <= window:
                include(record, "evidence", json.loads(raw), len(raw))
    for row in ctx["dependencies"]:
        if "answer" in row and row["id"] not in reading:
            value = nodes[row["id"]]["answer"]
            include(row, "answer", value, len(encode(value)))
