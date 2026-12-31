# Vendored SQLite

`sqlite3.c` and `sqlite3.h` are the official SQLite amalgamation,
pinned at version **3.50.4**, compiled into the program through the
package manifest (`ffi` in `package.blood`). SQLite is public domain;
the notice at the top of each file is the upstream one.

SHA-256 of the pinned files:

```
e3f5d6901e7492af4a1fc8c4d745cae84c264942524c3fbfc02b82a5ca8818c8  sqlite3.c
abd1514e0351f79393d1be882830afdb40a8099e8257f311f0bfdf8486f11bea  sqlite3.h
```

To upgrade, replace both files with a newer amalgamation, update the
version and hashes here, and re-run the test suite — one test asserts
the linked library reports the pinned version.
