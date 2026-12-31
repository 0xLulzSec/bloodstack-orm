# Example

`main.blood` in this directory (`examples/main.blood`) is the
runnable example; there is no runnable program at the package root,
whose manifest declares the library (`caps: []`, no entry). This
directory's `package.blood` declares the example as its own consumer
package (entry `bloodstack_orm.main`, caps `[.Stdio, .Fs]`, path
dependency on `..` with `caps: []` and `allow_ffi: true`). It opens a
real SQLite database file at `/tmp/bloodstack-orm-demo.db`, creates
the `users` table if needed, saves a model record, reads it back and
prints the row count.

From the package root:

```bash
cd examples && blood run
```

Expected output on a first run (no pre-existing demo database):

```text
sqlite 3.55.0
inserted user id=1
found Ana <ana@example.com> age 31
users in database: 1
```

Reruns keep one demo row (the earlier row is cleared first), but the
inserted id keeps increasing, so `id=1` above is only the first run.
Delete `/tmp/bloodstack-orm-demo.db*` to start from an empty
database and reproduce the output above exactly.
