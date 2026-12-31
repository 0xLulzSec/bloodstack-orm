# Vendored SQLite

The official SQLite amalgamation, pinned at version **3.55.0**
(2026-12-07), compiled into the program through the package
manifest (`ffi` in `package.blood`). No system libsqlite3 is
linked, so the version is the same on every machine and system
SQLite CVEs do not apply — only this pin does. SQLite is public
domain; the notice at the top of `sqlite3.h` and of
`sqlite3-part1.inc` is the upstream one.

Why this pin: 3.50.4 (the previous pin) is inside the range
affected by the WAL-reset bug (present through 3.51.2, fixed in
3.51.3 and backported to 3.50.7), and this driver forces WAL
journaling, which is the bug's precondition. 3.55.0 was the
latest stable upstream release when this pin was taken
(2026-12-31).

Upstream source:

- URL: https://sqlite.org/2026/sqlite-amalgamation-3550000.zip
- SHA-256 of the zip: `c3408626159420e3096ff78825648787eb92e3e1250ecbae1ea096cfeb1fd782`
- `SQLITE_SOURCE_ID`: `2026-12-07 14:18:39 c63252be05c68d554991a6c822b67595ea358916c16f2c27d1c611000e56a985`
- SHA3-256 of upstream `sqlite3.c` (as published in the 3.55.0
  release notes): `0ec0baba5c3f7d2a1b50193495f90d4336bf218d7d10ee29af0c7dedf16d3156`

SHA-256 of the pinned upstream files:

```
d16663a4682aed21b2e595c68d94758b94c1efba655636093cf18f12b4c1df5a  sqlite3.c (parts 1-5 reconstructed)
40f64c4288bb9ec835d5f8926bfcbb610e715af625d4041a4d82beaaa3945ed6  sqlite3.h
```

`sqlite3.c` is a thin wrapper that `#include`s
`sqlite3-part1.inc` .. `sqlite3-part5.inc` in order, keeping the
amalgamation one translation unit exactly as upstream ships it.
The parts are the upstream `sqlite3.c` split at line boundaries
(section ends, where exactly one preprocessor conditional — the
amalgamation guard — is open) so no single file is unwieldy. The
only added lines are marked `bloodstack-orm split boundary`: each
part closes the open conditional at its end, and the next part
reopens it with `#if 1` (the original branch was taken; its macro
changed inside the block). Removing those marked boundary lines
and concatenating the parts reproduces the upstream file byte for
byte.

Verify with `vendor/verify.sh` (hashes the header, reconstructs
the source from the parts, hashes it, compares both; non-zero
exit on mismatch). Regenerate the parts from a fresh upstream
amalgamation with `vendor/split.py <sqlite3.c> <sqlite3.h>`.

Compile flags (in `package.blood`, each deliberate):
`SQLITE_THREADSAFE=1` (serialized mode),
`SQLITE_OMIT_LOAD_EXTENSION` (no extension loading),
`SQLITE_DQS=0` (double-quoted typo is an error, not a string),
`SQLITE_TRUSTED_SCHEMA=0` (stored schema cannot call functions),
`SQLITE_DEFAULT_FOREIGN_KEYS=1`, `SQLITE_MAX_ATTACHED=0` (ATTACH
impossible), `SQLITE_SECURE_DELETE=1`. FTS5/FTS4/R-Tree/session
are not enabled, so CVEs in those extensions do not reach this
build; core parser, WAL and JSON are compiled in and do.

Update policy: check upstream releases monthly and on security
announcements; take a fix release within 7 days for a CVE
reachable through this build's flags/features (SQL, WAL, file
format), within 30 days otherwise, and record "not affected"
decisions with the flag/feature reason in `CHANGELOG.md`. An
upgrade replaces `sqlite3.h` and the parts, updates the version,
hashes, source id and `sbom.cdx.json` here, and re-runs the full
test suite — tests assert the linked library reports the pinned
version and source id and that the compile options above are in
effect.
