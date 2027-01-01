#!/usr/bin/env bash
# CI smoke for bloodstack-orm: example output verbatim, and a clean
# consumer package running the README Execution snippet verbatim
# (extracted from README.md between the ci-smoke markers, never
# copied here) through a path dependency.
# The library root stays caps: []; [.Stdio, .Fs] belong to the
# consumer/example manifests only, allow_ffi: true is the explicit
# FFI trust grant on the dependency.
# WARNING: the example hardcodes /tmp/bloodstack-orm-demo.db, so
# this smoke deletes exactly that demo database (plus -wal/-shm)
# before and after the example run. On a dev machine that removes
# the dev demo DB; it touches no other path outside its own $TMP.
set -u
export PATH="$HOME/.blood/bin:$PATH"
BLOOD_BIN="${BLOOD_BIN:-blood}"
cd "$(dirname "$0")" || exit 1
TMP="$(mktemp -d /tmp/bloodstack-orm-smoke.XXXXXX)"
trap 'rm -rf "$TMP"' EXIT
fails=0
expect_rc() { # wanted label command...
  local want="$1" label="$2"; shift 2
  "$@" > "$TMP/out.txt" 2> "$TMP/err.txt"
  local rc=$?
  if [ "$rc" -ne "$want" ]; then
    echo "SMOKE FAIL: $label: exit $rc, want $want"
    cat "$TMP/out.txt" "$TMP/err.txt"
    fails=$((fails+1))
  else
    echo "ok: $label (exit $rc)"
  fi
}

# Caps surface must not inflate: library root stays caps: [].
if ! grep -qE '^[[:space:]]*caps: \[\][[:space:]]*$' package.blood; then
  echo "SMOKE FAIL: root package.blood no longer declares caps: []"
  fails=$((fails+1))
fi

# Example, verbatim first-run output (examples/README.md). The
# example hardcodes /tmp/bloodstack-orm-demo.db and rerun ids keep
# increasing, so remove exactly that demo database first; this is
# the only path outside $TMP the smoke touches.
rm -f /tmp/bloodstack-orm-demo.db /tmp/bloodstack-orm-demo.db-wal \
      /tmp/bloodstack-orm-demo.db-shm
run_example() { (cd examples && timeout 300 "$BLOOD_BIN" run); }
expect_rc 0 "example blood run" run_example
cat > "$TMP/expected-example.txt" <<'EOF'
sqlite 3.55.0
inserted user id=1
found Ana <ana@example.com> age 31
users in database: 1
EOF
diff -u "$TMP/expected-example.txt" "$TMP/out.txt" \
  || { echo "SMOKE FAIL: example output drifted"; fails=$((fails+1)); }
rm -f /tmp/bloodstack-orm-demo.db /tmp/bloodstack-orm-demo.db-wal \
      /tmp/bloodstack-orm-demo.db-shm

# Clean consumer: fresh package, path dependency on this library,
# README Execution snippet extracted verbatim as its main.
mkdir -p "$TMP/ws/app"
cp -r "$PWD" "$TMP/ws/bloodstack-orm"
rm -rf "$TMP/ws/bloodstack-orm/.git"
cat > "$TMP/ws/workspace.blood" <<'EOF'
Workspace {
    members: ["app", "bloodstack-orm"]
    toolchain: "0.0.28"
}
EOF
cat > "$TMP/ws/app/package.blood" <<'EOF'
Package {
    name: "app"
    version: "0.1.0"
    entry: "app.main"
    caps: [.Stdio, .Fs]
    deps: [
        Dep { name: "bloodstack_orm", source: .Path { path: "../bloodstack-orm" }, caps: [], allow_ffi: true }
    ]
}
EOF
extract_fails=0
# Fail closed on marker drift before extracting: exactly one start
# and one end marker in README.md, or the extraction below could
# silently yield an empty or wrong snippet.
for marker in '<!-- ci-smoke:consumer-main:start -->' \
              '<!-- ci-smoke:consumer-main:end -->'; do
  count="$(grep -cF "$marker" README.md)"
  if [ "$count" -ne 1 ]; then
    echo "SMOKE FAIL: README marker count $count, want 1: $marker"
    fails=$((fails+1)); extract_fails=$((extract_fails+1))
  fi
done
# Extract the fenced blood block between the README markers.
awk '
  /<!-- ci-smoke:consumer-main:start -->/ { inblock=1; next }
  /<!-- ci-smoke:consumer-main:end -->/   { inblock=0 }
  inblock && /^```blood$/ { infence=1; next }
  inblock && /^```$/      { infence=0; next }
  inblock && infence      { print }
' README.md > "$TMP/ws/app/main.blood"
# Fail closed on extraction drift: shape checks before any run.
if [ ! -s "$TMP/ws/app/main.blood" ]; then
  echo "SMOKE FAIL: README snippet extraction is empty"
  fails=$((fails+1)); extract_fails=$((extract_fails+1))
fi
for needle in 'namespace app' \
              'provide { bloodstack_orm.SqliteLive }' \
              'bloodstack_orm.Connection.open' \
              'bloodstack_orm.insert_into' \
              'bloodstack_orm.select'; do
  if ! grep -qF "$needle" "$TMP/ws/app/main.blood"; then
    echo "SMOKE FAIL: README snippet extraction missing: $needle"
    fails=$((fails+1)); extract_fails=$((extract_fails+1))
  fi
done
if grep -qF 'provide { Sqlite }' "$TMP/ws/app/main.blood" \
   || grep -qF 'provide { bloodstack_orm.Sqlite }' "$TMP/ws/app/main.blood"; then
  echo "SMOKE FAIL: README snippet provides the private Sqlite service"
  fails=$((fails+1)); extract_fails=$((extract_fails+1))
fi
# Do not run a consumer built from a drifted extraction; a red
# smoke here is the fail-closed outcome, not a skipped check.
if [ "$extract_fails" -ne 0 ]; then
  echo "orm smoke: $fails failure(s)"
  exit 1
fi
run_consumer() { (cd "$TMP/ws/app" && timeout 300 "$BLOOD_BIN" run); }
expect_rc 0 "clean consumer blood run" run_consumer
printf 'users in database: 1\n' > "$TMP/expected-consumer.txt"
diff -u "$TMP/expected-consumer.txt" "$TMP/out.txt" \
  || { echo "SMOKE FAIL: consumer output drifted from README"; fails=$((fails+1)); }
# Rerun against the same app.db: the snippet claims idempotence.
expect_rc 0 "clean consumer blood run (rerun)" run_consumer
diff -u "$TMP/expected-consumer.txt" "$TMP/out.txt" \
  || { echo "SMOKE FAIL: consumer rerun not idempotent"; fails=$((fails+1)); }

# PostgreSQL wire client against the Python mock server (real TCP
# on loopback): trust/cleartext/cleartext-refused/MD5/SCRAM plus
# adversarial framing modes. The mock asserts server-side.
run_pg_mock() { BLOOD_BIN="$BLOOD_BIN" timeout 900 bash fixtures/pg-mock/run.sh; }
expect_rc 0 "postgres mock wire test" run_pg_mock
cat "$TMP/out.txt"

echo "orm smoke: $fails failure(s)"
[ "$fails" -eq 0 ]
