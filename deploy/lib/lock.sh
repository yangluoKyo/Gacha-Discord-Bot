#!/bin/bash
# Each callback includes its own failure handling. A subshell closes only its
# copies of the descriptors on return/exit. Never flock -u a shared descriptor.
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh" || return 1

OPS_LOCK=/run/lock/inudoge.lock
PUBLICATION_LOCK=/run/lock/inudoge-publish.lock

# Serialize install/update preparation without blocking scheduled operations.
# The outer script retains fd 7 through the last switch or rollback.
ASSEMBLY_LOCK=/run/lock/inudoge-assembly.lock
lock_assembly() {
    exec 7>"$ASSEMBLY_LOCK" && flock -n 7
}

# Check the open file description, not just an inherited environment flag or
# the existence of a locked file. Reacquiring here could hide a lost lock.
_holds_lock() {
    [[ /proc/self/fd/$1 -ef $2 ]] &&
        grep -Eq '^lock:.* FLOCK +ADVISORY +WRITE ' "/proc/self/fdinfo/$1"
}

require_publication_lock() {
    _holds_lock 8 "$PUBLICATION_LOCK" || ops_error 'publication lock lost'
}

require_operations_lock() {
    if [[ ${INUDOGE_LOCK_HELD:-} != 1 ]] || ! _holds_lock 9 "$OPS_LOCK"; then
        ops_error 'operations lock lost'
    fi
}

# Wrap the whole publication session. Its copy and switch callbacks each use
# with_operations_lock publish, leaving only fd 8 open while editing.
with_publication_lock() (
    [[ ${INUDOGE_LOCK_HELD:-} != 1 ]] || return 1
    exec 8>"$PUBLICATION_LOCK" || return 1
    flock -n 8 || return 1
    "$@"
)

# with_operations_lock MODE CALLBACK [ARGS...]
# Reserve 75 for a skipped check, distinct from a failing check callback.
# check.sh owns the single skip log.
with_operations_lock() (
    local mode=$1
    shift
    case $mode in
        backup|restore)
            if [[ ${INUDOGE_LOCK_HELD:-} == 1 ]]; then
                require_operations_lock || return 1
                "$@"
                return $?
            fi ;;
        publish) require_publication_lock || return 1 ;;
        update|timer|check) ;;
        *) ops_error 'invalid lock mode'; return 1 ;;
    esac

    if [[ $mode == check ]]; then
        { exec 9>"$OPS_LOCK" && flock -n 9; } 2>/dev/null || return 75
    else
        [[ ${INUDOGE_LOCK_HELD:-} != 1 ]] || return 1
        exec 9>"$OPS_LOCK" || return 1
        if [[ $mode == timer ]]; then
            flock -w 3600 9 || return 1
        else
            flock 9 || return 1
        fi
    fi
    export INUDOGE_LOCK_HELD=1
    if [[ $mode == publish ]]; then
        require_publication_lock || return 1
    fi
    "$@"
)
