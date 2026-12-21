#!/bin/bash
# Source from the caller's own deploy/lib directory. Never load either env file.
set -o pipefail

# Shared by the sourcing scripts, not exported to child processes.
# shellcheck disable=SC2034
{
    APP_DIR=/opt/inudoge
    STATE_DIR=/var/lib/inudoge
    SERVICE_SRC=$APP_DIR/systemd/inudoge.service
    SERVICE_DST=/etc/systemd/system/inudoge.service
    ENV_FILE=/etc/inudoge.env
    ENGINE_BIN=$APP_DIR/bin/inudoge-engine
    MIGRATION_DIR=$APP_DIR/sql
    DB_PATH=$STATE_DIR/db/inudoge.db
    DATA_DIR=$STATE_DIR/data
    STAGING_DIR=$STATE_DIR/staging
    CONFIG_DIR=$DATA_DIR/config
    CARDS_DIR=$DATA_DIR/cards
    LOG_DIR=$STATE_DIR/logs
    BACKUP_DIR=$STATE_DIR/backups
    MONITOR_DIR=$STATE_DIR/monitor
    UPDATE_MARKER=$STATE_DIR/update-in-progress
}

resume_timers() {
    local timer
    systemctl start inudoge-backup.timer inudoge-check.timer || return 1
    for timer in inudoge-backup.timer inudoge-check.timer; do
        systemctl is-enabled --quiet "$timer" &&
            systemctl is-active --quiet "$timer" || return 1
    done
}

# Only pass fixed diagnostics, never raw command output or credentials.
ops_error() {
    printf 'inudoge: %s\n' "$1" >&2
    return 1
}

require_root() {
    (( EUID == 0 )) || ops_error 'root privileges required'
}

# Check access as the service account, including directory traversal and
# replacement via a writable parent. No database is opened by this probe.
check_runtime_permissions() {
    local data=${1:-$DATA_DIR}
    sudo -u inudoge /usr/bin/env -i /bin/bash -c '
        engine=$1 db_dir=$2 data=$3
        [[ -f $engine && -x $engine && ! -w $engine && ! -w ${engine%/*} &&
           -d $db_dir && -x $db_dir && -w $db_dir &&
           -d $data && ! -L $data && ! -w ${data%/*} &&
           -d $data/cards && -d $data/config ]] || exit 1
        invalid=$(/usr/bin/find "$data" \( ! -readable -o -writable -o \
            \( -type d ! -executable \) -o \( ! -type f ! -type d \) \) \
            -printf x -quit) || exit 1
        [[ -z $invalid ]]
    ' bash "$ENGINE_BIN" "${DB_PATH%/*}" "$data" ||
        ops_error 'runtime permission check failed'
}

# C§6.7 uses the GNU sha256sum text format (including escaping and ./).
# Buffer the result so even a late read failure cannot publish a partial digest.
content_fingerprint() (
    local invalid digest
    [[ -d $1 && ! -L $1 ]] || return 1
    CDPATH='' cd -P -- "$1" || return 1
    invalid=$(find . ! -type f ! -type d -printf x -quit) || return 1
    [[ -z $invalid ]] || return 1
    digest=$(find . -type f -print0 | LC_ALL=C sort -z |
        xargs -0 -r sha256sum | sha256sum) || return 1
    printf '%s\n' "${digest%% *}"
)
