# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

- Library shape for registry listing: removed `entry` from the
  library manifest, declared `caps: []` (smallest true set; see manifest),
  moved the example program to the `examples/` workspace member, and pinned
  the toolchain in `workspace.blood`.

### Removed

- Raw SQL escape hatch: `Query.new` and the `Query` fields are private,
  builder and connection internals are private, and the `Sqlite` service
  methods are private. Builders are the only source of `Query` values;
  `Query.sql()` / `Query.params()` are read-only views.

### Changed

- `Migrator.apply(mut conn)` and `Migrator.rollback_last(mut conn)` read
  applied state from the database themselves; the caller-supplied
  version list is gone. `Migrator.applied(mut conn)` returns the stored,
  verified rows.
- `valid_identifier` is a single identifier; dotted names are column
  references only (`valid_column_ref`). `Model.all` and relation queries
  apply the 10000-row cap. History is a bounded 1000-entry window with
  `history_page` / `history_dropped` / `clear_history`.

### Security

- Parameter validation at build and execution time: placeholder and
  parameter counts agree (checked again against the prepared
  statement), counts stay inside the 32766 database limit, text and
  identifiers reject NUL bytes and invalid UTF-8, text/blob parameters
  cap at 16 MiB, floats must be finite, `NULL` and `LIKE` typing is
  enforced, and invalid UTF-8 read back from a database file is an
  error.
- Strict identifiers: 64-byte cap, reserved `sqlite_` prefix rejected,
  dotted table names rejected, duplicate columns rejected.
- Migration checksums (BLAKE3 over version, name and exact up/down
  queries) stored in `schema_migrations` and verified on every run;
  edited, renamed, reordered or unknown applied migrations are refused.
  Runs hold a `BEGIN IMMEDIATE` migration lock, so concurrent migrators
  fail instead of interleaving; a pre-checksum table is upgraded and
  backfilled once.
- Bounds: limit 1..10000, offset at most 10000000, page 1..100000,
  page size 1..1000, `IN` lists at most 10000, 2000 columns, 100000
  result rows, 1000 queries per transaction batch, 10000 migrations,
  history pages capped at 100.
- Negative tests for each bound in `security_tests.blood`.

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
