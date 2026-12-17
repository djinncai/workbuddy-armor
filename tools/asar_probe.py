#!/usr/bin/env python3
"""WorkBuddy app.asar reconnaissance tool (read-only).

Usage:
    python tools/asar_probe.py [--asar PATH] [--find TEXT]...

Prints version, top-level entries, and hit locations for the given texts
(non-node_modules files only). Read-only, writes nothing.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from asar_lib import Asar  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--asar", default=None)
    ap.add_argument("--find", action="append", default=[])
    args = ap.parse_args()
    path = args.asar
    if not path:
        try:
            from wb_env import ASAR
            path = ASAR
        except SystemExit:
            raise SystemExit("--asar required (WorkBuddy install not auto-detected)")

    a = Asar(path)
    pkg = json.loads(a.read("package.json").decode("utf-8"))
    print("package: %s %s" % (pkg.get("name"), pkg.get("version")))
    print("asar:", path)
    print("top-level:", ", ".join(a.header["files"].keys()))

    hits = 0
    if args.find:
        for p, ent in a.walk():
            if "offset" not in ent or "node_modules" in p:
                continue
            if not p.endswith((".js", ".mjs", ".cjs", ".json", ".md")):
                continue
            if ent.get("size", 0) > 12_000_000:
                continue
            data = a.read(p)
            for needle in args.find:
                if needle.encode("utf-8") in data:
                    hits += 1
                    print("HIT %r in %s (%s bytes)" % (needle, p, ent["size"]))
        print("total hits:", hits)
    return 0


if __name__ == "__main__":
    sys.exit(main())
