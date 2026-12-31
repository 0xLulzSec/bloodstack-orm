#!/usr/bin/env python3
"""Regenerate vendor/sqlite3-part1..5.inc + sqlite3.h from an
upstream SQLite amalgamation.

Usage: vendor/split.py <path-to-upstream-sqlite3.c> <path-to-upstream-sqlite3.h>

Split points are section ends ("End of <file>.c") near each fifth
of the file where exactly one preprocessor conditional is open
(the amalgamation guard). Each part closes that conditional with
an added #endif and the next part reopens it with #if 1 (the
original branch was taken; its macro changed inside the block).
Added lines are marked "bloodstack-orm split boundary"; removing
them and concatenating reproduces the upstream file byte for byte
(vendor/verify.sh checks this against the recorded hash — update
the hashes in verify.sh and README.md after an upgrade).
"""
import hashlib
import pathlib
import re
import sys

src_path, hdr_path = sys.argv[1], sys.argv[2]
src = pathlib.Path(src_path).read_bytes()
hdr = pathlib.Path(hdr_path).read_bytes()
lines = src.decode().splitlines(True)

depth = 0
depths = []
for line in lines:
    depths.append(depth)
    m = re.match(r"\s*#\s*(if|ifdef|ifndef|endif)\b", line)
    if m:
        depth += -1 if m.group(1) == "endif" else 1
assert depth == 0, "unbalanced conditionals in amalgamation"

n = len(lines)
bounds = []
for k in range(1, 5):
    target = n * k // 5
    cands = [
        i
        for i in range(max(0, target - 12000), min(n, target + 12000))
        if depths[i] == 1 and "End of " in lines[i] and lines[i].startswith("/***")
    ]
    i = min(cands, key=lambda i: abs(i - target))
    bounds.append(i + 1)

parts = []
prev = 0
for b in bounds + [n]:
    parts.append("".join(lines[prev:b]))
    prev = b

out = pathlib.Path(__file__).resolve().parent
for idx, part in enumerate(parts, 1):
    text = part
    if idx > 1:
        text = (
            "/* bloodstack-orm split boundary: reopening conditionals "
            "closed at the end of the previous part */\n"
            "#if 1 /* split boundary: original branch was taken; its "
            "macro changed inside the block */\n"
        ) + text
    if idx < 5:
        if not text.endswith("\n"):
            text += "\n"
        text += (
            "\n/* bloodstack-orm split boundary: conditionals closed "
            "here are reopened at the top of the next part */\n"
            "#endif\n"
        )
    (out / f"sqlite3-part{idx}.inc").write_text(text)
    print(f"part{idx}: {len(text.splitlines())} lines")

(out / "sqlite3.h").write_bytes(hdr)
print("sqlite3.c sha256", hashlib.sha256(src).hexdigest())
print("sqlite3.c sha3-256", hashlib.sha3_256(src).hexdigest())
print("sqlite3.h sha256", hashlib.sha256(hdr).hexdigest())
