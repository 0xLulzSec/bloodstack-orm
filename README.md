# bloodstack-orm

A SQLite query builder and model layer in **pure Blood Lang** — schema
builder, migrations, relations and transactions included. No dependencies:
one Blood package.

## Security model

Values are **never interpolated into SQL text**. Every value travels in
`Query.params` and is bound by the driver to a `?` placeholder:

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

## Execution

Blood's standard library has no SQLite driver, so this package generates
SQL plus bound parameters and hands both to a driver through `Connection`.
A native adapter implements two operations:

- `execute(query)` — prepare `query.sql`, bind `query.params` in order to
  the `?` placeholders (`query.bind_plan()` lists them, e.g. `["1:TEXT",
  "2:INTEGER"]`), step, report rows affected and last insert rowid.
- `query(query)` — same binding, then read each row into a `Row`.

The adapter must never format a parameter into the SQL text.

A recording driver ships in the package so the whole stack runs and is
testable today: it records every query and returns queued results/rows,
with `fail_next(message)` for error injection.

```blood
let conn = Connection.recording()
conn.queue_result(1, 42)              // rows affected, last insert id
let result = conn.execute(query)      // Result<ExecResult, str>
let rows = conn.query(select_query)   // Result<Vec<Row>, str>
let one = conn.query_one(select_query)
let n = conn.query_int(count_query)
```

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

create_index("idx_users_email", "users", email_col, true, true)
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
    .add(Migration.new(1, "create_users").add_up(create_users).add_down(drop_users))
    .add(Migration.new(2, "create_posts").add_up(create_posts).add_down(drop_posts))

let applied_now = migrator.apply(mut conn, already_applied_versions)
let rolled_back = migrator.rollback_last(mut conn, applied_versions)
```

Each migration runs in its own transaction together with its
`schema_migrations` record; a failure rolls that migration back and stops
the run. Duplicate versions are rejected before anything executes.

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
`examples/README.md`). `blood test` runs the test suite, which covers
parameterization, injection rejection, every builder, schema generation,
migrations, transactions with savepoints, model dirty tracking and
relations.

## License

MIT — see `LICENSE`.
