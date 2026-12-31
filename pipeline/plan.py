"""Validate queue settings separately from the native crawler's selector checks."""

from decimal import Decimal, InvalidOperation
import json
import math
import re
from urllib.parse import urlsplit

MAX_BODY = 8 * 1024 * 1024
MAX_ROWS = 10000


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON member")
    return obj


def invalid_number(value):
    raise ValueError("invalid JSON number")


class PrecisionError(ValueError):
    """A decimal would change value when the pipeline writes JSON."""


def decimal_number(token):
    value = float(token)
    # Compare decimal values, not spellings. 29.00 can become 29.0, but
    # rounding away even one cent can turn conflicting records into repeats.
    try:
        if math.isfinite(value) and Decimal(str(value)) == Decimal(token):
            return value
    except InvalidOperation:
        pass  # An exponent can be outside Decimal's representable range.
    raise PrecisionError("JSON number would lose precision. Use a text field for exact values.")


def decode(raw):
    text = raw if isinstance(raw, str) else raw.decode()
    return json.loads(text, object_pairs_hook=unique, parse_constant=invalid_number, parse_float=decimal_number)


def members(obj, names):
    if not isinstance(obj, dict) or obj.keys() - set(names.split()):
        raise ValueError(f"expected object with fields drawn from {names}")
    return obj


def integer(n, low, high):
    if type(n) is not int or not low <= n <= high:
        raise ValueError(f"expected integer between {low} and {high}")
    return n


def normalize(url):
    if (not isinstance(url, str) or len(url.encode()) > 8192 or
            any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in url)):
        raise ValueError("invalid URL")
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname or
            parts.username is not None or not parts.hostname.isascii() or
            "%" in parts.hostname or parts.port == 0):
        raise ValueError("expected HTTP(S) URL with ASCII host and no credentials")
    host = parts.hostname
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    if port and port != (443 if parts.scheme == "https" else 80):
        host += f":{port}"
    origin = f"{parts.scheme}://{host}"
    query = "?" + parts.query if "?" in url.split("#")[0] else ""
    return origin, origin + (parts.path or "/") + query


def read_json(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        raise ValueError("plan exceeds 8 MiB")
    return decode(raw)


def load_plan(path):
    plan = members(read_json(path), "schema seeds stages crawl per_origin lease_seconds max_attempts")
    seeds = plan.pop("seeds", None)
    validate_settings(plan)
    return plan, seed_rows(seeds)


def validate_settings(plan):
    members(plan, "schema stages crawl per_origin lease_seconds max_attempts")
    defaults = {"per_origin": (1, 16), "lease_seconds": (30, 3600), "max_attempts": (3, 10)}
    for name, (default, limit) in defaults.items():
        integer(plan.setdefault(name, default), 3 if name == "lease_seconds" else 1, limit)
    crawl = members(plan.setdefault("crawl", {}),
                    "depth limit delay_ms timeout_ms retries follow follow_attr auto_throttle")
    ranges = {"depth": (0, 32), "limit": (1, 1000), "delay_ms": (0, 60000),
              "timeout_ms": (1, 120000), "retries": (0, 5)}
    for name in ranges.keys() & crawl.keys():
        integer(crawl[name], *ranges[name])
    if not isinstance(crawl.get("follow", ""), str) or type(crawl.get("auto_throttle", False)) is not bool:
        raise ValueError("follow must be a selector and auto_throttle must be a boolean")
    if "follow_attr" in crawl:
        attr = crawl["follow_attr"]
        if not (crawl.get("follow", "").strip() and isinstance(attr, str)
                and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.-]{0,127}", attr)):
            raise ValueError("follow_attr requires a selector in follow and a valid attribute name")
    schema = members(plan.get("schema"), "rows fields key")
    fields = schema.get("fields")
    if not isinstance(fields, list) or not 1 <= len(fields) <= 64:
        raise ValueError("expected 1 to 64 schema fields")
    names = set()
    for field in fields:
        members(field, "name css xpath type witness attr required")
        name = field.get("name")
        if not isinstance(name, str) or not name or name in names:
            raise ValueError("expected distinct field names")
        names.add(name)
    if schema.get("key") not in names:
        raise ValueError("schema must specify a key field")
    stages = plan.setdefault("stages", [])
    if not isinstance(stages, list) or len(stages) > 32:
        raise ValueError("expected a list of at most 32 stages")
    for stage in stages:
        members(stage, "op field equals")
        op = stage.get("op")
        if (op not in ("keep", "lower", "upper", "strip") or stage.get("field") not in names
                or ("equals" in stage) != (op == "keep")):
            raise ValueError("expected a known stage and field, with equals only for keep")
    if len(encode(plan)) > 120 * 1024:
        raise ValueError("settings exceed 120 KiB")


def seed_rows(seeds):
    if not isinstance(seeds, list) or not 1 <= len(seeds) <= 100000:
        raise ValueError("expected 1 to 100000 seeds")
    jobs = {}
    for seed in seeds:
        members(seed, "url priority")
        origin, url = normalize(seed.get("url"))
        priority = integer(seed.get("priority", 0), 0, 2**31 - 1)
        if url not in jobs or priority > jobs[url][2]:
            jobs[url] = (url, origin, priority)
    return jobs.values()
