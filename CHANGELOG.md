# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

## [0.2.0] - Unreleased

### Added

- Native SQLite driver: Blood's standard library has no SQLite driver,
  so `sqlite.blood` binds the SQLite C API through FFI to the official
  amalgamation pinned at 3.50.4 in `vendor/` (public domain, SHA-256
  recorded). `Connection.open(path)` executes against a real database
  file with every value bound as a parameter.
- Execution APIs carry `needs { Sqlite }`; the program root provides
  the service once. Query, schema and record building stay effect-free.
- Real-driver tests (`sqlite_tests.blood`): CRUD, type round-trips,
  constraint errors, persistence across reopen, migrations with
  rollback, and transactions with savepoints against actual database
  files.

## [0.1.0] - 2026-12-31

### Added

- Fluent query builder; every value travels as a bound parameter, never interpolated into SQL text.
- Validated, quoted identifiers and allow-listed operators, joins, and sort directions.
- Schema builder, migrations, relations, and transactions.
- Recording driver for testing the full stack without a native adapter.

Tested with Blood toolchain 0.0.28.
