"""Local static checks and independent dry runs. Never execute deploy scripts.

The embedded backup tool runs on temporary fixtures only, the same way
test_monitoring.py runs the embedded check logic.
"""

import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
BACKUP = (DEPLOY / "backup.sh").read_text(encoding="utf-8")
TOOL = BACKUP.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
SHELL = BACKUP.replace(TOOL, "")


def body(name):
    """Return a shell function body, ending at the closing brace in column 0."""
    return SHELL.split(f"\n{name}() {{\n", 1)[1].split("\n}\n", 1)[0]


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tool_path = self.root / "tool.py"
        self.tool_path.write_text(TOOL, encoding="utf-8")

    def ordered(self, text, *parts):
        for part in parts:
            self.assertIn(part, text)
            text = text.split(part, 1)[1]

    def tool(self, *args):
        return subprocess.run(["python3", "-I", str(self.tool_path), *map(str, args)],
                              capture_output=True, text=True, timeout=60)

    def ok(self, *args):
        result = self.tool(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def fails(self, *args):
        self.assertEqual(self.tool(*args).returncode, 1)

    # ---- fixtures -------------------------------------------------------

    def data_tree(self, parent):
        data = Path(parent) / "data"
        files = {
            "cards/issued_series.json": json.dumps({"issued": ["dragonmaid"]}).encode(),
            "cards/dragonmaid/cards.json": b'{"cards": []}',
            "cards/dragonmaid/[SSR]kanna.png": b"\x89PNG fake",
            "cards/retired/cards.json": b'{"cards": [], "retired": true}',
            "config/settings.json": b"{}",
            "config/pool.json": b'{"series": ["dragonmaid"]}',
        }
        for name, content in files.items():
            (data / name).parent.mkdir(parents=True, exist_ok=True)
            (data / name).write_bytes(content)
        (data / "cards/empty").mkdir()
        return data

    def pair(self, directory, kind, stamp, content=None):
        name = (f"inudoge-db-{stamp}.sqlite.gz" if kind == "db"
                else f"inudoge-content-{stamp}.tar.gz")
        path = Path(directory) / name
        if kind == "db":
            path.write_bytes(gzip.compress(content or b"SQLite format 3\0" + stamp.encode()))
        else:
            src = self.root / f"src-{stamp}"
            self.data_tree(src)
            with tarfile.open(path, "w:gz") as tar:
                tar.add(src / "data", arcname="data")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        path.with_name(name + ".sha256").write_text(f"{digest}  {name}\n")
        return name

    def malicious(self, entries):
        path = self.root / "bad.tar.gz"
        with tarfile.open(path, "w:gz") as tar:
            for name, kind, payload in entries:
                info = tarfile.TarInfo(name)
                info.type = kind
                if kind == tarfile.SYMTYPE:
                    info.linkname = payload
                    tar.addfile(info)
                elif kind == tarfile.DIRTYPE:
                    tar.addfile(info)
                else:
                    info.size = len(payload)
                    tar.addfile(info, io.BytesIO(payload))
        return path

    # ---- static boundaries ---------------------------------------------

    def test_script_boundaries(self):
        subprocess.run(["bash", "-n"], input=BACKUP, text=True, cwd=self.root, check=True)
        compile(TOOL, "backup_tool", "exec")
        self.assertNotRegex(BACKUP, r"DISCORD_TOKEN|ADMIN_WEBHOOK_URL|REPO_ROOT|set -x|inudoge\.env")
        self.ordered(SHELL, 'source "$deploy_dir/lib/lock.sh" || exit 1',
                     'source "$deploy_dir/lib/engine.sh" || exit 1', "require_root || exit 1")
        # Every SQLite access and db/ temporary file uses the runtime account.
        self.assertIn("runuser -u inudoge -- /usr/bin/env -i", body("as_inudoge"))
        for line in SHELL.splitlines():
            if re.search(r"\bsqlite3\b|mktemp \"\$(db_dir|\{DB_PATH)", line):
                self.assertIn("as_inudoge", line)
        unit = (DEPLOY / "systemd/inudoge-backup.service").read_text()
        self.assertIn("ExecStart=/opt/inudoge/deploy/backup.sh\n", unit)
        ready = re.search(r"ConditionPathExists=(\S+)",
                          (DEPLOY / "systemd/inudoge.service").read_text())[1]
        self.assertEqual(ready, "/var/lib/inudoge/content-ready")
        self.assertIn("READY_MARKER=$STATE_DIR/content-ready", SHELL)

    def test_lock_modes(self):
        dispatch = SHELL.split("\ncase ${1-} in\n", 1)[1]
        self.ordered(dispatch, "'')", "(( $# == 0 ))", "with_operations_lock timer snapshot_db",
                     "db)", "with_operations_lock backup snapshot_db",
                     "content)", "[[ ${INUDOGE_LOCK_HELD:-} == 1 ]]",
                     "with_operations_lock backup archive_content",
                     "usb)", "with_operations_lock backup copy_to_usb",
                     "restore)", "--no-start", "realpath -e",
                     "with_operations_lock restore restore_backup")
        self.ordered(body("archive_content"), "require_operations_lock || return 1")
        self.assertNotRegex(SHELL, r"\bflock\b|exec [89]>")

    def test_snapshot_steps(self):
        self.ordered(body("prepare_backup_dir"), "! -L $BACKUP_DIR", "stat -c '%u:%g:%a'",
                     "== 0:0:700", "mkdir -m 0700", "== 0:0:700")
        self.ordered(body("snapshot_db"), "prepare_backup_dir db", "-f $DB_PATH && ! -L $DB_PATH",
                     "as_inudoge /bin/sh -c '[ -r \"$1\" ] && [ -w \"$1\" ]'",
                     'as_inudoge mktemp "$db_dir/snapshot.XXXXXXXX"',
                     'as_inudoge sqlite3 -bail "file:$DB_PATH?mode=rw" ".backup \'$snapshot\'"',
                     "as_inudoge sqlite3 -bail \"$snapshot\" 'PRAGMA quick_check;'", "== ok",
                     'mv -- "$snapshot" "$raw"', 'chown root:root -- "$raw"',
                     'backup_tool seal-db "$raw" "$BACKUP_DIR/db" "${1:-extra}"', "status=0",
                     'rm -f -- "$snapshot" "$snapshot-wal" "$snapshot-shm" "$raw"',
                     "(( status == 0 )) ||", "return 1",
                     'backup_tool prune db "$BACKUP_DIR/db" "$name"', 'printf \'%s\\n\' "$name"')

    # ---- database snapshots --------------------------------------------

    def test_database_snapshot(self):
        # Uncheckpointed WAL rows must be in the consistent snapshot (C§8.9).
        live = self.root / "inudoge.db"
        writer = sqlite3.connect(live)
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("CREATE TABLE draws (id INTEGER PRIMARY KEY, card TEXT)")
        writer.executemany("INSERT INTO draws (card) VALUES (?)", [("A",), ("B",)])
        writer.commit()
        self.assertGreater((self.root / "inudoge.db-wal").stat().st_size, 0)
        raw = self.root / "snapshot.raw"
        subprocess.run(["sqlite3", "-bail", f"file:{live}?mode=rw", f".backup '{raw}'"],
                       check=True, timeout=10)
        writer.close()
        check = subprocess.check_output(["sqlite3", "-bail", raw, "PRAGMA quick_check;"], text=True)
        self.assertEqual(check.strip(), "ok")
        for leftover in ("-wal", "-shm"):
            Path(f"{raw}{leftover}").unlink(missing_ok=True)

        backups = self.root / "backups"
        backups.mkdir()
        name = self.ok("seal-db", raw, backups, "daily")
        self.assertRegex(name, r"^inudoge-db-\d{8}T\d{6}Z\.sqlite\.gz$")
        self.assertEqual(sorted(p.name for p in backups.iterdir()), [name, name + ".sha256"])
        subprocess.run(["sha256sum", "--quiet", "-c", name + ".sha256"], cwd=backups, check=True)
        restored = self.root / "restored.db"
        restored.write_bytes(gzip.decompress((backups / name).read_bytes()))
        with sqlite3.connect(restored) as db:
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT card FROM draws ORDER BY id").fetchall(),
                             [("A",), ("B",)])
        self.ok("verify", "db", backups / name)

        # A record for another name, damage, a missing record or a non-SQLite stream fail.
        moved = backups / name.replace("T", "X", 1)
        record = (backups / (name + ".sha256")).read_text()
        for broken in ("other", "damaged", "orphan", "plain"):
            target = self.root / broken
            target.mkdir()
            copy = target / name
            shutil.copy(backups / name, copy)
            text = record
            if broken == "other":
                text = record.replace(name, "inudoge-db-20000101T000000Z.sqlite.gz")
            elif broken == "damaged":
                copy.write_bytes(copy.read_bytes()[:-9] + b"corrupted")
            elif broken == "plain":
                copy.write_bytes(gzip.compress(b"not a database"))
                text = f"{hashlib.sha256(copy.read_bytes()).hexdigest()}  {name}\n"
            if broken != "orphan":
                (target / (name + ".sha256")).write_text(text)
            self.fails("verify", "db", copy)
        self.assertFalse(moved.exists())

    def test_snapshot_never_overwrites(self):
        raw = self.root / "raw"
        raw.write_bytes(b"SQLite format 3\0data")
        backups = self.root / "backups"
        backups.mkdir()
        now = datetime.now(timezone.utc)
        taken = [f"inudoge-db-{(now + timedelta(seconds=s)):%Y%m%dT%H%M%SZ}.sqlite.gz"
                 for s in range(-1, 4)]
        for name in taken:
            (backups / name).write_bytes(b"existing")
        self.fails("seal-db", raw, backups)
        self.assertEqual(sorted(p.name for p in backups.iterdir()), sorted(taken))
        self.assertTrue(all((backups / n).read_bytes() == b"existing" for n in taken))

    # ---- content versions ----------------------------------------------

    def test_content_version(self):
        data = self.data_tree(self.root / "state")
        backups = self.root / "backups"
        backups.mkdir()
        name = self.ok("seal-content", data, backups)
        self.assertRegex(name, r"^inudoge-content-\d{8}T\d{6}Z\.tar\.gz$")
        subprocess.run(["sha256sum", "--quiet", "-c", name + ".sha256"], cwd=backups, check=True)
        with tarfile.open(backups / name) as tar:
            files = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
            dirs = {m.name for m in tar if m.isdir()}
        expected = {f"data/{p.relative_to(data).as_posix()}": p.read_bytes()
                    for p in data.rglob("*") if p.is_file()}
        self.assertEqual(files, expected)
        self.assertIn("data/cards/empty", dirs)
        self.assertIn("data/cards/retired/cards.json", files)  # retired series included

        # Missing issued-series record or config, links and special files are refused.
        for case in ("issued", "settings", "symlink", "fifo"):
            bad = self.data_tree(self.root / case)
            if case == "issued":
                (bad / "cards/issued_series.json").unlink()
            elif case == "settings":
                (bad / "config/settings.json").unlink()
            elif case == "symlink":
                (bad / "cards/link.png").symlink_to(bad / "cards/dragonmaid/[SSR]kanna.png")
            else:
                os.mkfifo(bad / "cards/pipe")
            out = self.root / f"out-{case}"
            out.mkdir()
            self.fails("seal-content", bad, out)
            self.assertEqual(list(out.iterdir()), [])  # no partial or uncommitted files
        self.ordered(body("archive_content"), 'content_fingerprint "$DATA_DIR"',
                     'backup_tool seal-content "$DATA_DIR" "$BACKUP_DIR/content"',
                     'backup_tool prune content "$BACKUP_DIR/content" "$name"')
        self.assertNotRegex(SHELL, r"STAGING_DIR/data\b|data\.prev|data\.base|data\.failed")

    # ---- retention ------------------------------------------------------

    def test_interruption_at_content_commit(self):
        ns = {}
        exec(TOOL.split("\ntry:\n    main(")[0], ns)
        data = self.data_tree(self.root / "state")
        link = os.link
        for published in (False, True):
            directory = self.root / str(published)
            directory.mkdir()

            def interrupt(src, dst):
                if dst.suffix != ".sha256":
                    return link(src, dst)
                self.assertEqual(ns["committed"]("content", directory), [])
                if published:
                    link(src, dst)
                raise OSError("interrupted at checksum publication")

            with patch.object(os, "link", side_effect=interrupt):
                with self.assertRaisesRegex(OSError, "checksum publication"):
                    ns["seal_content"](data, directory)
            self.assertEqual(len(ns["committed"]("content", directory)), int(published))

    def test_database_retention(self):
        backups = self.root / "db"
        backups.mkdir()
        names = {}
        for day in range(1, 32):
            names[day] = self.pair(backups, "db", f"202612{day:02d}T090000Z")
        update = self.pair(backups, "db", "20261230T120000Z")  # pre-update snapshot
        (backups / (update + ".extra")).touch()
        # Unverified files never count and are never cleaned up.
        orphan = backups / "inudoge-db-20261115T090000Z.sqlite.gz"
        orphan.write_bytes(gzip.compress(b"SQLite format 3\0"))
        stray = backups / "inudoge-db-20261116T090000Z.sqlite.gz.sha256"
        stray.write_text("0" * 64 + "  inudoge-db-20261116T090000Z.sqlite.gz\n")
        corrupt = self.pair(backups, "db", "20261117T090000Z")
        (backups / corrupt).write_bytes(b"garbage")
        partial = backups / ".inudoge-db-20261118T090000Z.sqlite.gz.partial"
        partial.write_bytes(b"x")
        newest_unverified = backups / "inudoge-db-20270101T090000Z.sqlite.gz"
        newest_unverified.write_bytes(b"not verified")

        self.fails("prune", "db", backups, newest_unverified.name)
        self.assertEqual(len(list(backups.glob("*.sha256"))), 34)
        self.ok("prune", "db", backups, names[31])
        # Newest seven plus the earliest of each of the latest four ISO weeks.
        keep = {names[d] for d in (31, 30, 29, 28, 27, 26, 25, 21, 14, 7)}
        remaining = {p.name for p in backups.iterdir()}
        expected = (keep | {n + ".sha256" for n in keep}
                    | {orphan.name, stray.name, corrupt, corrupt + ".sha256", partial.name,
                       newest_unverified.name})
        self.assertEqual(remaining, expected)
        self.assertEqual(self.ok("latest", "db", backups), names[31])

        # A just-created snapshot is kept even if older names sort after it.
        self.ok("prune", "db", backups, names[7])
        self.assertIn(names[7], {p.name for p in backups.iterdir()})

    def test_extra_snapshots_preserve_daily_history(self):
        db = self.root / "db"
        db.mkdir()
        daily = [self.pair(db, "db", f"202612{day}T000000Z") for day in range(15, 22)]
        for hour in range(1, 8):
            new = self.pair(db, "db", f"20261221T{hour:02}0000Z")
            (db / (new + ".extra")).touch()
            self.ok("prune", "db", db, new)
            self.assertEqual({p.name for p in db.glob("*.gz")}, set(daily + [new]))
        self.assertEqual(len(list(db.glob("*.extra"))), 1)

    def test_iso_week_boundary(self):
        backups = self.root / "db"
        backups.mkdir()
        start = datetime(2026, 11, 23, 9)  # Monday of ISO week 48
        names = [self.pair(backups, "db", f"{start + timedelta(days=d):%Y%m%dT%H%M%SZ}")
                 for d in range(0, 50, 3)]
        self.ok("prune", "db", backups, names[-1])
        kept = {p.name for p in backups.glob("*.gz")}
        # 2026 has 53 ISO weeks: W51 starts 12-14, W52 12-21, W53 12-28, 2027-W01 01-04.
        # Their earliest snapshots are 12-14, 12-23, 12-29 and 01-04. W50 (12-08) is dropped.
        weekly = {f"inudoge-db-{d}T090000Z.sqlite.gz"
                  for d in ("20261214", "20261223", "20261229", "20270104")}
        self.assertEqual(kept, set(names[-7:]) | weekly)
        self.assertIn("inudoge-db-20261214T090000Z.sqlite.gz", kept - set(names[-7:]))

    def test_content_retention(self):
        backups = self.root / "content"
        backups.mkdir()
        names = [self.pair(backups, "content", f"2026121{d}T183000Z") for d in range(5)]
        self.ok("prune", "content", backups, names[-1])
        self.assertEqual(sorted(p.name for p in backups.iterdir()),
                         sorted(names[-3:] + [n + ".sha256" for n in names[-3:]]))

    # ---- USB copies -----------------------------------------------------

    def test_usb_copy(self):
        backups = self.root / "db"
        backups.mkdir()
        good = self.pair(backups, "db", "20261217T090000Z")
        bad = self.pair(backups, "db", "20261218T090000Z")
        (backups / bad).write_bytes(b"damaged after the checksum")
        self.assertEqual(self.ok("latest", "db", backups), good)
        empty = self.root / "empty"
        empty.mkdir()
        self.fails("latest", "content", empty)
        self.ordered(body("copy_to_usb"), 'mountpoint -q -- "$usb"', 'disk_of "$usb"',
                     "disk_of /", '$usb_disk != "$system_disk"', 'stat -c %d -- "$usb"',
                     "ops_error 'USB mount check failed'; return 1",
                     'backup_tool latest db "$BACKUP_DIR/db"',
                     'backup_tool latest content "$BACKUP_DIR/content"', "return 1",
                     'cp -- "$BACKUP_DIR/db/$db" "$BACKUP_DIR/db/$db.sha256"',
                     '"$BACKUP_DIR/content/$content.sha256" "$usb/"', 'cd -- "$usb"',
                     'sha256sum --quiet -c -- "$db.sha256"',
                     'sha256sum --quiet -c -- "$content.sha256"', "sync ||", "return 1",
                     'umount -- "$usb"')
        self.ordered(body("disk_of"), "findmnt -no SOURCE --target", "lsblk -ndo PKNAME",
                     "lsblk -ndo NAME")

    # ---- restore --------------------------------------------------------

    def test_restore_content_extract(self):
        data = self.data_tree(self.root / "state")
        backups = self.root / "backups"
        backups.mkdir()
        name = self.ok("seal-content", data, backups)
        scene = self.root / "restore-1"
        scene.mkdir()
        self.ok("extract", backups / name, scene)
        for path in data.rglob("*"):
            twin = scene / "data" / path.relative_to(data)
            self.assertEqual(path.is_dir(), twin.is_dir())
            if path.is_file():
                self.assertEqual(path.read_bytes(), twin.read_bytes())
        self.assertEqual(len(list(data.rglob("*"))), len(list((scene / "data").rglob("*"))))
        # The directory must be new and empty.
        self.fails("extract", backups / name, scene)

        cases = {
            "traversal": [("data", tarfile.DIRTYPE, b""), ("data/../evil", tarfile.REGTYPE, b"x")],
            "absolute": [("/data/evil", tarfile.REGTYPE, b"x")],
            "outside": [("other/file", tarfile.REGTYPE, b"x")],
            "symlink": [("data", tarfile.DIRTYPE, b""), ("data/link", tarfile.SYMTYPE, "/etc")],
            "no parent": [("data/cards/issued_series.json", tarfile.REGTYPE, b"{}")],
            "duplicate": [("data", tarfile.DIRTYPE, b""), ("data/a", tarfile.REGTYPE, b"1"),
                          ("data/a", tarfile.REGTYPE, b"2")],
            "missing record": [("data", tarfile.DIRTYPE, b""), ("data/config", tarfile.DIRTYPE, b""),
                               ("data/config/settings.json", tarfile.REGTYPE, b"{}"),
                               ("data/config/pool.json", tarfile.REGTYPE, b"{}")],
        }
        for label, entries in cases.items():
            with self.subTest(label):
                archive = self.malicious(entries)
                dest = self.root / f"dest-{label}"
                dest.mkdir()
                self.fails("extract", archive, dest)
                self.assertEqual(list(dest.iterdir()), [])
                self.assertFalse((self.root / "evil").exists())

    def test_restore_steps(self):
        restore = body("restore_backup")
        self.ordered(restore, 'backup_tool verify db "$db_archive"', "return 1",
                     'backup_tool verify content "$content_archive"', "return 1",
                     'backup_tool latest content "$BACKUP_DIR/content"',
                     '${content_archive##*/} > $latest', "return 1",
                     'stat -c %d -- "$STAGING_DIR"', '"$(stat -c %d -- "$STATE_DIR")"',
                     "draws recorded after this snapshot are lost",
                     # Step 1
                     'rm -f -- "$READY_MARKER"', 'systemctl stop inudoge.service "${TIMERS[@]}"',
                     "! systemctl is-active --quiet inudoge.service",
                     'mktemp -d "$STAGING_DIR/restore-XXXXXXXX"', 'chmod 0755 -- "$scene"',
                     # Step 3
                     "if [[ -n $content_archive ]]", 'restore_content "$content_archive" "$scene"',
                     # Steps 4-5
                     'as_inudoge mktemp "${DB_PATH%/*}/restore.XXXXXXXX"',
                     "as_inudoge /bin/sh -c 'exec gzip -dc > \"$1\"' sh \"$tmp\" < \"$db_archive\"",
                     'for file in "$DB_PATH" "$DB_PATH-wal" "$DB_PATH-shm"',
                     'mv -- "$file" "$scene/db/"', 'mv -- "$tmp" "$DB_PATH"',
                     'chown inudoge:inudoge -- "${DB_PATH%/*}" "$DB_PATH"',
                     # Steps 6-7
                     "as_inudoge sqlite3 -bail \"$DB_PATH\" 'PRAGMA quick_check;'", "== ok",
                     "if (( no_start ))", "return 0",
                     "run_engine health production", 'touch -- "$READY_MARKER"',
                     "systemctl start inudoge.service && final_health",
                     # Step 8
                     "resume_timers", "restore_failed 'timers are not running'")
        self.assertEqual(SHELL.count("restore_failed '"), 11)
        self.ordered(body("restore_failed"), "systemctl stop inudoge.service",
                     'rm -f -- "$READY_MARKER"', "ops_error")
        self.ordered(body("restore_content"), 'backup_tool extract "$archive" "$scene"',
                     'stat -c %u:%g -- "$STATE_DIR"', 'chown -R -- "$owner" "$scene/data"',
                     "-type d -exec chmod 0755", "-type f -exec chmod 0644",
                     'check_runtime_permissions "$scene/data" || return 1',
                     "if [[ -e $DATA_DIR || -L $DATA_DIR ]]",
                     'mv -- "$DATA_DIR" "$scene/data.damaged"', 'mv -- "$scene/data" "$DATA_DIR"')
        # Restore creates no content version and never touches the publication copy.
        self.assertNotIn("seal-content", restore + body("restore_content"))
        self.assertNotIn("content_fingerprint", restore + body("restore_content"))

    def test_restore_orchestration(self):
        # Run the actual restore functions and archive tool on disposable trees.
        # Replace only identity, service and engine boundaries.
        funcs = BACKUP.split("# backup_tool verify", 1)[1].split("backup_tool() {", 1)[1]
        funcs = "backup_tool() {" + funcs.split("\nusage() {")[0]
        stubs = r"""
set -o pipefail
STATE_DIR=$PWD STAGING_DIR=$PWD/staging DATA_DIR=$PWD/data
BACKUP_DIR=$PWD/backups DB_PATH=$PWD/db/live READY_MARKER=$PWD/content-ready
TIMERS=(backup.timer check.timer)
as_inudoge(){ "$@"; }
systemctl(){ echo "$*" >> calls; [[ $1 != is-active ]]; }
check_runtime_permissions(){ test -d "${1:-$DATA_DIR}"; }
chown(){ :; }
ops_error(){ echo "$*" >&2; return 1; }
run_engine(){ echo health >> calls; }
final_health(){ echo final >> calls; }
resume_timers(){ echo timers >> calls; }
restore_backup "$@"
"""
        for case in ("damaged", "missing", "blocked", "nested", "isolated", "intact"):
            state = self.root / case
            data = self.data_tree(state)
            (state / "staging/data").mkdir(parents=True)
            (state / "staging/data.base").write_text("keep")
            (state / "db").mkdir()
            for ext in ("", "-wal", "-shm"):
                (state / ("db/live" + ext)).write_text("old")
            db = state / "backups/db"
            content = state / "backups/content"
            for folder in db, content:
                folder.mkdir(parents=True)
            raw = state / "raw"
            with sqlite3.connect(raw) as connection:
                connection.execute("CREATE TABLE example(id INTEGER)")
            connection.close()
            snap = db / self.ok("seal-db", raw, db)
            archive = ""
            if case in ("damaged", "missing", "isolated"):
                if case == "isolated":
                    content = state / "backups/uncommitted"
                    content.mkdir()
                archive = str(content / self.ok("seal-content", data, content))
                shutil.rmtree(data if case == "missing" else data / "cards/retired")
            elif case != "blocked":
                (state / "content-ready").touch()
            proc = subprocess.run(["bash", "-c", funcs + stubs, "bash",
                                   str(int(case == "nested")), str(snap), archive],
                                  cwd=state, capture_output=True, text=True, timeout=15,
                                  env={"PATH": "/usr/bin:/bin"})
            self.assertEqual((state / "staging/data.base").read_text(), "keep")
            if case in ("blocked", "isolated"):
                self.assertNotEqual(proc.returncode, 0)
                self.assertFalse((state / "calls").exists())
                continue
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((data / "cards/retired/cards.json").exists())
            self.assertEqual((state / "db/live").read_bytes(), raw.read_bytes())
            scene = Path(proc.stdout.strip())
            for ext in ("", "-wal", "-shm"):
                self.assertEqual((scene / ("db/live" + ext)).read_text(), "old")
            self.assertEqual((state / "content-ready").exists(), case != "nested")
            calls = (state / "calls").read_text()
            self.assertEqual("health" in calls, case != "nested")
            self.assertEqual("start inudoge.service" in calls, case != "nested")

    def test_both_restore_paths(self):
        # Content path: archive, unpack into a fresh directory, swap, identical tree.
        state = self.root / "state"
        data = self.data_tree(state)
        content = self.root / "content"
        content.mkdir()
        version = self.ok("seal-content", data, content)
        shutil.rmtree(data / "cards/dragonmaid")  # damaged production content
        scene = state / "staging/restore-x"
        scene.mkdir(parents=True)
        publication = state / "staging/data.base"
        publication.write_text("f" * 64 + "\n")
        self.ok("extract", content / version, scene)
        os.rename(data, scene / "data.damaged")
        os.rename(scene / "data", data)
        self.assertEqual((data / "cards/dragonmaid/cards.json").read_bytes(), b'{"cards": []}')
        self.assertEqual(publication.read_text(), "f" * 64 + "\n")
        self.assertFalse((data / "cards/dragonmaid/cards.json.partial").exists())

        # Intact-content path: only the database changes, the content tree stays.
        before = {p: p.read_bytes() for p in data.rglob("*") if p.is_file()}
        db = self.root / "db"
        db.mkdir()
        raw = self.root / "raw.db"
        with sqlite3.connect(raw) as conn:
            conn.execute("CREATE TABLE t (v)")
            conn.execute("INSERT INTO t VALUES (1)")
        conn.close()
        snapshot = self.ok("seal-db", raw, db)
        restored = self.root / "restored.db"
        with (db / snapshot).open("rb") as stream, restored.open("wb") as out:
            subprocess.run(["gzip", "-dc"], stdin=stream, stdout=out, check=True)
        check = subprocess.check_output(["sqlite3", "-bail", restored, "PRAGMA quick_check;"],
                                        text=True)
        self.assertEqual(check.strip(), "ok")
        self.assertEqual(before, {p: p.read_bytes() for p in data.rglob("*") if p.is_file()})


if __name__ == "__main__":
    unittest.main()
