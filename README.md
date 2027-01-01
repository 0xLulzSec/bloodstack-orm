# bloodstack-orm

A SQLite ORM for **Blood Lang**: query builder, schema builder,
migrations, models, relations and transactions, with a native driver
that executes against a real database file. It also ships a pure
Blood PostgreSQL wire-protocol client (`postgres.blood`, no libpq)
for talking to a PostgreSQL server with bound parameters.

Blood's standard library has no SQLite driver, so the driver in
`sqlite.blood` binds the SQLite C API directly through FFI. The
library is the official SQLite amalgamation **pinned at 3.55.0** in
`vendor/` (public domain; see `vendor/README.md` for the source
archive hash, `vendor/verify.sh` for verification, and
`vendor/sbom.cdx.json` for the SBOM). 3.55.0 is outside the
WAL-reset corruption range (<= 3.51.2; fixed in 3.51.3, backported
to 3.50.7), which matters because every open requests
`journal_mode = WAL`. It is compiled into your program by the package
manifest. No system libsqlite3 is linked, so every machine runs the
same SQLite version; `sqlite_version()` reports it at runtime and a
test asserts it equals the pin.

## Security model

Values are **never interpolated into SQL text**. Every value travels as a
bound parameter and is bound by the driver with `sqlite3_bind_*` to a
`?` placeholder:

```blood
let q = select("users").where_eq("name", text("x'; DROP TABLE users; --")).build()
// q.sql()    == SELECT * FROM "users" WHERE "name" = ?
// q.params() == [Text("x'; DROP TABLE users; --")]
```

The only raw-SQL escape hatch is `raw_query(sql, params)` (see
"Parameterized raw SQL" below): developer-written statement
structure with every value bound to an anonymous `?`, validated
fail-closed. `Query` itself is opaque: its fields and its
constructor are private to this package, and the `Sqlite` FFI service
is private too: no consumer may name it, provide it, or call it. The
only wiring a consumer uses is the public layer, provided once at the
program root as `provide { bloodstack_orm.SqliteLive }` (helper
functions name `bloodstack_orm.SqliteLive` in `needs`). Builders in
this package and `raw_query` are the only sources of
`Query` values, and both emit parameterized SQL only. Schema shapes
the builders cannot express (composite keys, check constraints, triggers,
views) stay out of scope: `raw_query` refuses DDL too.

Identifiers cannot be bound as parameters in SQLite, so they are
validated and double-quoted. A single identifier matches
`[A-Za-z_][A-Za-z0-9_]*`, is at most 64 bytes, and never uses the reserved
`sqlite_` prefix. Table names, column definitions, index names, aliases
and `RETURNING` lists must be single identifiers; only column references
in select lists, `WHERE`/`GROUP BY`/`ORDER BY` and join sides may use the
`table.column` form, so a dotted table name cannot reach into another
attached database. Operators, sort directions, aggregate functions, join
kinds and referential actions are allow-listed. Updates and deletes
refuse to build without a selective `WHERE` clause — near-tautologies
(`where_not_null` alone, `LIKE '%'`/`'_%'`, `NOT LIKE ''`, `!= ''`, an
empty `NOT IN`, an empty contains literal) do not satisfy the guard —
unless you explicitly call `allow_all_rows()`.

Parameters are validated at build time and again at execution time:
placeholder and parameter counts must agree (the driver also checks the
prepared statement's own parameter count), the count stays inside the
database limit of 32766, text parameters and identifiers reject NUL
bytes and invalid UTF-8, text and blob parameters are capped at 16 MiB,
float parameters must be finite, `NULL` only compares through
`where_null` / `where_not_null`, `LIKE` patterns must be text, and `IN`
lists and `BETWEEN` bounds reject `NULL`. Text read back from a database
file is checked the same way; invalid UTF-8 in a text column is an error,
never a lossy decode. Duplicate columns in inserts, updates, table
definitions and indexes are rejected, as are upsert conflict targets that
are not insert columns.

## Install

No release tag exists yet for this package (local development version 0.3.1), so there is no pinned `blood pkg add github:…@vX.Y.Z` install to copy today, and short names resolve only for Blood's first-party packages. Clone the repository next to your project and vendor it as a path dependency in `package.blood`. Because the driver uses FFI, the dependency needs FFI access granted:

```blood
Dep { name: "bloodstack_orm", source: .Path { path: "../bloodstack-orm" }, caps: [], allow_ffi: true }
```

Path dependencies must be workspace members: put a `workspace.blood`
at the common ancestor of your project and the clone, declaring both
(a bare `../bloodstack-orm` path dependency without it is refused by the
toolchain):

```blood
Workspace {
    members: ["app", "bloodstack-orm"]
    toolchain: "0.0.29"
}
```

That is, `app/` (your project; replace `app` with its directory name)
sits next to `bloodstack-orm/` under that ancestor, and the `Dep` above goes in
`app/package.blood`. If your layout differs, adjust the member names
and the `Dep` path together so both still resolve to workspace members.

That `caps: []` on the `Dep` is the dependency's grant, and the
library package itself also declares `caps: []` — it asks for no
capabilities of its own. Your program is a different package and
declares what *it* uses. A consumer that prints and opens a database
file declares `caps: [.Stdio, .Fs]` in its own manifest (`.Fs` is for
the database file; drop it only if you open `":memory:"` and touch
no files), with `allow_ffi: true` on the dependency above as the
explicit FFI trust grant. The full consumer manifest for the snippet
below is:

```blood
Package {
    name: "app"
    version: "0.1.0"
    entry: "app.main"
    caps: [.Stdio, .Fs]
    deps: [
        Dep { name: "bloodstack_orm", source: .Path { path: "../bloodstack-orm" }, caps: [], allow_ffi: true }
    ]
}
```

## Execution

Open a database file (created when absent) or `":memory:"`, provide
the public `bloodstack_orm.SqliteLive` layer once at the program
root, and execute. Inside this package, execution functions carry
`needs { Sqlite }` against the private service; consumer code never
names that service — helpers that run SQL declare
`needs { bloodstack_orm.SqliteLive }` instead. Building queries,
schemas and records is effect-free. The snippet below is a complete
consumer `main.blood` (namespace `app`, every ORM name qualified);
inside this package's own example the `bloodstack_orm.` prefix is
dropped, which is why `examples/main.blood` reads shorter.

<!-- ci-smoke:consumer-main:start -->
```blood
namespace app

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    provide { bloodstack_orm.SqliteLive } {
        let conn = match bloodstack_orm.Connection.open("app.db") {
            .Ok(c) => move c,
            .Err(msg) => {
                std.sys.Stdio.write_out("open failed: ${msg}\n")?
                return
            },
        }
        defer bloodstack_orm.Connection.close(move conn)

        let create_q = bloodstack_orm.create_table("users")
            .column(bloodstack_orm.id_column("id").autoincrement())
            .column(bloodstack_orm.text_column("name").not_null())
            .build(true)
        match create_q {
            .Ok(q) => {
                let made = conn.execute(q)
                if made is .Err(msg) {
                    std.sys.Stdio.write_out("create failed: ${msg}\n")?
                    return
                }
            },
            .Err(msg) => {
                std.sys.Stdio.write_out("schema failed: ${msg}\n")?
                return
            },
        }

        // Keep reruns against the same app.db idempotent.
        let cleared = bloodstack_orm.delete_from("users")
            .where_eq("name", bloodstack_orm.text("Ana")).build()
        if cleared is .Ok(q) { let _ = conn.execute(q) }

        let insert_q = bloodstack_orm.insert_into("users")
            .set("name", bloodstack_orm.text("Ana")).build()
        match insert_q {
            .Ok(q) => {
                let inserted = conn.execute(q)
                if inserted is .Err(msg) {
                    std.sys.Stdio.write_out("insert failed: ${msg}\n")?
                    return
                }
            },
            .Err(msg) => {
                std.sys.Stdio.write_out("insert failed to build: ${msg}\n")?
                return
            },
        }

        let select_q = bloodstack_orm.select("users").build()
        match select_q {
            .Ok(q) => {
                let rows = conn.query(q)
                match rows {
                    .Ok(found) =>
                        std.sys.Stdio.write_out("users in database: ${found.len()}\n")?,
                    .Err(msg) =>
                        std.sys.Stdio.write_out("query failed: ${msg}\n")?,
                }
            },
            .Err(msg) => {
                std.sys.Stdio.write_out("select failed to build: ${msg}\n")?
                return
            },
        }
    }
}
```
<!-- ci-smoke:consumer-main:end -->

Run in a fresh directory, that program prints exactly:

```text
users in database: 1
```

Every open applies `PRAGMA foreign_keys = ON`,
`busy_timeout = 5000`, `journal_mode = WAL` and
`synchronous = NORMAL`. `execute` reports rows affected and the last
insert rowid; `query` returns `Row`s with column names and typed
values (integer, float, text, blob, null — booleans are stored as
integers, as SQLite expects, and read back as integers).
`query_one` and `query_int` cover single-row and scalar results.
Errors come back as `Result<_, str>` carrying SQLite's own message,
for example a unique-constraint violation. One statement per query:
trailing SQL after the first statement is refused with an error,
never silently dropped.

A recording driver (`Connection.recording()`) ships alongside for
unit tests of query generation: it records every query and returns
queued results/rows, with `fail_next(message)` for error injection.
Both drivers share the same `Connection` API and effects, so code
written against one runs against the other.

## Query builder

Builders are fluent and move-based: each call returns the builder.

```blood
let q = select("posts")
    .column("posts.id").column("users.name")
    .join("users", "users.id", "posts.user_id")
    .where_op("posts.age", ">=", int(18))
    .where_in("posts.id", ids)
    .where_like("posts.title", "%blood%")
    .order_by("posts.id", "desc")
    .paginate(2, 25)
    .build()   // Result<Query, str>
```

Select supports `columns`, `distinct`, `aggregate("COUNT"|"SUM"|"AVG"|
"MIN"|"MAX", column, alias)`, `join` / `left_join`, `where_eq`,
`or_where_eq`, `where_op`, `or_where_op`, `where_null`,
`where_not_null`, `where_in`, `where_not_in` (an empty set becomes
`1 = 0`, never invalid `IN ()`), `where_between`, `where_like`,
`group_by`, `having_count`, `order_by`, `limit`, `offset`, `paginate`,
plus `count_query()` and `exists_query()`. Limits and offsets are bound
as parameters too.

```blood
insert_into("users").set("name", text("Ana")).set("age", int(31)).build()
insert_into("users").columns(cols).add_row(row1).add_row(row2).build()
insert_into("users").or_ignore().set("email", text("a@b.c")).returning(id_col).build()
insert_into("users").set("email", text("a@b.c")).set("name", text("Ana"))
    .on_conflict_do_update(email_col, name_col).build()   // upsert
insert_into("users").set("email", text("a@b.c"))
    .on_conflict_do_nothing(email_col).build()

update_table("users").set("name", text("Ana Maria")).where_eq("id", int(7)).build()
delete_from("users").where_op("age", "<", int(13)).build()
```

Values: `text(s)`, `int(n)`, `float(f)`, `boolean(b)`, `blob(bytes)`,
`sql_null()`, with `as_text()` / `as_int()` / `as_float()` / `as_bool()`
accessors. Booleans bind as integers, as SQLite expects.

## Models

```blood
let users = Model.new("users", "id")
    .column("name", true)       // fillable
    .column("email", true)
    .column("age", true)
    .column("admin", false)     // not fillable
    .with_timestamps()          // created_at / updated_at

let ana = users.new_record()
ana.set("name", text("Ana"))
users.save_at(mut conn, mut ana, "2026-12-31T12:00:00Z")
// INSERT ... ; ana.int("id") now holds the driver's last insert id

ana.set("name", text("Ana Maria"))
users.save_at(mut conn, mut ana, "2026-12-31T13:00:00Z")
// UPDATE only the dirty columns, WHERE "id" = ?

let found = users.find(mut conn, int(42))   // Result<Option<Record>, str>
let everyone = users.all(mut conn)
users.destroy(mut conn, mut ana)
```

Mass assignment is guarded: `users.fill(mut record, input_map)` accepts
only fillable columns and never the primary key; `record.set(...)` is the
explicit trusted path. Records track dirty columns; unchanged assignments
do not dirty a column, and saving an unchanged persisted record is an
error rather than a no-op write. `insert_query` / `update_query` /
`delete_query` / `find_query` / `where_query` expose the generated
`Query` without executing it.

## Relations

```blood
let posts  = has_many("users", "posts", "user_id", "id")
let author = belongs_to("posts", "users", "user_id", "id")
let profile = has_one("users", "profiles", "user_id", "id")
let tags   = many_to_many("posts", "tags", "post_tags", "post_id", "tag_id", "id")

posts.query_for_capped(int(42)) // SELECT * FROM "posts" WHERE "user_id" = ? LIMIT ?
tags.query_for_capped(int(5))   // join through the pivot table, capped
tags.attach_query(int(5), int(9))
tags.detach_query(int(5), int(9))

// Eager loading: one IN query for many parents, then group in memory.
let eager = posts.eager_query_capped(user_ids)
let groups = group_rows_by(rows, "user_id")   // Map<str, Vec<Row>>
// Keys are type-tagged group_key(value) ("int:1" != "text:1:1" !=
// "float:+0:4503599627370496"): look parents up by group_key(fk),
// never by display form, which collides across types.
```

## Schema and migrations

```blood
let create_posts = create_table("posts")
    .column(id_column("id").autoincrement())
    .column(int_column("user_id").not_null().references("users", "id", "CASCADE"))
    .column(text_column("title").not_null().default_text("untitled"))
    .column(bool_column("published").default_bool(false))
    .column(timestamp_column("created_at").default_current_timestamp())
    .build(true)   // CREATE TABLE IF NOT EXISTS ...

create_index("idx_users_email", "users", ["email"], true, true)
add_column("users", text_column("bio"))
rename_column("users", "bio", "about")
drop_column("users", "about")
rename_table("users", "people")
drop_table("people", true)
```

Column helpers: `id_column`, `int_column`, `text_column`, `real_column`,
`blob_column`, `bool_column`, `timestamp_column`, with `primary_key()`,
`autoincrement()`, `not_null()`, `unique()`, `default_int()`,
`default_float()`, `default_bool()`, `default_text()` (quotes doubled,
the SQLite escaping rule) and `default_current_timestamp()`.

```blood
let migrator = Migrator.new()
    .add(Migration.new(1, "create_users").add_up(create_users_q).add_down(drop_users_q))
    .add(Migration.new(2, "create_posts").add_up(create_posts_q).add_down(drop_posts_q))

let applied_now = migrator.apply(mut conn)
let rolled_back = migrator.rollback_last(mut conn)
let stored = migrator.applied(mut conn)   // verified, read-only
```

Applied state is always read from the database by the migrator itself;
callers never supply it. Each migration carries a BLAKE3 checksum over
its version, name and the exact up/down queries (SQL text plus typed
parameters), stored in `schema_migrations` when it applies. Every run
verifies the stored rows against the definitions in code before anything
executes: an edited, renamed, reordered or unknown applied migration is
an error, and so is a duplicate version or a malformed definition
(versions 1..999999999, names of 1..128 bytes from `[A-Za-z0-9 _-]`).

`apply` and `rollback_last` hold the migration lock for the whole run:
`BEGIN IMMEDIATE` takes the database write lock up front with a zero busy
timeout, so a second migrator — on the same connection or another one —
fails at once instead of interleaving. All pending migrations and their
records commit together; any failure rolls the whole run back. `apply`
returns the versions it applied. A `schema_migrations` table created
before checksums existed gains the checksum column on the next run and
its rows are backfilled from the current definitions once (trust on
upgrade); after that, edits are detected like any other.

## Transactions

```blood
conn.begin()
conn.execute(query_a)
conn.begin()        // nested: SAVEPOINT
conn.execute(query_b)
conn.rollback()     // rolls back to the savepoint only
conn.commit()

conn.run_in_transaction(batch)   // BEGIN, all queries, COMMIT;
                                 // first failure rolls everything back
```

## Connection pool and parameterized raw SQL

`ConnectionPool` is a bounded, linear pool over one database path:
`ConnectionPool.new(path, max_size, timeout_ms, max_waiters, nonce)`
with `max_size` 1..64, `timeout_ms` 1..60000, `max_waiters`
0..1024 and a distinct nonzero `nonce` per pool (plus
`new_readonly`). `acquire()` returns `(pool, Result<PoolLease, str>)`;
past `max_size` it refuses at once (backpressure, counted in
`rejected_count()`, nothing queued unboundedly). Waiting is
caller-driven — this package reads no clock and never sleeps
(`caps: []`), and a linear pool has one owner, so retry
`acquire_waited(waited_ms, waiters)`: at or past `timeout_ms` it
refuses as a timeout, past `max_waiters` as queue-full. A
`PoolLease` wraps its connection (execute/query/begin/commit/
rollback, plus the raw variants below); the connection cannot be
extracted, so double-release and use-after-release are compile
errors. `release(lease)` additionally refuses a foreign or stale
lease at runtime and closes its connection instead of pooling it,
rolls an open transaction back to depth 0 and clears history
before pooling (a connection that cannot be sanitized is discarded,
never handed out dirty), and `close()` refuses while leases are
outstanding so a leak is an explicit error (`force_close()` plus
`PoolLease.discard()` is the explicit abandon path). Stats:
`idle_count` / `outstanding_count` / `total_count` /
`acquired_count` / `released_count` / `rejected_count` /
`timed_out_count` / `discarded_count`. A `":memory:"` pool gives
each connection a private database; use a file path to share state.

`raw_query(sql, params)` is the one escape hatch, for statement
shapes the builders cannot express. The SQL text is
developer-written structure; every value binds to an anonymous
`?`. Refused fail-closed, before a `Query` exists: string,
quoted-identifier and numeric literals (bind values, write
identifiers plain); interpolation markers and named/numbered
parameters; comments anywhere (`--`, `/* */`); multi-statement
text (`;` only as a single trailing terminator, stripped); any
verb other than SELECT/INSERT/UPDATE/DELETE/REPLACE (optionally
WITH), with DDL/PRAGMA/ATTACH/VACUUM/transaction-control keywords
refused anywhere in the text; UPDATE/DELETE without WHERE;
non-ASCII and control characters; placeholder/parameter count
mismatch. `Connection.execute_raw` / `query_raw` and the
`PoolLease` equivalents run it through the same driver, which
re-checks the prepared statement's parameter count. The SQL text
must still come from the developer, never from untrusted input —
shape validation cannot tell a developer-written SELECT from an
attacker-written one; untrusted values belong in `params`.

## PostgreSQL wire client

`postgres.blood` is a PostgreSQL frontend/backend protocol 3.0
client in pure Blood over `std.sys.Net` (no FFI, no libpq). The
library root stays `caps: []`: connecting carries
`needs { std.sys.Net, std.sys.Dns, std.sys.Random }`, so the caller
provides the host layers (for example `provide { std.sys.Host }`)
and grants `[.Net, .Random]` to this package in its manifest.

```blood
let cfg = bloodstack_orm.PgConfig.new("db.internal", "alice", password, "appdb")
let conn = match bloodstack_orm.PgConnection.connect(cfg) {
    .Ok(c) => move c,
    .Err(m) => return,
}
let params = Vec.new<bloodstack_orm.Value>()
params.push(bloodstack_orm.text(name))
let result = conn.query_params(
    "SELECT id, name FROM users WHERE name = $1", params)
bloodstack_orm.PgConnection.close(move conn)
```

Implemented: StartupMessage; cleartext (refused unless
`cfg.allow_cleartext_password` is set), MD5 and SCRAM-SHA-256
authentication (server signature verified, iteration count capped);
simple Query with multiple result sets; extended
Parse/Bind/Describe/Execute/Sync with parameters bound out of band,
so a value can never change the statement; RowDescription/DataRow
decoding for bool, int2/4/8, float4/8, bytea, text/varchar/char/
name, with uuid/json/date/time/timestamp/numeric kept as exact text
(`Value` has no decimal or timestamp variant); ErrorResponse as
`PG <sqlstate>: <message>` with the stream resynchronised to
ReadyForQuery so the connection stays usable; ParameterStatus,
BackendKeyData, transaction status, and `pg_cancel()`.

Framing is fail-closed: the length word is checked against
`cfg.max_message_bytes` (default 16 MiB) before the body is read; a
lying length, a truncated message, an unknown message type or COPY
marks the connection broken instead of guessing a resync.

Honest limits: **no TLS** (SSLRequest is never sent, so even
SCRAM/MD5 run over plaintext TCP — use a trusted network or a
tunnel, and keep cleartext auth off); no COPY, no LISTEN/NOTIFY
delivery (notifications are parsed and dropped), no named prepared
statements or portals, no pipelining, no connect/read timeout
(blocking sockets), no SASLprep (passwords are raw UTF-8, matching
PostgreSQL for ASCII). The ORM query builder/model layer targets
SQLite; the PostgreSQL client is a driver-level API
(`simple_query` / `query_params` returning `PgResult` rows), not a
second ORM backend.

The codec is unit-tested in `postgres_tests.blood` (including the
RFC 7677 SCRAM vector and adversarial framing), and the live socket
path is tested against a Python mock server:
`fixtures/pg-mock/run.sh` runs trust, cleartext, cleartext-refused,
MD5, SCRAM and three evil-framing modes over real TCP on loopback,
with the mock asserting server-side that the injection payload
stays in Bind and never reaches the Parse SQL.

## Example and tests

The runnable example is `examples/main.blood`, declared by
`examples/package.blood` (entry `bloodstack_orm.main`, consumer caps
`[.Stdio, .Fs]`, path dependency on `..` with `caps: []` and
`allow_ffi: true`). There is no runnable program at the package
root: the root manifest is the library (`caps: []`, no entry), so
run the example from the package root with `cd examples && blood run`
(equivalently `blood run` inside `examples/`). It opens a real
database file in `/tmp`, creates
the table, saves a model record and reads it back. `blood test` runs
the suite: builder and parameterization tests, real-driver tests in
`sqlite_tests.blood` (CRUD, blob/float/null/boolean round-trips,
constraint errors, persistence across close and reopen, migrations with
rollback, transactions with savepoints against actual database files in
`/tmp`), and negative tests in `security_tests.blood` covering parameter
count and type validation, NUL and invalid UTF-8 rejection, strict
identifiers, migration checksum and lock behaviour, and the history and
pagination bounds, plus deterministic identifier fuzz and
limit/offset/identifier budget caps in `fuzz_tests.blood`. The test
count is deliberately not pinned in this README: there is no public
CI run to cite yet, and a pinned number goes stale within hours.
`blood test --list` in this repo is the current declared suite; the
first public CI run on a tagged commit becomes the official count
and will be cited here with its SHA.

## Limits

- The ORM layer is SQLite only. `ConnectionPool` bounds reuse of
  connections to one path, but it is a linear single-owner value,
  not a shared concurrent pool: it does not hand connections
  across threads, and acquire waiting is caller-driven against
  the `timeout_ms` budget (no internal clock or sleep). Open one
  pool or connection per thread. The PostgreSQL wire client is driver-level
  only (see its section above for its own limits, notably no TLS).
- The vendored amalgamation adds roughly 9 MB of C source to the
  package and is compiled on each fresh build. Linux and macOS link
  settings are declared in the manifest; Windows is untested.
- `execute` drains and discards any rows a statement returns
  (including `RETURNING`); use `query` when you need them.
- Booleans read back as integers 0/1, because SQLite has no boolean
  type. `Row.boolean()` / `Record.boolean()` convert.
- Timestamps are caller-supplied ISO-8601 text bound as parameters;
  the package does not read the clock.
- History is a bounded window of the most recent 1000 attempted
  statements (including ones SQLite then rejected), oldest dropped
  first. `history_len`, `history_dropped`, `history_sql`,
  `history_page(offset, limit)` (limit capped at 100) and
  `clear_history` inspect it; indexes address the retained window.
- Result and input sizes are capped so memory stays bounded: `limit`
  1..10000, `offset` at most 10000000, `paginate` page 1..100000 and
  page size 1..1000, `IN` lists at most 10000 values, at most 1000
  `WHERE` conditions, at most 2000
  columns, 100000 result rows, 1000 queries per transaction batch and
  10000 migrations. `Model.all` and relation queries apply the 10000
  row cap; use `all_limited` or `paginate` for explicit paging.
- Schema changes beyond the builder helpers (composite keys, check
  constraints, triggers, views) are not expressible: `raw_query`
  refuses DDL, literals and comments, so it is not a schema
  escape hatch.

## License

MIT (`SPDX-License-Identifier: MIT`; see [LICENSE](LICENSE) and
[NOTICE](NOTICE)) for this package's own code; the MIT license does
not cover `vendor/`. The vendored SQLite amalgamation in `vendor/`
is public domain; see `vendor/README.md`.
