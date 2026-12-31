# Example

```blood
namespace bloodstack_orm

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    let users = Model.new("users", "id")
        .column("name", true)
        .column("email", true)
        .column("age", true)
        .with_timestamps()

    let conn = Connection.recording()
    conn.queue_result(1, 42)

    let ana = users.new_record()
    ana.set("name", text("Ana"))
    ana.set("email", text("ana@example.com"))
    ana.set("age", int(31))
    let saved = users.save_at(mut conn, mut ana, "2026-12-31T12:00:00Z")
    if saved is .Err(msg) {
        std.sys.Stdio.write_out("save failed: ${msg}\n")?
        return
    }
    std.sys.Stdio.write_out("inserted user id=${ana.int("id") ?? 0}\n")?

    let q = users.where_query("age", int(18)).order_by("name", "asc").limit(10).build()
    match q {
        .Ok(query) => std.sys.Stdio.write_out("${query.debug()}\n")?,
        .Err(msg) => std.sys.Stdio.write_out("query failed: ${msg}\n")?,
    }

    let posts = has_many("users", "posts", "user_id", "id")
    match posts.query_for(int(42)) {
        .Ok(query) => std.sys.Stdio.write_out("${query.debug()}\n")?,
        .Err(msg) => std.sys.Stdio.write_out("relation failed: ${msg}\n")?,
    }
}
```

Run it with `blood run` from the package root (main.blood is the same program).
