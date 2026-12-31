#!/bin/sh
# Consumer-boundary fixtures:
#   compile-fail/consumer  reaches for the private Sqlite FFI
#                          service, internal helpers, private
#                          fields, and clones a linear Connection.
#                          `blood check` MUST reject it.
#   compile-pass/consumer  uses the supported SqliteLive wiring.
#                          `blood check` MUST accept it.
#
# Each fixture is checked in a throwaway workspace containing a
# copy of this package (workspace members must be real directories
# inside one checkout, so the fixture cannot point back here).
set -eu

orm_root=$(cd "$(dirname "$0")/.." && pwd)
blood=${BLOOD:-"$HOME/.blood/bin/blood"}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

for kind in compile-fail compile-pass; do
    ws="$work/$kind"
    mkdir -p "$ws"
    # Copy only the package sources: check does not compile the
    # vendored C, and the full tree (vendor + .git) is large.
    mkdir -p "$ws/bloodstack_orm"
    cp "$orm_root"/*.blood "$ws/bloodstack_orm/"
    cp -r "$orm_root/fixtures/$kind/consumer" "$ws/consumer"
    cat > "$ws/workspace.blood" <<'EOF'
Workspace {
    members: ["bloodstack_orm", "consumer"]
    toolchain: "0.0.28"
}
EOF
    if (cd "$ws/consumer" && "$blood" check > "$ws/check.log" 2>&1); then
        result=pass
    else
        result=fail
    fi
    case "$kind:$result" in
        compile-fail:fail)
            echo "ok: compile-fail consumer rejected"
            grep -E "rejected|error" "$ws/check.log" | head -n 5 || true
            ;;
        compile-pass:pass)
            echo "ok: compile-pass consumer accepted"
            ;;
        *)
            echo "FAIL: $kind consumer check result was $result" >&2
            cat "$ws/check.log" >&2
            exit 1
            ;;
    esac
done
