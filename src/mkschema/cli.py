"""mkschema command-line interface."""

import json
import re
import sys

from . import core

VERSION = "0.1.0"

HELP = """mkschema — generate a JSON Schema from sample JSON. Feed several samples to merge.

Usage
  mkschema <sample.json> [more.json ...]   Infer a schema (multiple files merge as samples)
  mkschema -                               Read one JSON value from stdin
  mkschema --ndjson <file|->               Treat each line as a separate sample

Options
  --title <name>   Set the schema "title"
  --id <uri>       Set "$id"
  --ndjson <src>   Merge newline-delimited JSON samples (a file, or - for stdin)
  -h, --help       Show this help
  -v, --version    Show version

Merging samples: a key present in EVERY sample is "required"; a key in only some
is optional; differing types are unioned. Output is a JSON Schema (draft 2020-12)
written to stdout.

Exit  0 ok · 2 error (no input / invalid JSON / unreadable file)
"""


def fail(msg):
    sys.stderr.write(f"mkschema: {msg}\n")
    sys.exit(2)


def read_src(path):
    try:
        if path == "-":
            return sys.stdin.buffer.read().decode("utf-8")  # raw read, no newline translation (matches Node)
        with open(path, "r", encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        fail(f"cannot read {path}: no such file")
    except OSError as e:
        fail(f"cannot read {'stdin' if path == '-' else path}: {e}")


def _reject_const(c):
    raise ValueError(f"{c} is not valid JSON")


def parse_json(text, label):
    try:
        # parse_constant rejects NaN/Infinity/-Infinity, which JSON.parse also rejects
        return json.loads(text, parse_constant=_reject_const)
    except ValueError as e:
        fail(f"{label}: not valid JSON ({e})")


def main(argv=None):
    try:
        import signal
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # die quietly on broken pipe (Unix), like Node
    except (AttributeError, ValueError, OSError):
        pass
    argv = list(sys.argv[1:] if argv is None else argv)
    title = None
    id_ = None
    ndjson = None
    paths = []

    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("-h", "--help"):
            sys.stdout.write(HELP)
            return 0
        elif a in ("-v", "--version"):
            sys.stdout.write(VERSION + "\n")
            return 0
        elif a == "--title":
            i += 1
            if i >= len(argv):
                fail("--title needs a value")
            title = argv[i]
        elif a == "--id":
            i += 1
            if i >= len(argv):
                fail("--id needs a value")
            id_ = argv[i]
        elif a == "--ndjson":
            i += 1
            if i >= len(argv):
                fail("--ndjson needs a file or -")
            ndjson = argv[i]
        elif a == "-":
            paths.append("-")
        elif a.startswith("-"):
            fail(f"unknown option: {a} (try --help)")
        else:
            paths.append(a)
        i += 1

    samples = []
    if ndjson is not None:
        text = read_src(ndjson)
        label = "stdin" if ndjson == "-" else ndjson
        n = 0
        for line in re.split(r"\r?\n", text):
            if re.fullmatch(r"[ \t\n\v\f\r]*", line):
                continue
            n += 1
            samples.append(parse_json(line, f"{label} line {n}"))
        if not samples:
            fail("no JSON samples found in --ndjson input")
    else:
        if not paths:
            fail("no input — pass a JSON file, -, or --ndjson (try --help)")
        for p in paths:
            samples.append(parse_json(read_src(p), "stdin" if p == "-" else p))

    schema = core.generate(samples, title=title, id=id_)
    sys.stdout.write(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")
    return 0
