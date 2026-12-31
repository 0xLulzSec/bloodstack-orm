# Example

`main.blood` in the package root is the runnable example. It opens a
real SQLite database file at `/tmp/bloodstack-orm-demo.db`, creates
the `users` table if needed, saves a model record, reads it back and
prints the row count:

```bash
cd examples && blood run
# sqlite 3.55.0
# inserted user id=1
# found Ana <ana@example.com> age 31
# users in database: 1
```

Reruns are idempotent (the earlier demo row is cleared first, so the
id keeps increasing). Delete `/tmp/bloodstack-orm-demo.db*` to start
from an empty database.
