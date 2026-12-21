#!/bin/bash
# Database snapshots, content versions, USB copies and restore (C§8.9).
#   backup.sh                     inudoge-backup.timer: database snapshot
#   backup.sh db                  database snapshot, reusing a held lock
#   backup.sh content             content version, only under a held lock
#   backup.sh usb MOUNTPOINT      copy the latest verified pair of each kind
#   backup.sh restore [--no-start] DB_ARCHIVE [CONTENT_ARCHIVE]
# Successful backups print the new archive name. Only verified pairs count.
# Each "A && B || handler" runs its handler when any step fails (SC2015). The
# single-quoted sh -c bodies expand in the child (SC2016). INUDOGE_LOCK_HELD is
# read as inherited from an outer lock holder (SC2031).
# shellcheck disable=SC2015,SC2016,SC2031
deploy_dir=$(dirname -- "${BASH_SOURCE[0]}") || exit 1
source "$deploy_dir/lib/lock.sh" || exit 1
source "$deploy_dir/lib/engine.sh" || exit 1
require_root || exit 1

# Shared with inudoge.service ConditionPathExists (TASK-0612).
READY_MARKER=$STATE_DIR/content-ready
TIMERS=(inudoge-backup.timer inudoge-check.timer)

# Every SQLite access and every file in db/ goes through the runtime account.
as_inudoge() {
    runuser -u inudoge -- /usr/bin/env -i PATH=/usr/bin:/bin "$@"
}

# backup_tool verify KIND PATH | latest KIND DIR | prune KIND DIR NEW
#             seal-db RAW DIR | seal-content DATA_DIR DIR | extract ARCHIVE DEST
backup_tool() {
    python3 -I - "$@" <<'PY'
import gzip
import hashlib
import os
import re
import shutil
import stat
import sys
import tarfile
import tempfile
import zlib
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

PATTERNS = {
    "db": re.compile(r"inudoge-db-(\d{8}T\d{6}Z)\.sqlite\.gz"),
    "content": re.compile(r"inudoge-content-(\d{8}T\d{6}Z)\.tar\.gz"),
}
NAMES = {"db": "inudoge-db-{}.sqlite.gz", "content": "inudoge-content-{}.tar.gz"}
REQUIRED = {"data/cards/issued_series.json", "data/config/settings.json",
            "data/config/pool.json"}
ERRORS = (ValueError, OSError, EOFError, zlib.error, tarfile.TarError)


class Invalid(ValueError):
    pass


def stamp(kind, name):
    match = PATTERNS[kind].fullmatch(name)
    if not match:
        raise Invalid(name)
    return datetime.strptime(match[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def regular(path):
    if not stat.S_ISREG(os.lstat(path).st_mode):
        raise Invalid(path)


def members(archive):
    """Map every entry of a content archive to its digest (None for directories)."""
    seen = {}
    with tarfile.open(archive, "r:gz") as tar:
        for info in tar:
            name, path = info.name, PurePosixPath(info.name)
            if (name != str(path) or path.is_absolute() or ".." in path.parts
                    or path.parts[0] != "data" or name in seen):
                raise Invalid(name)
            if info.isfile():
                seen[name] = hashlib.sha256(tar.extractfile(info).read()).hexdigest()
            elif info.isdir():
                seen[name] = None
            else:
                raise Invalid(name)
    for name in seen:
        if any(seen.get(str(parent), "") is not None
               for parent in PurePosixPath(name).parents[:-1]):
            raise Invalid(name)
    files = {name for name, value in seen.items() if value is not None}
    if "data" not in seen or not REQUIRED <= files:
        raise Invalid(archive)
    return seen


def tree(root):
    """The same mapping for a directory named data, rejecting special files."""
    def fail(error):
        raise error

    root = Path(root)
    result = {}
    for current, dirs, files in os.walk(root, onerror=fail):
        relative = Path(current).relative_to(root.parent).as_posix()
        result[relative] = None
        for name in dirs + files:
            mode = os.lstat(Path(current, name)).st_mode
            if stat.S_ISREG(mode):
                result[f"{relative}/{name}"] = digest(Path(current, name))
            elif not stat.S_ISDIR(mode):
                raise Invalid(name)
    return result


def verify(kind, path):
    path = Path(path)
    when = stamp(kind, path.name)
    checksum = path.with_name(path.name + ".sha256")
    regular(path)
    regular(checksum)
    # The record names the archive itself, so the pair can be checked elsewhere.
    if checksum.read_bytes() != f"{digest(path)}  {path.name}\n".encode():
        raise Invalid(path)
    if kind == "db":
        with gzip.open(path, "rb") as stream:
            if stream.read(16) != b"SQLite format 3\0":
                raise Invalid(path)
            while stream.read(1 << 20):
                pass
    else:
        members(path)
    return when


def committed(kind, directory):
    found = []
    for path in Path(directory).iterdir():
        if PATTERNS[kind].fullmatch(path.name):
            try:
                found.append((verify(kind, path), path.name))
            except ERRORS:
                continue  # Unverified or unknown files take no part in selection.
    return sorted(found)


def kept(kind, found, directory):
    names = [name for _, name in found]
    if kind == "content":
        return set(names[-3:])
    # Legacy snapshots have no extra marker. Preserve their daily eligibility.
    found = [(when, name) for when, name in found
             if not (directory / (name + ".extra")).exists()]
    names = [name for _, name in found]
    weeks = {}
    for when, name in found:  # Ascending, so the first per ISO week is the earliest.
        weeks.setdefault(when.isocalendar()[:2], name)
    return set(names[-7:]) | {weeks[week] for week in sorted(weeks)[-4:]}


def sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def seal(kind, directory, write, extra=False):
    """Publish the checksum last. Only a verified pair can be selected."""
    directory = Path(directory)
    name = NAMES[kind].format(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    final = directory / name
    record = directory / (name + ".sha256")
    marker = directory / (name + ".extra")
    with tempfile.TemporaryDirectory(dir=directory, prefix=".pending-") as tmp:
        partial = Path(tmp) / name
        checksum = Path(tmp) / record.name
        with partial.open("xb") as stream:
            write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        with checksum.open("x", encoding="ascii") as stream:
            stream.write(f"{digest(partial)}  {name}\n")
            stream.flush()
            os.fsync(stream.fileno())
        verify(kind, partial)
        if any(os.path.lexists(p) for p in (final, record, marker)):
            raise Invalid(name)
        os.link(partial, final)
        try:
            if extra:
                marker.touch(exist_ok=False)
            sync_dir(directory)
            os.link(checksum, record)
        except BaseException:
            if not record.exists():
                final.unlink(missing_ok=True)
                marker.unlink(missing_ok=True)
            raise
        sync_dir(directory)
    return name


def seal_db(raw, directory, schedule="extra"):
    def write(stream):
        with open(raw, "rb") as source, gzip.GzipFile(fileobj=stream, mode="wb", mtime=0,
                                                      filename="") as target:
            shutil.copyfileobj(source, target, 1 << 20)
    return seal("db", directory, write, extra=schedule != "daily")


def seal_content(data, directory):
    expected = tree(data)

    def write(stream):
        with tarfile.open(fileobj=stream, mode="w:gz", format=tarfile.PAX_FORMAT) as tar:
            tar.add(data, arcname="data")
        stream.flush()
        stream.seek(0)
        # Readable and complete: every file of data/ with identical bytes, nothing else.
        if members(stream.name) != expected:
            raise Invalid(data)
    return seal("content", directory, write)


def extract(archive, dest):
    dest = Path(dest)
    if any(dest.iterdir()):
        raise Invalid(dest)
    expected = members(archive)
    with tarfile.open(archive, "r:gz") as tar:
        for info in tar:
            target = dest / info.name
            if info.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(info) as source, open(target, "xb") as stream:
                shutil.copyfileobj(source, stream, 1 << 20)
                stream.flush()
                os.fsync(stream.fileno())
    if tree(dest / "data") != expected:
        raise Invalid(archive)


def main(command, *args):
    if command == "verify":
        verify(*args)
    elif command == "latest":
        kind, directory = args
        found = committed(kind, directory)
        if not found:
            raise Invalid(directory)
        print(found[-1][1])
    elif command == "prune":
        kind, directory, new = args
        found = committed(kind, directory)
        if new not in {name for _, name in found}:
            raise Invalid(new)
        keep = kept(kind, found, Path(directory)) | {new}
        for _, name in found:
            if name not in keep:
                (Path(directory) / name).unlink()
                (Path(directory) / (name + ".sha256")).unlink()
                if kind == "db":
                    (Path(directory) / (name + ".extra")).unlink(missing_ok=True)
                print(name)
    elif command == "seal-db":
        print(seal_db(*args))
    elif command == "seal-content":
        print(seal_content(*args))
    elif command == "extract":
        extract(*args)
    else:
        raise Invalid(command)


try:
    main(*sys.argv[1:])
except (TypeError, *ERRORS):
    sys.exit(1)
PY
}

# backups/ stays root:root 0700. Its two subdirectories are created on demand.
prepare_backup_dir() {
    local dir=$BACKUP_DIR/$1
    [[ -d $BACKUP_DIR && ! -L $BACKUP_DIR &&
       $(stat -c '%u:%g:%a' -- "$BACKUP_DIR") == 0:0:700 ]] ||
        { ops_error 'backup directory must be root:root 0700'; return 1; }
    [[ -e $dir || -L $dir ]] || mkdir -m 0700 -- "$dir" || return 1
    [[ -d $dir && ! -L $dir && $(stat -c '%u:%g:%a' -- "$dir") == 0:0:700 ]] ||
        { ops_error 'backup subdirectory must be root:root 0700'; return 1; }
}

# Runs under the operations lock. Steps follow C§8.9 database snapshot 1-4.
snapshot_db() {
    local db_dir=${DB_PATH%/*} snapshot raw name status=1
    prepare_backup_dir db || return 1
    [[ -f $DB_PATH && ! -L $DB_PATH ]] &&
        as_inudoge /bin/sh -c '[ -r "$1" ] && [ -w "$1" ]' sh "$DB_PATH" ||
        { ops_error 'database missing or not accessible'; return 1; }
    snapshot=$(as_inudoge mktemp "$db_dir/snapshot.XXXXXXXX") ||
        { ops_error 'cannot create snapshot file'; return 1; }
    raw=$BACKUP_DIR/db/.${snapshot##*/}
    if as_inudoge sqlite3 -bail "file:$DB_PATH?mode=rw" ".backup '$snapshot'" &&
        [[ $(as_inudoge sqlite3 -bail "$snapshot" 'PRAGMA quick_check;') == ok ]] &&
        mv -- "$snapshot" "$raw" && chown root:root -- "$raw" &&
        name=$(backup_tool seal-db "$raw" "$BACKUP_DIR/db" "${1:-extra}"); then
        status=0
    fi
    # Temporary files of this run only. A failed run never leaves a backup behind.
    rm -f -- "$snapshot" "$snapshot-wal" "$snapshot-shm" "$raw"
    (( status == 0 )) || { ops_error 'database snapshot failed'; return 1; }
    # Clean up only after the new pair is verified. The new snapshot is always kept.
    backup_tool prune db "$BACKUP_DIR/db" "$name" >/dev/null ||
        { ops_error 'database backup retention failed'; return 1; }
    printf '%s\n' "$name"
}

# First install step 9 and publication step 6 call this under their held lock.
archive_content() {
    local name
    require_operations_lock || return 1
    prepare_backup_dir content || return 1
    # Same rejection of links, special files and read errors as the fingerprint.
    content_fingerprint "$DATA_DIR" >/dev/null &&
        name=$(backup_tool seal-content "$DATA_DIR" "$BACKUP_DIR/content") ||
        { ops_error 'content archive failed'; return 1; }
    backup_tool prune content "$BACKUP_DIR/content" "$name" >/dev/null ||
        { ops_error 'content backup retention failed'; return 1; }
    printf '%s\n' "$name"
}

# Physical disk behind a path, so another partition of the system disk is refused.
disk_of() {
    local source parent
    source=$(findmnt -no SOURCE --target "$1") || return 1
    parent=$(lsblk -ndo PKNAME -- "$source") || return 1
    if [[ -n $parent ]]; then
        printf '%s\n' "$parent"
    else
        lsblk -ndo NAME -- "$source"
    fi
}

copy_to_usb() {
    local usb=$1 db content usb_disk system_disk
    mountpoint -q -- "$usb" && usb_disk=$(disk_of "$usb") && system_disk=$(disk_of /) &&
        [[ -n $usb_disk && $usb_disk != "$system_disk" &&
           $(stat -c %d -- "$usb") != "$(stat -c %d /)" &&
           $(stat -c %d -- "$usb") != "$(stat -c %d -- "$STATE_DIR")" ]] ||
        { ops_error 'USB mount check failed'; return 1; }
    db=$(backup_tool latest db "$BACKUP_DIR/db") &&
        content=$(backup_tool latest content "$BACKUP_DIR/content") ||
        { ops_error 'no verified backup to copy'; return 1; }
    cp -- "$BACKUP_DIR/db/$db" "$BACKUP_DIR/db/$db.sha256" \
        "$BACKUP_DIR/content/$content" "$BACKUP_DIR/content/$content.sha256" "$usb/" &&
        (CDPATH='' cd -- "$usb" && sha256sum --quiet -c -- "$db.sha256" &&
            sha256sum --quiet -c -- "$content.sha256") >/dev/null &&
        sync || { ops_error 'USB copy verification failed'; return 1; }
    umount -- "$usb" || { ops_error 'USB unmount failed'; return 1; }
    printf '%s\n' "$db" "$content"
}

# After the service stops, any failure keeps it stopped and blocked from starting.
restore_failed() {
    systemctl stop inudoge.service "${TIMERS[@]}"
    rm -f -- "$READY_MARKER"
    ops_error "restore failed: $1; service stopped, timers paused, scene kept in $2"
}

# Restore the newest verified content into an exclusive empty directory first.
restore_content() {
    local archive=$1 scene=$2 owner
    backup_tool extract "$archive" "$scene" || return 1
    # C§8.2: administrator-owned, read-only for the runtime account.
    owner=$(stat -c %u:%g -- "$STATE_DIR") &&
        chown -R -- "$owner" "$scene/data" &&
        find "$scene/data" -type d -exec chmod 0755 {} + &&
        find "$scene/data" -type f -exec chmod 0644 {} + &&
        check_runtime_permissions "$scene/data" || return 1
    if [[ -e $DATA_DIR || -L $DATA_DIR ]]; then
        mv -- "$DATA_DIR" "$scene/data.damaged" || return 1
    fi
    mv -- "$scene/data" "$DATA_DIR"
}

# Runs under the operations lock. Steps follow C§8.9 restore 1-8.
restore_backup() {
    local no_start=$1 db_archive=$2 content_archive=$3 latest scene tmp file
    backup_tool verify db "$db_archive" ||
        { ops_error 'database backup verification failed'; return 1; }
    if [[ -n $content_archive ]]; then
        backup_tool verify content "$content_archive" ||
            { ops_error 'content version verification failed'; return 1; }
        # Only the committed local directory is eligible inside STATE_DIR.
        # An administrator may also supply a verified off-device pair.
        if [[ $content_archive == "$STATE_DIR/"* &&
              ${content_archive%/*} != "$BACKUP_DIR/content" ]]; then
            ops_error 'content version outside committed directory'
            return 1
        fi
        latest=$(backup_tool latest content "$BACKUP_DIR/content") || {
            # An empty repository is legitimate after a disk replacement.
            [[ -d $BACKUP_DIR/content ]] && latest=$(find "$BACKUP_DIR/content" -maxdepth 1 \
                -name 'inudoge-content-*' -print -quit) && [[ -z $latest ]] ||
                { ops_error 'cannot establish latest content'; return 1; }
        }
        [[ -z $latest || ${content_archive##*/} > $latest ]] ||
            { [[ ${content_archive##*/} == "$latest" ]] &&
              cmp -s -- "$content_archive" "$BACKUP_DIR/content/$latest"; } ||
            { ops_error 'content version is not the newest committed version'; return 1; }
    elif [[ ! -f $READY_MARKER || -L $READY_MARKER ]]; then
        ops_error 'content not cleared for database-only restore'
        return 1
    fi
    [[ -d $STAGING_DIR && ! -L $STAGING_DIR &&
       $(stat -c %d -- "$STAGING_DIR") == "$(stat -c %d -- "$STATE_DIR")" ]] ||
        { ops_error 'staging must share the state file system'; return 1; }
    printf 'inudoge: restoring %s; draws recorded after this snapshot are lost\n' \
        "${db_archive##*/}" >&2

    # Step 1. The marker keeps a restart from opening unverified state.
    rm -f -- "$READY_MARKER" &&
        systemctl stop inudoge.service "${TIMERS[@]}" &&
        ! systemctl is-active --quiet inudoge.service ||
        { restore_failed 'cannot stop service' 'none'; return 1; }
    scene=$(mktemp -d "$STAGING_DIR/restore-XXXXXXXX") && chmod 0755 -- "$scene" ||
        { restore_failed 'cannot create restore directory' 'none'; return 1; }

    # Step 3. Without a content archive the production data/ stays as it is.
    if [[ -n $content_archive ]]; then
        restore_content "$content_archive" "$scene" ||
            { restore_failed 'content restore failed' "$scene"; return 1; }
    fi

    mkdir -m 0700 -- "$scene/db" ||
        { restore_failed 'cannot create database scene' "$scene"; return 1; }
    # Steps 4-5. root opens the archive, the runtime account writes db/.
    tmp=$(as_inudoge mktemp "${DB_PATH%/*}/restore.XXXXXXXX") &&
        as_inudoge /bin/sh -c 'exec gzip -dc > "$1"' sh "$tmp" < "$db_archive" ||
        { rm -f -- "$tmp"; restore_failed 'database decompression failed' "$scene"; return 1; }
    for file in "$DB_PATH" "$DB_PATH-wal" "$DB_PATH-shm"; do
        if [[ -e $file || -L $file ]]; then
            mv -- "$file" "$scene/db/" ||
                { restore_failed 'cannot isolate old database' "$scene"; return 1; }
        fi
    done
    mv -- "$tmp" "$DB_PATH" && chown inudoge:inudoge -- "${DB_PATH%/*}" "$DB_PATH" ||
        { restore_failed 'cannot place database' "$scene"; return 1; }

    # Steps 6-7.
    [[ $(as_inudoge sqlite3 -bail "$DB_PATH" 'PRAGMA quick_check;') == ok ]] ||
        { restore_failed 'quick_check failed' "$scene"; return 1; }
    # The caller must register the restored commands before step 7.
    if (( no_start )); then
        printf '%s\n' "$scene"
        return 0
    fi
    check_runtime_permissions && run_engine health production >/dev/null && touch -- "$READY_MARKER" ||
        { restore_failed 'health check failed' "$scene"; return 1; }
    systemctl start inudoge.service && final_health >/dev/null ||
        { restore_failed 'service start or final health failed' "$scene"; return 1; }

    # Step 8.
    resume_timers ||
        { restore_failed 'timers are not running' "$scene"; return 1; }
    printf '%s\n' "$scene"
}

usage() {
    ops_error 'usage: backup.sh [db | content | usb MOUNTPOINT | restore [--no-start] DB_ARCHIVE [CONTENT_ARCHIVE]]'
}

case ${1-} in
    '')
        (( $# == 0 )) || { usage; exit 2; }
        with_operations_lock timer snapshot_db daily ;;
    db)
        (( $# == 1 )) || { usage; exit 2; }
        with_operations_lock backup snapshot_db ;;
    content)
        (( $# == 1 )) && [[ ${INUDOGE_LOCK_HELD:-} == 1 ]] || { usage; exit 2; }
        with_operations_lock backup archive_content ;;
    usb)
        (( $# == 2 )) || { usage; exit 2; }
        with_operations_lock backup copy_to_usb "$2" ;;
    restore)
        shift
        no_start=0
        if [[ ${1-} == --no-start ]]; then
            no_start=1
            shift
        fi
        (( $# == 1 || $# == 2 )) || { usage; exit 2; }
        db_archive=$(realpath -e -- "$1") || { usage; exit 2; }
        content_archive=
        if (( $# == 2 )); then
            content_archive=$(realpath -e -- "$2") || { usage; exit 2; }
        fi
        with_operations_lock restore restore_backup "$no_start" "$db_archive" "$content_archive" ;;
    *)
        usage
        exit 2 ;;
esac
