#!/bin/bash
# Program update (C§8.6) and program rollback (C§8.8). Run with sudo from the
# administrator's working copy, after a successful install.sh:
#   sudo deploy/update.sh
# Steps 1-3 leave the running version untouched. From step 4 the operations
# lock is held until the update or its rollback ends, and every failure rolls
# back. Version assembly is the single implementation in install.sh (TASK-0603),
# sourced here; its main runs only when install.sh itself is executed.
# The whole file is parsed before main runs, so the git pull of step 1 cannot
# change the running script. Changes to update.sh apply from the next update.
# Each "A && B || handler" runs its handler when any step fails (SC2015). The
# single-quoted bash -c bodies expand in the child (SC2016).
# shellcheck disable=SC2015,SC2016
repo_root=$(CDPATH='' cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd) || exit 1
# Also loads lib/lock.sh, lib/engine.sh and lib/common.sh from this working copy.
source "$repo_root/deploy/install.sh" || exit 1

# One record per update, root-only like the backups it refers to.
UPDATE_DIR=$BACKUP_DIR/updates
RECORD=
UPDATE_FAILED=3
stage=start
# Program switch progress (C§8.8 step 2): 0 nothing moved, 1 the current
# version is .prev, 2 the candidate is the current version.
switched=0
# none (migrate not run or nothing committed), committed, unknown.
migration=none
backup=
restored=0
interrupted=0

# update_tool migration BEFORE AFTER SUMMARY
update_tool() {
    python3 -I - "$@" <<'PY'
import json
import re
import sys

COUNT = re.compile(r"0|[1-9][0-9]*")


class Invalid(ValueError):
    pass


def migration(before, after, summary):
    """Whether migrate committed any version (C§8.6 step 9, C§8.8 step 4).

    Each version commits on its own (S§4.4), so a failed run may still have
    committed earlier versions. Anything that cannot be confirmed is unknown.
    """
    if not COUNT.fullmatch(before) or not COUNT.fullmatch(after):
        return "unknown"
    before, after = int(before), int(after)
    if after < before:
        return "unknown"
    if summary:
        try:
            applied = json.loads(summary).get("applied_count")
        except (ValueError, AttributeError):
            return "unknown"
        if type(applied) is not int or applied != after - before:
            return "unknown"
    return "committed" if after > before else "none"


try:
    command, *args = sys.argv[1:]
    if command == "migration":
        print(migration(*args))
    else:
        raise Invalid(command)
except (ValueError, OSError, TypeError) as error:
    message = str(error) if isinstance(error, Invalid) else type(error).__name__
    sys.exit(f"update: {message}")
PY
}

record() {
    [[ -n $RECORD ]] && printf '%s\n' "$@" >>"$RECORD" && sync -d "$RECORD"
}

finish_update() {
    # Once draws resume, no signal may cause another snapshot restore.
    trap '' INT TERM HUP
    record "$@" && rm -- "$UPDATE_MARKER"
}

service_state() {
    if systemctl is-active --quiet inudoge.service; then echo active; else echo stopped; fi
}

# The installed notify.sh, or the one moved aside while only .prev exists.
notify() {
    local script=$APP_DIR/deploy/notify.sh
    [[ -x $script ]] || script=$APP_DIR.prev/deploy/notify.sh
    "$script" "$1" "$2" || :
}

# Notify with the stage and a fixed summary only (C§7.2), never command output.
fail() {
    ops_error "update failed at $stage: $1" || :
    notify 'inudoge update failed' "stage: $stage; $1"
    return 1
}

# Steps 1-3 and an unavailable lock: the old version keeps running.
abort() {
    fail "$1; old version kept running" || :
    record "failed_stage=$stage" 'result=aborted'
    return 1
}

# Database schema versions committed so far, read as the runtime account.
schema_count() {
    as_inudoge sqlite3 -bail "file:$DB_PATH?mode=ro" 'SELECT count(*) FROM schema_migrations;'
}

# A rollback that cannot finish: stay stopped, also across a reboot (C§8.3),
# keep every directory as it is and report.
hold() {
    systemctl stop inudoge.service
    rm -f -- "$READY_MARKER"
    ops_error "rollback stopped: $1" || :
    notify 'inudoge update rolled back' \
        "result: rollback stopped: $1; switched $switched, migration $migration; service $(service_state)"
    record "rollback_stopped=$1" 'result=held'
}

# Keep an earlier failure scene instead of overwriting it (C§8.8 step 2).
set_aside_failed() {
    local dest
    [[ -e $APP_DIR.failed || -L $APP_DIR.failed ]] || return 0
    dest=$APP_DIR.failed-$(date -u +%Y%m%dT%H%M%SZ)
    [[ ! -e $dest && ! -L $dest ]] && mv -T -- "$APP_DIR.failed" "$dest"
}

# C§8.8 inside the update's lock. Only moves that actually happened are undone.
rollback() {
    local reason=$1 object=program result
    trap '' INT TERM HUP
    # Stop before notification I/O. Never switch if the stop cannot be confirmed.
    if ! systemctl stop inudoge.service || systemctl is-active --quiet inudoge.service; then
        fail "$reason" || :
        hold 'service did not stop; nothing rolled back'
        return
    fi
    fail "$reason" || :
    record "failed_stage=$stage" || { hold 'cannot record failure'; return; }
    stage='rollback'
    record "rollback_switched=$switched" "rollback_migration=$migration" ||
        { hold 'cannot record rollback state'; return; }

    # Step 2. Never let an older .prev replace a version that was not moved out.
    if (( switched == 2 )); then
        set_aside_failed && mv -T -- "$APP_DIR" "$APP_DIR.failed" && switched=1 ||
            { hold 'cannot move the failed version to /opt/inudoge.failed'; return; }
    fi
    if (( switched == 1 )); then
        mv -T -- "$APP_DIR.prev" "$APP_DIR" && switched=0 ||
            { hold 'cannot move /opt/inudoge.prev back'; return; }
    fi

    # Step 3. Units from the restored version.
    install_units || { hold 'cannot reinstall units'; return; }

    # Step 4. Committed migrations, even partial ones, need the step 6 snapshot.
    case $migration in
        committed)
            [[ -n $backup ]] && "$APP_DIR/deploy/backup.sh" restore --no-start \
                "$BACKUP_DIR/db/$backup" >/dev/null ||
                { hold 'database restore failed'; return; }
            restored=1
            object='program and database' ;;
        none) ;;
        *) hold 'migration commit state unknown; database kept'; return ;;
    esac

    # Step 5. Always, with the restored Bot.
    register_commands || { hold 'command registration failed'; return; }

    # Step 6. A nested restore leaves the service blocked through registration.
    check_runtime_permissions && run_engine health production >/dev/null &&
        touch -- "$READY_MARKER" &&
        systemctl start inudoge.service && final_health >/dev/null ||
        { hold 'health, start or final health failed'; return; }
    if (( restored )); then
        resume_timers || { hold 'timers are not running'; return; }
    fi
    result='rolled back'
    finish_update "rollback_object=$object" "rollback_result=$result" 'result=rolled-back' ||
        { hold 'cannot finalize rollback'; return; }
    ops_error "update $result" || :
    notify 'inudoge update rolled back' \
        "object: $object; result: $result; service: $(service_state)"
}

update_interrupted() {
    rollback "interrupted at $stage"
    exit "$UPDATE_FAILED"
}

# Steps 5-13 under the operations lock taken in step 4.
update_locked() {
    local before after summary status
    require_operations_lock ||
        { abort 'operations lock lost'; return "$UPDATE_FAILED"; }

    # Step 5.
    stage='stop'
    [[ -f $READY_MARKER && ! -L $READY_MARKER && ! -e $UPDATE_MARKER && ! -L $UPDATE_MARKER ]] ||
        { fail 'content or prior update requires verification'; return "$UPDATE_FAILED"; }
    (set -o noclobber; : >"$UPDATE_MARKER") && sync -f "$STATE_DIR" ||
        { fail 'cannot protect draws'; return "$UPDATE_FAILED"; }
    trap update_interrupted INT TERM HUP
    systemctl stop inudoge.service && ! systemctl is-active --quiet inudoge.service ||
        { rollback 'cannot stop service'; return "$UPDATE_FAILED"; }

    # Step 6. One snapshot per update: pre-migration backup and rollback source.
    stage='backup'
    backup=$("$APP_DIR/deploy/backup.sh" db) &&
        (CDPATH='' cd -- "$BACKUP_DIR/db" && sha256sum --quiet --strict -c -- "$backup.sha256") ||
        { backup=; rollback 'pre-update database backup failed'; return "$UPDATE_FAILED"; }
    record "backup=$BACKUP_DIR/db/$backup" ||
        { rollback 'cannot record snapshot'; return "$UPDATE_FAILED"; }

    # Step 7. The scripts and their deploy/lib move with the version directory.
    # A signal is deferred until the progress matches the moves that happened.
    stage='switch program'
    trap 'interrupted=1' INT TERM HUP
    rm -rf -- "$APP_DIR.prev" ||
        { rollback 'cannot remove the old /opt/inudoge.prev'; return "$UPDATE_FAILED"; }
    mv -T -- "$APP_DIR" "$APP_DIR.prev" && switched=1 ||
        { rollback 'cannot move /opt/inudoge to /opt/inudoge.prev'; return "$UPDATE_FAILED"; }
    mv -T -- "$APP_DIR.new" "$APP_DIR" && switched=2 ||
        { rollback 'cannot move /opt/inudoge.new to /opt/inudoge'; return "$UPDATE_FAILED"; }
    trap update_interrupted INT TERM HUP
    (( ! interrupted )) || update_interrupted

    # Step 8.
    stage='install units'
    install_units || { rollback 'cannot install units'; return "$UPDATE_FAILED"; }

    # Step 9. Record whether any version was committed, also when migrate fails.
    stage='migrate'
    before=$(schema_count) ||
        { rollback 'cannot read the schema version'; return "$UPDATE_FAILED"; }
    migration=unknown
    summary=$(run_engine migrate)
    status=$?
    (( status == 0 )) || summary=
    after=$(schema_count) || after=
    migration=$(update_tool migration "$before" "$after" "$summary") || migration=unknown
    record "schema_before=$before" "schema_after=$after" "migration=$migration" ||
        { rollback 'cannot record migration'; return "$UPDATE_FAILED"; }
    (( status == 0 )) && [[ $migration != unknown ]] ||
        { rollback 'migrate failed'; return "$UPDATE_FAILED"; }

    # Step 10.
    stage='production health'
    check_runtime_permissions && run_engine health production >/dev/null ||
        { rollback 'production health failed'; return "$UPDATE_FAILED"; }

    # Step 11. Never mark the update successful without registered commands.
    stage='register commands'
    register_commands || { rollback 'command registration failed'; return "$UPDATE_FAILED"; }

    # Steps 12-13. The lock is released when this function returns.
    stage='start'
    systemctl start inudoge.service || { rollback 'cannot start service'; return "$UPDATE_FAILED"; }
    stage='final health'
    final_health >/dev/null || { rollback 'final health failed'; return "$UPDATE_FAILED"; }
    finish_update 'result=updated' ||
        { rollback 'cannot finalize update'; return "$UPDATE_FAILED"; }
}

# Record the deployed version before anything changes (C§8.6).
start_record() {
    local deployed engine
    [[ -d $BACKUP_DIR && ! -L $BACKUP_DIR && ! -L $UPDATE_DIR &&
       $(stat -c '%u:%g:%a' -- "$BACKUP_DIR") == 0:0:700 ]] &&
        install -d -o root -g root -m 0700 -- "$UPDATE_DIR" || return 1
    [[ -f $APP_DIR/REVISION && ! -L $APP_DIR/REVISION ]] &&
        deployed=$(cat -- "$APP_DIR/REVISION") &&
        [[ $deployed =~ ^[0-9a-f]{40}([0-9a-f]{24})?$ ]] || return 1
    engine=$(sha256sum -- "$ENGINE_BIN") || return 1
    RECORD=$UPDATE_DIR/update-$(date -u +%Y%m%dT%H%M%SZ).log
    [[ ! -e $RECORD && ! -L $RECORD ]] && (umask 077 && : >"$RECORD") || { RECORD=; return 1; }
    record "started=$(date -u +%Y-%m-%dT%H:%M:%SZ)" "admin=$ADMIN" "deployed=$deployed" \
        "deployed_engine_sha256=${engine%% *}"
}

usage() {
    ops_error 'usage: sudo deploy/update.sh'
}

main() {
    local pre commit status changes
    (( $# == 0 )) || { usage; return 2; }
    require_root || return 1
    admin_account || { ops_error 'run with sudo from the administrator account'; return 1; }
    # A signal stops only the running child, so steps 1-3 fail and abort as
    # usual; from step 4 update_locked handles it with a rollback.
    trap ':' INT TERM HUP

    stage='preflight'
    [[ -d $APP_DIR && ! -L $APP_DIR && -f $DB_PATH && ! -L $DB_PATH ]] ||
        { fail 'no installed program or database; use install.sh'; return 1; }
    lock_assembly || { fail 'program assembly busy'; return 1; }
    start_record || { fail 'cannot write the update record'; return 1; }

    # Step 1. Fast-forward only, from a clean working copy, so the recorded
    # commit is exactly what gets built.
    stage='pull'
    pre=$(as_admin git -C "$repo_root" rev-parse HEAD) &&
        record "pre_pull_commit=$pre" &&
        changes=$(as_admin git -C "$repo_root" status --porcelain --untracked-files=no) &&
        [[ -z $changes ]] &&
        as_admin git -C "$repo_root" pull --ff-only &&
        commit=$(as_admin git -C "$repo_root" rev-parse HEAD) &&
        record "commit=$commit" ||
        { abort 'git pull failed or the working copy has changes'; return 1; }

    # Step 2.
    stage='build and test'
    build_and_test || { abort 'build or local tests failed'; return 1; }

    # Step 3. Remove a leftover candidate, then assemble a new one.
    stage='assemble'
    rm -rf -- "$APP_DIR.new" && assemble_release "$APP_DIR.new" &&
        [[ $(cat -- "$APP_DIR.new/REVISION") == "$commit" ]] ||
        { abort 'version assembly failed'; return 1; }

    # Step 4. Without the lock nothing is switched or rolled back.
    stage='lock'
    with_operations_lock update update_locked
    status=$?
    case $status in
        0) printf 'inudoge: update complete (%s)\n' "$commit" >&2 ;;
        "$UPDATE_FAILED") return 1 ;;
        *) abort 'operations lock unavailable'; return 1 ;;
    esac
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    main "$@"
    exit $?
fi
