# bloodstack-orm

A SQLite ORM for **Blood Lang**: query builder, schema builder,
migrations, models, relations and transactions, with a native driver
that executes against a real database file.

Blood's standard library has no SQLite driver, so the driver in
`sqlite.blood` binds the SQLite C API directly through FFI. The
library is the official SQLite amalgamation **pinned at 3.50.4** in
`vendor/` (public domain; SHA-256 of both files recorded in
`vendor/README.md`) and compiled into your program by the package
manifest. No system libsqlite3 is linked, so every machine runs the
same SQLite version; `sqlite_version()` reports it at runtime and a
test asserts it equals the pin.

## Security model

Values are **never interpolated into SQL text**. Every value travels in
`Query.params` and is bound by the driver with `sqlite3_bind_*` to a
`?` placeholder:

```blood
let q = select("users").where_eq("name", text("x'; DROP TABLE users; --")).build()
// q.sql    == SELECT * FROM "users" WHERE "name" = ?
// q.params == [Text("x'; DROP TABLE users; --")]
```

Identifiers cannot be bound as parameters in SQLite, so table and column
names are validated against `[A-Za-z_][A-Za-z0-9_]*` (optionally
`table.column`) and double-quoted; anything else is an error. Operators,
sort directions, aggregate functions, join kinds and referential actions
are allow-listed. There is deliberately no raw-fragment API. Updates and
deletes refuse to build without a `WHERE` clause unless you explicitly
call `allow_all_rows()`.

## Install

```bash
blood pkg add bloodstack_orm
```

Or vendor the package and add it as a path dependency in `package.blood`.
Because the driver uses FFI, the dependency needs FFI access granted:

```blood
Dep { name: "bloodstack_orm", source: .Git { url: "https://github.com/0xLulzSec/bloodstack-orm.git", tag: "v0.2.0" }, caps: [.Fs], allow_ffi: true }
```

## Execution

Open a database file (created when absent) or `":memory:"`, provide
the `Sqlite` service once at the program root, and execute. Running
SQL carries `needs { Sqlite }`; building queries, schemas and records
is effect-free.

```blood
pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    provide { Sqlite } {
        let conn = match Connection.open("app.db") {
            .Ok(c) => c,
            .Err(msg) => return,
        }
        let insert_q = insert_into("users").set("name", text("Ana")).build()
        if insert_q is .Ok(q) {
            let inserted = conn.execute(q)   // Result<ExecResult, str>
        }
        let select_q = select("users").build()
        if select_q is .Ok(q) {
            let rows = conn.query(q)         // Result<Vec<Row>, str>
        }
        conn.close()
    }
}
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

posts.query_for(int(42))        // SELECT * FROM "posts" WHERE "user_id" = ?
tags.query_for(int(5))          // join through the pivot table
tags.attach_query(int(5), int(9))
tags.detach_query(int(5), int(9))

// Eager loading: one IN query for many parents, then group in memory.
let eager = posts.eager_query(user_ids)
let groups = group_rows_by(rows, "user_id")   // Map<str, Vec<Row>>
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

let applied_now = migrator.apply(mut conn, already_applied_versions)
let rolled_back = migrator.rollback_last(mut conn, applied_versions)
```

Each migration runs in its own transaction together with its
`schema_migrations` record; a failure rolls that migration back and stops
the run. Duplicate versions are rejected before anything executes. The
caller supplies the already-applied versions (read them with
`Migrator.applied_query()`); `apply` returns the versions it applied.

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

## Example and tests

`blood run` executes the program in `main.blood` (also reproduced in
`examples/README.md`): it opens a real database file in `/tmp`, creates
the table, saves a model record and reads it back. `blood test` runs
the suite: builder and parameterization tests, plus real-driver tests
in `sqlite_tests.blood` that run CRUD, blob/float/null/boolean
round-trips, constraint errors, persistence across close and reopen,
migrations with rollback, and transactions with savepoints against
actual database files in `/tmp`.

## Limits

- SQLite only, one connection per `Connection`; there is no pool.
  Open one connection per thread or guard a shared one yourself.
- The vendored amalgamation adds roughly 9 MB of C source to the
  package and is compiled on each fresh build. Linux and macOS link
  settings are declared in the manifest; Windows is untested.
- `execute` drains and discards any rows a statement returns
  (including `RETURNING`); use `query` when you need them.
- Booleans read back as integers 0/1, because SQLite has no boolean
  type. `Row.boolean()` / `Record.boolean()` convert.
- Timestamps are caller-supplied ISO-8601 text bound as parameters;
  the package does not read the clock.
- History (`history_sql`, `history_len`) records every attempted
  statement, including ones SQLite then rejected.
- Schema changes beyond the builder helpers (composite keys, check
  constraints, triggers, views) need hand-written `Query` values;
  they still bind parameters and run through the same driver.

## License

MIT — see `LICENSE`. The vendored SQLite amalgamation in `vendor/`
is public domain; see `vendor/README.md`.
