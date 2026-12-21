"""Local static checks and independent dry runs. Never execute deploy scripts."""

import ast
import gzip
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
UNITS = DEPLOY / "systemd"
NOTIFY = (DEPLOY / "notify.sh").read_text(encoding="utf-8")
CHECK = (DEPLOY / "check.sh").read_text(encoding="utf-8")


class MonitoringTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def ordered(self, text, *parts):
        for part in parts:
            self.assertIn(part, text)
            text = text.split(part, 1)[1]

    def test_units(self):
        # Compare all sections and repeated directives with the six C§8.3 blocks.
        doc = next((DEPLOY.parent / "docs").glob("*核心设计*.md")).read_text(encoding="utf-8")
        section = doc.split('<a id="core-8-3">')[1].split('<a id="core-8-4">')[0]
        blocks = re.findall(r"\*\*.*?`(inudoge[^`]+)`\*\*.*?```ini\n(.*?)```", section, re.S)
        self.assertEqual(len(blocks), 6)
        self.assertEqual({p.name for p in UNITS.iterdir()}, {name for name, _ in blocks})
        for name, expected in blocks:
            actual = (UNITS / name).read_text(encoding="utf-8")
            if name == "inudoge.service":
                expected = expected.replace("StartLimitIntervalSec=300", (
                    "ConditionPathExists=/var/lib/inudoge/content-ready\n"
                    "ConditionPathIsDirectory=/var/lib/inudoge/data\nStartLimitIntervalSec=300"))
            elif name == "inudoge-notify@.service":
                expected = expected.replace("ExecStart=", (
                    "ExecCondition=/usr/bin/systemctl is-failed --quiet %i\nExecStart="))
            self.assertEqual([line for line in actual.splitlines() if not line.startswith("#")],
                             expected.splitlines(), name)

    def test_unit_verification(self):
        # Offline systemd parser with inert executable placeholders only.
        units = shutil.copytree(UNITS, self.root / "etc/systemd/system", copy_function=shutil.copyfile)
        for target in ("sysinit", "basic", "shutdown", "timers", "time-sync", "network-online"):
            (units / f"{target}.target").write_text("[Unit]\nDefaultDependencies=no\n")
        for name in ("usr/bin/node", "usr/bin/systemctl", "opt/inudoge/deploy/backup.sh",
                     "opt/inudoge/deploy/notify.sh", "opt/inudoge/deploy/check.sh"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(mode=0o755)
        subprocess.run(["systemd-analyze", "verify", "--man=no", "--generators=no",
                        f"--root={self.root}", *(p.name for p in units.glob("inudoge*"))],
                       cwd=self.root, check=True)

    def test_start_guard(self):
        unit = (UNITS / "inudoge.service").read_text()
        marker = self.root / re.search(r"ConditionPathExists=/(.*)", unit)[1]
        data = self.root / re.search(r"ConditionPathIsDirectory=/(.*)", unit)[1]

        def allowed():
            return subprocess.run(["systemd-analyze", "condition", "--quiet",
                                   f"ConditionPathExists={marker}", f"ConditionPathIsDirectory={data}"],
                                  cwd=self.root).returncode == 0

        data.mkdir(parents=True)
        for ready in (False, True, False, True):  # install, verified, switch, verified rollback
            if ready:
                marker.touch()
            else:
                marker.unlink(missing_ok=True)
            for _ in range(2):  # independent re-read after restart
                self.assertEqual(allowed(), ready)
        data.rmdir()
        self.assertFalse(allowed())

    def test_script_boundaries(self):
        for script in (CHECK, NOTIFY):
            subprocess.run(["bash", "-n"], input=script, text=True, cwd=self.root, check=True)
            ast.parse(script.split("<<'PY'\n")[1].split("\nPY\n")[0])
            self.ordered(script, 'BASH_SOURCE[0]', "require_root || exit 1", "python3 -I -")
            self.assertNotRegex(script, r"REPO_ROOT|set -x|/etc/inudoge\.env")
        self.assertNotRegex(CHECK, r"ADMIN_WEBHOOK_URL|inudoge-admin|curl|sqlite3")
        self.ordered(NOTIFY, "/lib/common.sh", "2>/dev/null", "/etc/inudoge-admin.env",
                     "os.O_NOFOLLOW", "st_uid", "st_gid", "0o600", 'key != "ADMIN_WEBHOOK_URL"',
                     'url.scheme != "https"', 'query["wait"] = "true"', "DISCORD_TOKEN",
                     "ADMIN_WEBHOOK_URL", "sys.exit(1)", "allowed_mentions",
                     "json.dumps(webhook())", "json.dumps(payload)", '"curl", "--disable"',
                     '"--config", "-"', 'input=config.encode()', "stderr=subprocess.DEVNULL")
        self.assertNotIn("webhook()", NOTIFY.split("subprocess.run(")[1])
        self.assertNotIn("export ", NOTIFY)

    def test_lock_and_health(self):
        self.ordered(CHECK, 'source "$deploy_dir/lib/lock.sh"', 'source "$deploy_dir/lib/engine.sh"',
                     "check_status() {", "run_engine health production >/dev/null || health=failed",
                     '"$health" "$STATE_DIR" "$BACKUP_DIR/db" "$MONITOR_DIR"', 'health != "ok"',
                     "with_operations_lock check check_status", "status=$?", "status == 75")
        skip = CHECK.split("status == 75")[1]
        self.assertEqual(skip.count("跳过"), 1)
        self.ordered(skip, "systemd-cat", "exit 0", 'exit "$status"')
        self.assertNotRegex(skip, r"notify|MONITOR_DIR|run_engine")
        self.assertEqual(CHECK.count("run_engine"), 1)

    def test_delivery(self):
        self.ordered(NOTIFY, "if ! python3", "result.returncode != 0 or status != b\"200\"",
                     "sys.exit(1)", "json.loads(body)", 'message.get("id")',
                     'not isinstance(message_id, str) or not re.fullmatch(r"[1-9][0-9]*", message_id)',
                     "sys.exit(1)", "then", "ops_error 'notification delivery failed' 2>&1 | "
                     "systemd-cat -t inudoge-notify", "exit 0")
        self.assertNotIn("$", NOTIFY.split("\nthen\n")[1])
        # Independent confirmation cases. No HTTP requests, even to a test endpoint.
        for rc, status, body, expected in (
            (0, 200, '{"id":"123"}', True), (28, 200, '{"id":"123"}', False),
            (0, 204, "", False), (0, 500, '{"id":"123"}', False),
            (0, 200, "bad", False), (0, 200, '{}', False), (0, 200, '{"id":0}', False),
        ):
            try:
                message_id = json.loads(body)["id"]
                confirmed = rc == 0 and status == 200 and isinstance(message_id, str) and (
                    message_id.isascii() and message_id.isdecimal() and int(message_id) > 0)
            except (KeyError, ValueError):
                confirmed = False
            self.assertEqual(confirmed, expected)

    def test_disk_thresholds(self):
        self.ordered(CHECK, "os.statvfs(path)", "available = fs.f_bavail * fs.f_frsize",
                     "return fs.f_bavail * 10 < fs.f_blocks or available < 1024**3",
                     "disk_low(state_dir)")
        gib = 2**30
        for free, total, low in ((gib, 10*gib, False), (2*gib, 20*gib, False),
                                 (2*gib-1, 20*gib, True), (gib-1, 5*gib, True),
                                 (gib-1, 20*gib, True), (gib+1, 5*gib, False)):
            self.assertEqual(free * 10 < total or free < 1024**3, low)

    def test_backup_selection(self):
        self.ordered(CHECK, '".sha256"', "is_symlink()", "checksum.is_file()",
                     "filename != path.name", 'hashlib.file_digest(stream, "sha256")',
                     "gzip.open", r"SQLite format 3\0", "while stream.read",
                     'directory.glob("inudoge-db-*.sqlite.gz")', "reverse=True",
                     "inudoge-db-%Y%m%dT%H%M%SZ.sqlite.gz", "timezone.utc",
                     "0 <= age <= 36 * 3600 and valid_snapshot(path)", "return False",
                     "except", "continue", "return True", "backup_overdue(Path(backups)")
        self.assertNotIn("mtime", CHECK)
        # Independent archive pair in C§8.9 format, no SQLite connection.
        db = self.root / "db"
        db.mkdir()
        snapshot = db / "inudoge-db-20261217T090000Z.sqlite.gz"
        snapshot.write_bytes(gzip.compress(b"SQLite format 3\0fixture"))
        checksum = snapshot.with_name(snapshot.name + ".sha256")
        digest = hashlib.sha256(snapshot.read_bytes()).hexdigest()
        checksum.write_text(f"{digest}  {snapshot.name}\n")
        (self.root / "content").mkdir()
        (self.root / "content/inudoge-content-20261218T090000Z.tar.gz").touch()
        (db / "inudoge-db-20261218T090000Z.sqlite.gz").touch()
        start = datetime(2026, 12, 17, 9, tzinfo=timezone.utc)

        def overdue(seconds):
            for sidecar in db.glob("inudoge-db-*.sqlite.gz.sha256"):
                archive = sidecar.with_suffix("")
                expected = hashlib.sha256(archive.read_bytes()).hexdigest()
                if sidecar.read_text().split() != [expected, archive.name]:
                    continue
                self.assertTrue(gzip.decompress(archive.read_bytes()).startswith(b"SQLite format 3\0"))
                stamp = datetime.strptime(archive.name, "inudoge-db-%Y%m%dT%H%M%SZ.sqlite.gz")
                age = seconds + (start - stamp.replace(tzinfo=timezone.utc)).total_seconds()
                if 0 <= age <= 36 * 3600:
                    return False
            return True

        for age in (-1, 0, 129599, 129600, 129601):
            self.assertEqual(overdue(age), age in (-1, 129601))
        snapshot.write_bytes(b"damaged")
        self.assertTrue(overdue(60))

    def test_state_changes(self):
        self.ordered(CHECK, 'Path(monitor) / "checks.json"', "json.loads(state.read_text",
                     "except FileNotFoundError:", "previous = {}", "'异常' if failed else '恢复正常'",
                     "for item, failed in current.items() if previous.get(item, False) != failed",
                     "if previous != current:", "dir=monitor", "json.dump(current, tmp)",
                     "os.fsync", "os.replace(tmp.name, state)", 'print("\\n".join(changes))',
                     'if [[ -n $changes ]]', '"$deploy_dir/notify.sh"', '"$changes" || :')
        state = self.root / "checks.json"
        for current, expected in (
            ([True, False, False], {0: True}),
            ([True, False, False], {}),
            ([True, True, True], {1: True, 2: True}),
            ([False, True, False], {0: False, 2: False}),
            ([False, False, False], {1: False}),
            ([False, False, False], {}),
        ):
            previous = json.loads(state.read_text()) if state.exists() else [False] * 3
            changes = {i: flag for i, flag in enumerate(current) if previous[i] != flag}
            self.assertEqual(changes, expected)
            tmp = self.root / "new"
            tmp.write_text(json.dumps(current))
            tmp.replace(state)  # persists regardless of notification delivery


if __name__ == "__main__":
    unittest.main()
