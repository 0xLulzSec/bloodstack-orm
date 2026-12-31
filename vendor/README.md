# Vendored SQLite

The official SQLite amalgamation, pinned at version **3.50.4**,
compiled into the program through the package manifest (`ffi` in
`package.blood`). SQLite is public domain; the notice at the top of
`sqlite3.h` and of `sqlite3-part1.inc` is the upstream one.

`sqlite3.c` is a thin wrapper that `#include`s
`sqlite3-part1.inc` .. `sqlite3-part5.inc` in order, keeping the
amalgamation one translation unit exactly as upstream ships it. The
parts are the upstream `sqlite3.c` split at line boundaries so no
single file is unwieldy. The only added lines are marked
`bloodstack-orm split boundary`: each part closes the preprocessor
conditionals open at its end, and the next part reopens them, so
every part is self-balanced. Removing those marked boundary lines
and concatenating the parts reproduces the upstream file byte for
byte.

SHA-256 of the pinned upstream files:

```
e3f5d6901e7492af4a1fc8c4d745cae84c264942524c3fbfc02b82a5ca8818c8  sqlite3.c (parts 1-5 concatenated)
abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea  sqlite3.h
```

Verify the header with `sha256sum vendor/sqlite3.h`. For the
source, remove the marked split-boundary lines from the parts,
concatenate them in order, and hash the result.

To upgrade, replace `sqlite3.h` and the parts with a newer
amalgamation, update the version and hashes here, and re-run the
test suite — one test asserts the linked library reports the pinned
version.
