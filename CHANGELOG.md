# Changelog

All notable changes to this package are documented in this file.
The format follows Keep a Changelog, and versions follow semantic versioning.

## [Unreleased]

- Added: bounded `ConnectionPool` (`pool.blood`): max_size 1..64,
  timeout_ms 1..60000 acquire deadline budget (caller-driven
  waiting; no clock/sleep in the library), max_waiters 0..1024
  queue bound, per-pool nonce; acquire past the bound is an
  immediate backpressure refusal, foreign/stale/double release is
  refused and its connection closed, release rolls open
  transactions back and clears history before pooling (dirty
  connections are discarded), and close refuses with leases
  outstanding so leaks are explicit errors.
- Added: parameterized raw SQL (`raw.blood`): `raw_query(sql,
  params)` plus `execute_raw`/`query_raw` on `Connection` and
  `PoolLease`. Developer-written structure only, every value bound
  to an anonymous `?`; string/quoted-identifier/numeric literals,
  interpolation markers, named/numbered parameters, comments,
  multi-statement text, DDL/PRAGMA/ATTACH/VACUUM/transaction
  keywords anywhere in the text, UPDATE/DELETE without WHERE,
  non-ASCII/control characters and placeholder mismatch are all
  refused fail-closed.
- Integrated main v0.3.1 (Blood 0.0.29 toolchain pin, package
  version) into hardening/qc-pass as a union: hardening fixes,
  PostgreSQL client and pinned CI are kept, CI now installs
  Blood 0.0.29 with its pinned checksum.

## [0.3.1] - 2027-01-01

### Changed

- Workspace toolchain pin moved from Blood 0.0.28 to Blood 0.0.29; package patch version bumped for the 0.0.29 retest. SHA256SUMS regenerated (workflow file excluded; it is landed separately).

- Added: PostgreSQL wire-protocol client (`postgres.blood`, pure
  Blood, no libpq/FFI): StartupMessage; cleartext (opt-in only),
  MD5 and SCRAM-SHA-256 authentication with server-signature
  verification; simple Query (multiple result sets) and extended
  Parse/Bind/Describe/Execute/Sync with out-of-band bound
  parameters; RowDescription/DataRow decoding for common types
  (uuid/json/date/timestamp/numeric as exact text);
  ErrorResponse resync to ReadyForQuery; fail-closed framing with
  a configurable message-size cap checked before the body is read;
  `pg_cancel()`. No TLS, COPY, LISTEN/NOTIFY delivery, named
  prepared statements, pipelining or socket timeouts (documented
  in README). Tests: `postgres_tests.blood` codec/SCRAM/framing
  unit tests plus `fixtures/pg-mock/run.sh`, a live mock-server
  suite (trust/cleartext/MD5/SCRAM/evil framing) over loopback TCP.

- Audit fixes (hardening/qc-pass): `Model.destroy` requires a
  persisted record and `delete_query`/`destroy` refuse a primary
  key changed after loading (dirty PK deleted the wrong row);
  `Model.save_at` adopts an insert id only when the key is proven
  a single-column `INTEGER PRIMARY KEY` rowid alias (TEXT/INT/
  composite/WITHOUT ROWID keys must be set explicitly, rowid 0 is
  adopted); `ExecResult.last_insert_id` is 0 for WITHOUT ROWID
  inserts (trigger inserts never surface as an insert id, per
  `sqlite3_last_insert_rowid` semantics); `group_rows_by` keys are the new
  type-tagged `group_key(value)` (breaking: display-form keys such
  as `"1"` merged Int/Text/Float/Bool/Null/Blob values); result
  and queued-row byte caps now charge per-row/column/value
  container overhead, so wide small-value results cannot retain
  hundreds of MiB under the 64 MiB cap.
- Audit fixes: `Query.placeholder_count` ignores `?` inside
  string literals/quoted identifiers/comments (so
  `default_text("what?")` validates); literal LIKE/GLOB patterns
  with multi-byte UTF-8 no longer panic; `ExecResult.last_insert_id`
  is 0 for UPDATE/DELETE and 0-row INSERT instead of a stale id;
  `Model.save_at` stamps timestamps on a working copy, so a
  failed save leaves the record unmutated.

### Changed (differential r4 hardening, breaking)

- UPDATE/DELETE guard near-tautologies unified: `LIKE '_%'`/`'%_%'`
  and `!= ''`/`<> ''` (exactly the `NOT LIKE ''` row set) no longer
  satisfy the guard alone. Conversely `LIKE '%'`, an empty contains
  literal and an empty `NOT IN` are now non-selective instead of
  hard errors, so a selective `AND` condition or `allow_all_rows()`
  opts in as their messages always claimed.
- Bounds: `WHERE` condition chains cap at 1000
  (`max_where_conditions()`); `Migrator.add` refuses the 10001st
  definition at add time instead of after building an unbounded list.
- Finite floats up to the f64 maximum are accepted as parameters
  and column defaults (values above 1e308 were refused as
  non-finite).
- Schema builder refuses DDL SQLite cannot run or that can orphan
  rows: two primary-key columns, `add_column` with a primary key /
  `UNIQUE` / `CURRENT_TIMESTAMP` default / `NOT NULL` without a
  default / `REFERENCES` with a non-NULL default, a column with
  both a column-level reference and a table-level foreign key, and
  `ON DELETE SET NULL` / `SET DEFAULT` (NULL) on a `NOT NULL` column.

### Changed (differential r3 hardening, breaking)

- `Relation.query_for` / `eager_query` renamed to
  `query_for_capped` / `eager_query_capped`: the row cap is explicit
  at the call site; `load()` / `load_eager()` remain the checked
  paths that refuse silent truncation. many_to_many eager rows now
  carry the pivot key as `__bloodstack_pivot_fk` (group by that
  name) instead of the bare pivot column name.
- New `Select.column_as(name, alias)` for same-named columns across
  a join. Explicit, aliased and aggregate items beside `table.*`
  are now refused (the star's result names are schema-dependent
  and can duplicate the explicit item's name).
- UPDATE/DELETE guard is selectivity-aware: `where_not_null` alone,
  `or_where_distinct_from` / `or_where_ne_or_null` poisoning a
  clause, and `NOT LIKE ''` no longer satisfy it; add a selective
  condition or call `allow_all_rows()`.
- `Migrator.record_query` / `remove_query` are package-private:
  forging an applied-migration record is no longer a public API.
- Column defaults/references are one-time; table foreign keys must
  name a declared column and cannot repeat a column.
- Bounds: result sets cap at 64 MiB total payload
  (`max_result_bytes()`), drained results cap at
  `max_result_rows()`, retained history caps at 4 MiB of SQL
  (`max_history_bytes()`), and recording-driver queues validate at
  queue time with pending row/byte caps and drop consumed entries.
  `Model.find` errors on duplicate primary-key matches;
  `foreign_key_check` errors instead of panicking on a malformed
  pragma row.

### Changed (wave-3 hardening)

- `count_query`/`exists_query` wrap the whole select as a subquery:
  DISTINCT, GROUP BY, HAVING, LIMIT and OFFSET are honored instead
  of refused or dropped. `count_query` counts the rows `build()`
  would return (limit caps it); `exists_query` always returns one
  0/1 row. SQL shape changed accordingly.
- `Query.debug()` is redacted (parameter kinds only);
  `debug_unsafe_with_params()` is the explicit full-value form.
- Driver prepares with explicit byte length, refuses named
  parameters (`:x`/`@x`/`$x`/`?NNN`, anonymous `?` only), reports
  `sqlite3_error_offset` on prepare failure, and no longer echoes
  trailing SQL in errors.
- Null-safe comparisons: `where_distinct_from`,
  `where_not_distinct_from`, `where_ne_or_null` (plus `or_` forms)
  on Select/Update/Delete.
- Savepoints use per-connection monotonic names on an explicit
  stack, never reused.
- Typed pragma API: `foreign_keys`/`set_foreign_keys` (refused
  inside a transaction), `journal_mode`, `busy_timeout`,
  `user_version`/`set_user_version`, `integrity_check`,
  `foreign_key_check`. No string pragma API.
- Migrations: duplicate names refused;
  `Migration.foreign_keys_off()` for table rebuilds disables FK
  before the lock, runs `foreign_key_check` before COMMIT, and
  restores FK ON on every exit. The flag is part of the checksum,
  so checksums computed by earlier unreleased builds differ.

### Security

- The FFI service is now private: `priv shareable extern service
  Sqlite`, with consumers wiring the public `SqliteLive` layer
  (`provide { bloodstack_orm.SqliteLive }`, helpers
  `needs { bloodstack_orm.SqliteLive }`). Its raw operations
  (`memcpy`/`strlen`, raw sqlite3 handles) are unreachable from a
  consumer package, proven by the compile-fail fixture in
  `fixtures/` (`fixtures/check.sh` also checks a compile-pass
  consumer using the supported wiring).
- Vendored SQLite upgraded 3.50.4 → 3.55.0. The old pin was in
  the WAL-reset bug range (through 3.51.2) while the driver forces
  WAL. `vendor/` gained `verify.sh`, `split.py` and an SBOM
  (`sbom.cdx.json`); tests assert version, source id and compile
  options. Build flags add `SQLITE_DQS=0` (a double-quoted typo is
  an error, never a string literal), `SQLITE_TRUSTED_SCHEMA=0`,
  `SQLITE_DEFAULT_FOREIGN_KEYS=1`, `SQLITE_MAX_ATTACHED=0` and
  `SQLITE_SECURE_DELETE=1`; FFI symbols are an exact list, no
  wildcard.
- `Connection` is linear and `close()` consumes it: copying,
  double-close and use-after-close are compile errors. Close
  rolls back an open transaction explicitly. Transaction depth is
  capped and checked against SQLite autocommit state;
  `begin_immediate()` is a first-class operation.
- History retains SQL with parameter values redacted to NULL;
  `queue_result`/`queue_rows`/`fail_next` refuse on a real sqlite
  connection (recording driver only).
- Migrator: `applied()` is truly read-only (creates nothing,
  upgrades nothing); an empty checksum in a table that already
  had a checksum column is refused instead of backfilled (only a
  genuine pre-checksum table is backfilled, once, under the lock);
  malformed checksums are refused; applied rows are read one past
  the definition cap so unknown rows cannot hide behind
  truncation.

### Changed

- `Connection.open` uses `sqlite3_open_v2` (no URI interpretation)
  and verifies the pragmas it sets by reading them back, including
  that journal mode really became WAL. New
  `Connection.open_readonly(path)` opens an existing database
  read-only and creates nothing.
- `Where.sql()` returns `Result` and propagates validation errors;
  conditions after an error are not added; OR is parenthesized
  left-associatively as written instead of following SQL
  precedence. Quoting is fail-closed everywhere (no raw fallback).
- `having_count` twice, `SUM(*)`-style aggregates, insert
  mode mixing (`set` vs `columns`/`add_row`) and setting conflict
  handling twice are builder errors. `count_query` refuses
  DISTINCT/GROUP BY/HAVING/LIMIT/OFFSET and `exists_query` refuses
  LIMIT/OFFSET instead of half-honoring them.
- Model save/destroy require exactly one affected row (lost
  updates are errors) and refuse changing a persisted record's
  primary key. `rows_affected`/`last_insert_id` are only reported
  for the statement kinds they belong to.
- New literal LIKE family (`where_like_literal`, `where_contains`,
  `where_starts_with`, `where_ends_with`) with escaping and
  `ESCAPE '\'`; Update/Delete gained the missing WHERE variants
  (`where_not_in`, `where_between`, `where_like`,
  `where_contains`, `or_where_eq`, `where_not_null`).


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
