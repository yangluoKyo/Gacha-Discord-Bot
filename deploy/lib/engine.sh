#!/bin/bash
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh" || return 1

# Only successful calls print a result. A failed migration may have committed
# earlier versions, so never infer an applied_count from an error.
run_engine() {
    local action=$1
    local -a paths=("DB_PATH=$DB_PATH" "MIGRATION_DIR=$MIGRATION_DIR")
    case "$action:${2-}" in
        health:production) paths+=("DATA_DIR=$DATA_DIR") ;;
        health:staging) paths+=("DATA_DIR=$STAGING_DIR/data") ;;
        migrate:) ;;
        *) ops_error 'invalid operations request'; return 1 ;;
    esac

    python3 -I - "$action" sudo -u inudoge /usr/bin/env -i "${paths[@]}" "$ENGINE_BIN" <<'PY'
import json
import subprocess
import sys

CHECKS = ("database", "schema", "migration_dir", "settings", "pool", "cards",
          "card_refs", "active_pool")
REQUEST_ERRORS = {"INVALID_JSON", "INVALID_ACTION", "INVALID_ARGUMENT",
                  "UNSUPPORTED_PROTOCOL_VERSION", "INTERNAL_ERROR"}
MIGRATION_ERRORS = {"CONFIG_ERROR", "DB_ERROR", "INTERNAL_ERROR", "MIGRATION_ERROR",
                    "SCHEMA_TOO_NEW"}
CHECK_ERRORS = MIGRATION_ERRORS | {"SCHEMA_OUTDATED", "CARD_NOT_FOUND", "POOL_EMPTY", "POOL_INVALID"}


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def reject_constant(value):
    raise ValueError


def validate(action, raw):
    result = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                        parse_constant=reject_constant)
    if (not isinstance(result, dict) or type(result.get("protocol_version")) is not int
            or result["protocol_version"] != 1 or result.get("action") != action
            or type(result.get("ok")) is not bool):
        raise ValueError

    ok = result["ok"]
    code = result.get("error_code")
    version = result.get("schema_version")
    if ok:
        if "error_code" in result or type(version) is not int or version < 0:
            raise ValueError
    else:
        allowed = CHECK_ERRORS if action == "health" else MIGRATION_ERRORS
        if code not in allowed | REQUEST_ERRORS or not isinstance(result.get("message"), str):
            raise ValueError
        if action == "health" and code not in REQUEST_ERRORS and "checks" not in result:
            raise ValueError

    summary = {"schema_version": version}
    if action == "health" and (ok or "checks" in result):
        checks = result.get("checks")
        if not isinstance(checks, dict) or checks.keys() != set(CHECKS):
            raise ValueError
        if "schema_version" not in result or (version is not None and type(version) is not int):
            raise ValueError
        failures = []
        for name in CHECKS:
            status = checks[name]
            if status == "ok":
                continue
            if ok or status not in CHECK_ERRORS | {"skipped"}:
                raise ValueError
            if status != "skipped":
                failures.append((name, status))
        if not ok:
            if not failures or failures[0][1] != code:
                raise ValueError
            raise SystemExit("health: " + ", ".join(f"{k}={v}" for k, v in failures))
    if not ok:
        raise SystemExit(f"{action}: {code}")
    if action == "migrate":
        count = result.get("applied_count")
        if type(count) is not int or not 0 <= count <= version:
            raise ValueError
        summary["applied_count"] = count
    return summary


action = sys.argv[1]
request = json.dumps({"protocol_version": 1, "action": action}) + "\n"
try:
    process = subprocess.run(
        ["timeout", "--kill-after=10s", "5m", *sys.argv[2:]],
        input=request.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
except OSError:
    sys.exit(f"{action}: cannot start engine")
if process.returncode == 124:
    sys.exit(f"{action}: timeout")
if process.returncode != 0:
    sys.exit(f"{action}: process failed")
try:
    print(json.dumps(validate(action, process.stdout)))
except (ValueError, TypeError, RecursionError):
    sys.exit(f"{action}: invalid response")
PY
}

final_health() {
    systemctl is-active --quiet inudoge.service || {
        ops_error 'main service is not active'
        return 1
    }
    run_engine health production
}
