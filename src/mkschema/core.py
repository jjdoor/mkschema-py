"""mkschema core — pure JSON Schema inference from samples. No fs, no network.

`infer` turns one JSON value into a schema node; `merge` combines two nodes;
`generate` reduces many samples into one JSON Schema (draft 2020-12). Feeding
multiple samples is the point: a key present in *every* sample is `required`, a
key in only some is optional, and differing types are unioned — so the schema
fits real data instead of over-fitting one example.

Mirrors the Node build byte-for-byte (same key order, same inference).
"""

import re

DRAFT = "https://json-schema.org/draft/2020-12/schema"

# String formats, tried in order; ASCII digit classes so both builds agree.
# `\Z` (absolute end), not `$`, to match JS `$` semantics — Python `$` also matches
# before a trailing newline, which a JSON `\n`-escaped value could contain.
_FORMATS = [
    ("date-time", re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:[Zz]|[+-][0-9]{2}:?[0-9]{2})?\Z")),
    ("date", re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")),
    ("uuid", re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\Z")),
    ("uri", re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*://\S+\Z")),  # before email: URI with userinfo isn't an email
    ("email", re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+\Z")),
    ("ipv4", re.compile(r"^(?:[0-9]{1,3}\.){3}[0-9]{1,3}\Z")),
]


def infer_type(v):
    """JSON type of a value. Numbers are classified by VALUE — 5.0 is an integer —
    so the Python and Node builds agree."""
    if v is None:
        return "null"
    if isinstance(v, bool):  # bool before int (bool is a subclass of int)
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "integer" if v.is_integer() else "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    return "object"


def infer_format(s):
    for name, rx in _FORMATS:
        if rx.match(s):
            return name
    return None


def infer(v):
    """Infer a schema node from a single JSON value."""
    t = infer_type(v)
    if t == "object":
        keys = sorted(v.keys())
        node = {"type": "object", "properties": {k: infer(v[k]) for k in keys}}
        if keys:
            node["required"] = list(keys)
        return node
    if t == "array":
        if not v:
            return {"type": "array"}
        return {"type": "array", "items": merge_all([infer(e) for e in v])}
    if t == "string":
        fmt = infer_format(v)
        return {"type": "string", "format": fmt} if fmt else {"type": "string"}
    return {"type": t}


def _type_set(node):
    return list(node["type"]) if isinstance(node["type"], list) else [node["type"]]


def merge(a, b):
    """Merge two schema nodes (objects union props & intersect required; arrays
    merge items; integer+number → number; mixed types → sorted type array)."""
    s = set(_type_set(a)) | set(_type_set(b))
    if "integer" in s and "number" in s:
        s.discard("integer")
    types = sorted(s)

    if len(types) == 1:
        t = types[0]
        if t == "object":
            a_props, b_props = a.get("properties", {}), b.get("properties", {})
            keys = sorted(set(a_props) | set(b_props))
            properties = {}
            for k in keys:
                if k in a_props and k in b_props:
                    properties[k] = merge(a_props[k], b_props[k])
                else:
                    properties[k] = a_props[k] if k in a_props else b_props[k]
            a_req, b_req = a.get("required", []), b.get("required", [])
            required = sorted(k for k in a_req if k in b_req)
            node = {"type": "object", "properties": properties}
            if required:
                node["required"] = required
            return node
        if t == "array":
            node = {"type": "array"}
            if a.get("items") is not None and b.get("items") is not None:
                node["items"] = merge(a["items"], b["items"])
            elif a.get("items") is not None or b.get("items") is not None:
                node["items"] = a.get("items") if a.get("items") is not None else b.get("items")
            return node
        if t == "string":
            node = {"type": "string"}
            if a.get("format") and a.get("format") == b.get("format"):
                node["format"] = a["format"]
            return node
        return {"type": t}
    return {"type": types}


def merge_all(nodes):
    acc = None
    for n in nodes:
        acc = n if acc is None else merge(acc, n)
    return acc


def generate(samples, title=None, id=None):
    """Generate a JSON Schema (draft 2020-12) from one or more sample values."""
    node = merge_all([infer(s) for s in samples])
    schema = {"$schema": DRAFT}
    if id:
        schema["$id"] = id
    if title:
        schema["title"] = title
    schema.update(node)
    return schema
