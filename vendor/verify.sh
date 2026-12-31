#!/bin/sh
# Verify the vendored SQLite pin: header hash, and source hash of
# the amalgamation reconstructed from sqlite3-part1..5.inc by
# removing the marked split-boundary lines.
set -eu
cd "$(dirname "$0")"

expected_c="d16663a4682aed21b2e595c68d94758b94c1efba655636093cf18f12b4c1df5a"
expected_h="40f64c4288bb9ec835d5f8926bfcbb610e715af625d4041a4d82beaaa3945ed6"

actual_h=$(sha256sum sqlite3.h | cut -d' ' -f1)
if [ "$actual_h" != "$expected_h" ]; then
    echo "FAIL sqlite3.h sha256 $actual_h != $expected_h" >&2
    exit 1
fi

actual_c=$(python3 - <<'PY' | sha256sum | cut -d' ' -f1
import pathlib, sys
out = []
for idx in range(1, 6):
    lines = pathlib.Path(f"sqlite3-part{idx}.inc").read_text().splitlines(True)
    lines = [l for l in lines
             if "bloodstack-orm split boundary" not in l
             and "split boundary: original branch" not in l]
    if idx < 5:
        assert lines[-1].strip() == "#endif", lines[-3:]
        lines = lines[:-1]
        if lines and lines[-1] == "\n":
            lines = lines[:-1]
    out.append("".join(lines))
sys.stdout.write("".join(out))
PY
)
if [ "$actual_c" != "$expected_c" ]; then
    echo "FAIL reconstructed sqlite3.c sha256 $actual_c != $expected_c" >&2
    exit 1
fi

echo "ok: vendored SQLite 3.55.0 pin verified (sqlite3.c + sqlite3.h)"
