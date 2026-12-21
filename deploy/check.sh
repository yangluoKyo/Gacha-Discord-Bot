#!/bin/bash
deploy_dir=$(dirname -- "${BASH_SOURCE[0]}") || exit 1
source "$deploy_dir/lib/lock.sh" || exit 1
source "$deploy_dir/lib/engine.sh" || exit 1
require_root || exit 1

# Invoked indirectly by with_operations_lock after flock succeeds.
# shellcheck disable=SC2317
check_status() {
    local health=ok changes
    run_engine health production >/dev/null || health=failed
    changes=$(python3 -I - "$health" "$STATE_DIR" "$BACKUP_DIR/db" "$MONITOR_DIR" 2>/dev/null <<'PY'
import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path


def disk_low(path):
    fs = os.statvfs(path)
    available = fs.f_bavail * fs.f_frsize
    return fs.f_bavail * 10 < fs.f_blocks or available < 1024**3


def valid_snapshot(path):
    checksum = path.with_name(path.name + ".sha256")
    if (path.is_symlink() or checksum.is_symlink()
            or not path.is_file() or not checksum.is_file()):
        return False
    if not re.fullmatch(r"inudoge-db-[0-9]{8}T[0-9]{6}Z\.sqlite\.gz", path.name):
        return False
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if checksum.read_bytes() != f"{digest}  {path.name}\n".encode():
        return False
    # Read through the gzip trailer without opening SQLite as root.
    with gzip.open(path, "rb") as stream:
        if stream.read(16) != b"SQLite format 3\0":
            return False
        while stream.read(1024 * 1024):
            pass
    return True


def backup_overdue(directory, now):
    for path in sorted(directory.glob("inudoge-db-*.sqlite.gz"), reverse=True):
        try:
            stamp = datetime.strptime(path.name, "inudoge-db-%Y%m%dT%H%M%SZ.sqlite.gz")
            age = now - int(stamp.replace(tzinfo=timezone.utc).timestamp())
            if 0 <= age <= 36 * 3600 and valid_snapshot(path):
                return False
        except (ValueError, OSError, EOFError, zlib.error):
            # An incomplete or damaged pair cannot hide a prior successful backup.
            continue
    return True


_, health, state_dir, backups, monitor = sys.argv
current = {
    "引擎健康": health != "ok",
    "磁盘空间": disk_low(state_dir),
    "数据库备份时效": backup_overdue(Path(backups), int(time.time())),
}
state = Path(monitor) / "checks.json"
try:
    previous = json.loads(state.read_text(encoding="utf-8"))
except FileNotFoundError:
    previous = {}
changes = [f"{item} {'异常' if failed else '恢复正常'}"
           for item, failed in current.items() if previous.get(item, False) != failed]

# Record transitions under the lock before delivery, even if Discord is down.
if previous != current:
    tmp = tempfile.NamedTemporaryFile(mode="w", dir=monitor, delete=False)
    try:
        with tmp:
            json.dump(current, tmp)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, state)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
print("\n".join(changes))
PY
    ) || { ops_error 'monitor check failed'; return 1; }

    if [[ -n $changes ]]; then
        "$deploy_dir/notify.sh" 'inudoge 定时检查' "$changes" || :
    fi
}

with_operations_lock check check_status
status=$?
if (( status == 75 )); then
    printf '%s\n' '跳过本轮检查，未取得运维锁' | systemd-cat -t inudoge-check
    exit 0
fi
exit "$status"
