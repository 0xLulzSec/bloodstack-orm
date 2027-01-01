#!/usr/bin/env bash
# Live wire test: Blood client vs Python mock PostgreSQL server
# over a real TCP socket on loopback. Each mode runs a fresh mock
# (ephemeral port) and a fresh client process.
set -u
export PATH="$HOME/.blood/bin:$PATH"
BLOOD_BIN="${BLOOD_BIN:-blood}"
cd "$(dirname "$0")" || exit 1
fails=0
# Build the client once; every mode then runs the same binary.
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if ! (cd client && timeout 600 "$BLOOD_BIN" build -o "$TMP/pg_mock_client"); then
  echo "FAIL client build"
  exit 1
fi
run_mode() {
  mode="$1"; mock_mode="$2"; expect="$3"
  mock_out="$(mktemp)"
  python3 mock_pg.py "$mock_mode" 0 > "$mock_out" 2>&1 &
  mock_pid=$!
  port=""
  for _ in $(seq 1 50); do
    port="$(sed -n 's/^PORT //p' "$mock_out" | head -1)"
    [ -n "$port" ] && break
    sleep 0.2
  done
  if [ -z "$port" ]; then
    echo "FAIL $mode: mock did not start"; cat "$mock_out"
    kill "$mock_pid" 2>/dev/null; fails=$((fails+1)); rm -f "$mock_out"
    return
  fi
  client_out="$(timeout 60 "$TMP/pg_mock_client" "$mode" "$port" 2>&1)"
  client_rc=$?
  wait "$mock_pid"; mock_rc=$?
  echo "--- $mode (client rc=$client_rc, mock rc=$mock_rc)"
  echo "$client_out"
  cat "$mock_out"
  if [ "$client_rc" -ne 0 ] || [ "$mock_rc" -ne 0 ] \
     || ! printf '%s' "$client_out" | grep -q "$expect" \
     || printf '%s' "$client_out" | grep -q '^FAIL' \
     || ! grep -q "MOCK-OK $mock_mode" "$mock_out"; then
    echo "FAIL $mode"
    fails=$((fails+1))
  else
    echo "ok: $mode"
  fi
  rm -f "$mock_out"
}
run_mode trust trust 'PASS trust'
run_mode cleartext cleartext 'PASS cleartext'
run_mode cleartext-refused cleartext-refused 'PASS cleartext refused'
run_mode md5 md5 'PASS md5'
run_mode scram scram 'PASS scram'
run_mode evil-length evil-length 'PASS broken connection stays broken'
run_mode evil-small evil-small 'PASS broken connection stays broken'
run_mode evil-truncate evil-truncate 'PASS broken connection stays broken'
if [ "$fails" -ne 0 ]; then
  echo "pg-mock: $fails mode(s) FAILED"
  exit 1
fi
echo "pg-mock: all modes passed"
