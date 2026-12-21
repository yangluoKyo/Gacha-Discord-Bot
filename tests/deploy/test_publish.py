"""Local static checks and independent dry runs. Never execute deploy scripts.

The embedded publication tool runs on temporary fixtures only, the same way
test_install.py runs the embedded release tool.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
PUBLISH = (DEPLOY / "publish.sh").read_text(encoding="utf-8")
TOOL = PUBLISH.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
SHELL = PUBLISH.replace(TOOL, "")
# The C§6.7 fingerprint, run as a fixed command independent of the scripts,
# like test_operations.py. common.sh is checked against it there.
FINGERPRINT = "find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum | sha256sum"


def body(name):
    """Return a shell function body, ending at the closing brace in column 0."""
    return SHELL.split(f"\n{name}() {{\n", 1)[1].split("\n}\n", 1)[0]


def words(text):
    return " ".join(text.replace("\\\n", " ").split())


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tool_path = self.root / "tool.py"
        self.tool_path.write_text(TOOL, encoding="utf-8")

    def ordered(self, text, *parts):
        text = words(text)
        for part in parts:
            part = words(part)
            self.assertIn(part, text)
            text = text.split(part, 1)[1]

    def tool(self, *args):
        return subprocess.run(["python3", "-I", str(self.tool_path), *map(str, args)],
                              capture_output=True, text=True, timeout=60)

    def ok(self, *args):
        result = self.tool(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def fails(self, *args, message=None):
        result = self.tool(*args)
        self.assertEqual(result.returncode, 1, result.stdout)
        if message:
            self.assertIn(message, result.stderr)
        return result.stderr

    # ---- fixtures -------------------------------------------------------

    CARDS = {
        "dragonmaid": [("1001", "[SR]tohru.jpg", "SR"), ("1002", "[SSR]kanna.png", "SSR")],
        "retired": [("2001", "[N]old.png", "N")],
    }

    def data(self, name="production", cards=None):
        """A complete data/ with the issued record, manifests, images and config."""
        cards = self.CARDS if cards is None else cards
        data = self.root / name / "data"
        for series, entries in cards.items():
            directory = data / "cards" / series
            directory.mkdir(parents=True)
            manifest = []
            for card_id, image, rarity in entries:
                (directory / image).write_bytes(f"{series}/{image}".encode())
                manifest.append({"id": card_id, "name": image.split("]")[1].split(".")[0],
                                 "rarity": rarity, "image_path": image, "weight": 1})
            self.write(directory / "cards.json", {"series": series, "cards": manifest})
        self.write(data / "cards/issued_series.json",
                   {"series": sorted(cards, key=str.encode)})
        (data / "config").mkdir()
        self.write(data / "config/settings.json", {"daily_reset_utc_hour": 9})
        self.write(data / "config/pool.json",
                   {"series": {"dragonmaid": {"active": True}, "retired": {"active": False}}})
        return data

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    def candidate(self, production):
        candidate = self.root / "staging" / "data"
        candidate.parent.mkdir(exist_ok=True)
        shutil.copytree(production, candidate, symlinks=True)
        return candidate

    def edit(self, data, series, change):
        path = data / "cards" / series / "cards.json"
        manifest = self.read(path)
        change(manifest)
        self.write(path, manifest)

    def add_series(self, data, series, entries):
        directory = data / "cards" / series
        directory.mkdir()
        manifest = []
        for card_id, image, rarity in entries:
            (directory / image).write_bytes(image.encode())
            manifest.append({"id": card_id, "name": "x", "rarity": rarity,
                             "image_path": image, "weight": 1})
        self.write(directory / "cards.json", {"series": series, "cards": manifest})
        record = data / "cards/issued_series.json"
        issued = self.read(record)
        issued["series"] = sorted(issued["series"] + [series], key=str.encode)
        self.write(record, issued)

    def fingerprint(self, data):
        result = subprocess.run(["bash", "-o", "pipefail", "-c", FINGERPRINT], cwd=data,
                                capture_output=True, text=True, timeout=10, check=True)
        return result.stdout.split()[0]

    # ---- AC1 locks and session ------------------------------------------

    def test_lock_order(self):
        # Publication lock outermost for the whole session, operations lock only
        # for step 1 and again for steps 4-8 (C§6.7, C§8.9).
        self.assertEqual(SHELL.count("with_publication_lock publish_session"), 1)
        self.ordered(body("main"), "require_root", "with_publication_lock publish_session",
                     "status=$?", "publication lock held by another session; candidate untouched")
        session = body("publish_session")
        self.ordered(session, "check_leftover", "with_operations_lock publish prepare_locked",
                     "candidate ready", "read -r answer", 'answer != publish',
                     'return "$PUBLISH_CANCELLED"', "with_operations_lock publish switch_locked")
        self.assertEqual(re.findall(r"with_operations_lock (\w+) (\w+)", SHELL),
                         [("publish", "prepare_locked"), ("publish", "switch_locked")])
        # A lost lock refuses to continue before step 1 and before any switch.
        self.ordered(body("prepare_locked"), "require_publication_lock && require_operations_lock",
                     "cp -a")
        switch = body("switch_locked")
        self.ordered(switch, "require_publication_lock && require_operations_lock",
                     "content_fingerprint", "stage='stop'",
                     "require_publication_lock && require_operations_lock", "rm -f -- \"$READY_MARKER\"")
        # The wait for the administrator holds only fd 8: no operations lock there.
        waiting = session.split("prepare_locked", 1)[1].split("switch_locked", 1)[0]
        self.assertNotIn("flock", waiting)

    def test_leftover_never_overwritten(self):
        leftover = body("check_leftover")
        self.ordered(leftover, "-e $CANDIDATE || -L $CANDIDATE || -e $BASELINE || -L $BASELINE",
                     "(( set_aside )) ||", "fail 'leftover staging/data or data.base",
                     "leftover-$(date -u +%Y%m%dT%H%M%SZ)", "[[ ! -e $dest && ! -L $dest ]]",
                     'mv -T -- "$CANDIDATE" "$dest/data"', 'mv -T -- "$BASELINE" "$dest/data.base"',
                     "elif (( set_aside )); then", "no leftover")
        # Only step 1 may remove its own partial copy; nothing else deletes a candidate.
        removals = re.findall(r'rm -rf -- "(\$\w+)"', SHELL)
        self.assertEqual(sorted(removals), ["$CANDIDATE", "$PREV_DIR"])
        prepare = body("prepare_locked")
        self.ordered(prepare, "cp -a", "content_fingerprint", "write_baseline", "return 0",
                     'rm -rf -- "$CANDIDATE"')
        self.ordered(body("main"), "--set-aside-leftover", "set_aside=1", "usage; return 2")

    # ---- AC2 step 1 and the step 4 baseline ------------------------------

    def test_copy_and_baseline_steps(self):
        self.ordered(body("prepare_locked"), "same_file_system",
                     'cp -a -- "$DATA_DIR" "$CANDIDATE"',
                     'base=$(content_fingerprint "$DATA_DIR")', 'write_baseline "$base"')
        self.ordered(body("same_file_system"), "! -L $DATA_DIR", "! -L $STAGING_DIR",
                     'stat -c %d -- "$STAGING_DIR"', 'stat -c %d -- "$DATA_DIR"')
        self.ordered(body("write_baseline"), "printf '%s\\n' \"$1\" >\"$BASELINE.tmp\"",
                     'chmod 0644', 'mv -T -- "$BASELINE.tmp" "$BASELINE"')
        self.ordered(body("switch_locked"), 'base=$(publish_tool baseline "$BASELINE")',
                     "data.base missing or invalid; redo from step 1",
                     'current=$(content_fingerprint "$DATA_DIR")',
                     '[[ $current == "$base" ]]',
                     "production content changed since step 1; redo from step 1")
        self.assertIn("set -o pipefail", (DEPLOY / "lib/common.sh").read_text(encoding="utf-8"))
        self.assertIn("deploy/lib/lock.sh", SHELL)

    def test_baseline_format(self):
        value = hashlib.sha256(b"x").hexdigest()
        base = self.root / "data.base"
        base.write_text(value + "\n")
        self.assertEqual(self.ok("baseline", base), value)
        for text in ("", value, value.upper() + "\n", value[:-1] + "\n", value + "\n\n",
                     value + " data\n", "sha256:" + value + "\n"):
            with self.subTest(text=text):
                base.write_text(text)
                self.fails("baseline", base, message="data.base")
        base.unlink()
        self.fails("baseline", base)  # missing
        base.mkdir()
        self.fails("baseline", base, message="data.base")
        base.rmdir()
        target = self.root / "real"
        target.write_text(value + "\n")
        base.symlink_to(target)
        self.fails("baseline", base, message="data.base")

    def test_baseline_decisions(self):
        # C§6.7 step 4 and C§11.4: other changes and restores of different content
        # abort, a restore of identical content or no change continues, and the
        # candidate and data.base stay byte for byte as they were.
        production = self.data()
        candidate = self.candidate(production)
        base = self.fingerprint(production)
        (candidate / "cards/dragonmaid/[R]new.png").write_bytes(b"unpublished")
        kept = {p.relative_to(candidate): p.read_bytes() for p in candidate.rglob("*")
                if p.is_file()}
        self.assertEqual(self.fingerprint(production), base)  # no change: continue
        # Restore of the same content: new inodes and times, identical bytes.
        archive = self.root / "archive"
        shutil.copytree(production, archive)
        shutil.rmtree(production)
        shutil.copytree(archive, production)
        os.utime(production / "config/settings.json", (0, 0))
        self.assertEqual(self.fingerprint(production), base)
        # Restore of different content, a renamed file or a changed config: abort.
        (production / "config/settings.json").write_text('{"daily_reset_utc_hour": 10}')
        self.assertNotEqual(self.fingerprint(production), base)
        shutil.rmtree(production)
        shutil.copytree(archive, production)
        (production / "cards/dragonmaid/[SR]tohru.jpg").rename(
            production / "cards/dragonmaid/[SR]Tohru.jpg")
        self.assertNotEqual(self.fingerprint(production), base)
        self.assertEqual({p.relative_to(candidate): p.read_bytes() for p in candidate.rglob("*")
                          if p.is_file()}, kept)
        self.assertFalse((production / "cards/dragonmaid/[R]new.png").exists())

    # ---- AC3 identity comparison ----------------------------------------

    def test_identity_allowed_changes(self):
        production = self.data()
        candidate = self.candidate(production)
        self.ok("compare", production, candidate)  # no change, e.g. a config-only publication
        self.write(candidate / "config/pool.json",
                   {"series": {"dragonmaid": {"active": False}, "retired": {"active": True}}})
        self.write(candidate / "config/settings.json", {"daily_reset_utc_hour": 3})

        def weight_and_name(manifest):
            manifest["cards"][0]["weight"] = 2
            manifest["cards"][1]["display_name"] = "Kanna Kamui"
            manifest["cards"].append({"id": "1003", "name": "elma", "rarity": "R",
                                      "image_path": "[R]elma.png", "weight": 1})
        self.edit(candidate, "dragonmaid", weight_and_name)
        (candidate / "cards/dragonmaid/[R]elma.png").write_bytes(b"new")
        self.add_series(candidate, "frieren", [("3001", "[UR]frieren.png", "UR")])
        self.ok("compare", production, candidate)

    def test_identity_rejections(self):
        production = self.data()

        def rejected(change, *messages):
            candidate = self.candidate(production)
            change(candidate)
            stderr = self.fails("compare", production, candidate)
            for message in messages:
                self.assertIn(message, stderr)
            shutil.rmtree(candidate)

        def remove_series(data):
            shutil.rmtree(data / "cards/retired")
            self.write(data / "cards/issued_series.json", {"series": ["dragonmaid"]})

        def swap(data):
            def change(manifest):
                first, second = manifest["cards"]
                first["id"], second["id"] = second["id"], first["id"]
            self.edit(data, "dragonmaid", change)

        def rename(data):
            (data / "cards/dragonmaid/[SR]tohru.jpg").rename(data / "cards/dragonmaid/[SR]Tohru.jpg")
            self.edit(data, "dragonmaid",
                      lambda m: m["cards"][0].update(image_path="[SR]Tohru.jpg"))

        def delete_definition_and_image(data):
            (data / "cards/dragonmaid/[SSR]kanna.png").unlink()
            self.edit(data, "dragonmaid", lambda m: m["cards"].pop(1))

        def move_series(data):
            # Same image name and rarity, but the id now belongs to another series.
            self.edit(data, "dragonmaid", lambda m: m["cards"].pop(0))
            (data / "cards/dragonmaid/[SR]tohru.jpg").rename(data / "cards/retired/[SR]tohru.jpg")
            self.edit(data, "retired", lambda m: m["cards"].append(
                {"id": "1001", "name": "tohru", "rarity": "SR",
                 "image_path": "[SR]tohru.jpg", "weight": 1}))

        rejected(remove_series, "series removed: retired", "card changed or removed: retired/2001")
        rejected(swap, "dragonmaid/1001", "dragonmaid/1002")
        rejected(rename, "card changed or removed: dragonmaid/1001")
        rejected(lambda d: self.edit(d, "dragonmaid", lambda m: m["cards"][1].update(rarity="UR")),
                 "card changed or removed: dragonmaid/1002")
        rejected(delete_definition_and_image, "card changed or removed: dragonmaid/1002")
        rejected(lambda d: (d / "cards/retired/[N]old.png").unlink(), "image missing: retired/2001")
        rejected(lambda d: (d / "cards/retired/[N]old.png").rename(d / "x"),
                 "image missing: retired/2001")
        rejected(move_series, "card changed or removed: dragonmaid/1001")
        # A new card reusing an original id elsewhere is a duplicate.
        rejected(lambda d: self.add_series(d, "frieren", [("1001", "[R]a.png", "R")]),
                 "candidate: duplicate id 1001", "dragonmaid/1001", "frieren/1001")

    def test_issued_record_on_both_sides(self):
        # Each side is checked alone, with no first-install exception (C§6.6, S§7.3).
        production = self.data()

        def broken(side, change, message):
            prod = self.root / "p"
            shutil.copytree(production, prod)
            candidate = self.candidate(production)
            try:
                change(prod if side == "production" else candidate)
                stderr = self.fails("compare", prod, candidate, message=message)
                self.assertIn(f"publish: {side}: ", stderr)
            finally:
                shutil.rmtree(prod)
                shutil.rmtree(candidate)

        record = "cards/issued_series.json"
        for side in ("production", "candidate"):
            with self.subTest(side=side):
                broken(side, lambda d: (d / record).unlink(), "FileNotFoundError")
                broken(side, lambda d: self.write(d / record, {"series": ["retired", "dragonmaid"]}),
                       "issued_series.json")
                broken(side, lambda d: self.write(
                    d / record, {"series": ["dragonmaid", "dragonmaid", "retired"]}),
                    "issued_series.json")
                broken(side, lambda d: self.write(d / record, {"series": ["dragonmaid"]}),
                       "does not match manifests: retired")
                broken(side, lambda d: self.write(
                    d / record, {"series": ["dragonmaid", "frieren", "retired"]}),
                    "does not match manifests: frieren")
                broken(side, lambda d: self.write(d / record, {"series": "dragonmaid"}),
                       "issued_series.json")
                broken(side, lambda d: self.write(d / record, {"series": ["Dragon"]}),
                       "issued_series.json")
                broken(side, lambda d: self.write(
                    d / record, {"series": ["dragonmaid", "retired"], "extra": 1}),
                    "issued_series.json")
                broken(side, lambda d: (d / record).write_text(
                    '{"series": ["dragonmaid", "retired"], "series": []}'), "duplicate key")
                broken(side, lambda d: (d / "cards/retired/cards.json").unlink(),
                       "retired/cards.json: FileNotFoundError")
                broken(side, lambda d: (d / "cards/stray.txt").write_text("x"), "cards/stray.txt")
                broken(side, lambda d: self.write(d / "cards/retired/cards.json",
                                                   {"series": "other", "cards": []}),
                       "retired/cards.json")
                broken(side, lambda d: self.edit(d, "retired",
                                                 lambda m: m["cards"][0].update(id="0201")),
                       "card id")
                broken(side, lambda d: self.edit(d, "retired",
                                                 lambda m: m["cards"][0].update(image_path="../x")),
                       "retired/2001")
        # Linked manifests or records cannot be compared reliably.
        candidate = self.candidate(production)
        target = self.root / "outside.json"
        target.write_text((candidate / record).read_text())
        (candidate / record).unlink()
        (candidate / record).symlink_to(target)
        self.fails("compare", production, candidate, message="candidate:")

    def test_identity_before_health(self):
        self.ordered(body("switch_locked"), "stage='identity'",
                     'publish_tool compare "$DATA_DIR" "$CANDIDATE"',
                     "stage='staging health'", "same_file_system",
                     'check_runtime_permissions "$CANDIDATE"', "run_engine health staging",
                     "stage='stop'")
        # The generator itself is run by the administrator during steps 2-3 only.
        self.assertNotIn("build_cards_json.py \"", SHELL)
        self.assertNotRegex(SHELL, r"issued_series\.json.*>")

    # ---- AC4 steps 5-8 order --------------------------------------------

    def test_switch_order(self):
        self.ordered(body("switch_locked"),
                     "systemctl is-active --quiet inudoge.service && was_active=1",
                     "[[ -e $READY_MARKER ]] && had_marker=1", "stopping=1",
                     'rm -f -- "$READY_MARKER"',
                     "systemctl stop inudoge.service && ! systemctl is-active --quiet inudoge.service",
                     'rm -rf -- "$PREV_DIR"',
                     'mv -T -- "$DATA_DIR" "$PREV_DIR"', "moved=1",
                     'mv -T -- "$CANDIDATE" "$DATA_DIR"', "moved=2",
                     "stage='production health'",
                     "check_runtime_permissions && run_engine health production",
                     "stage='archive content'", "before=$(archive_names)",
                     'name=$("$APP_DIR/deploy/backup.sh" content)', "committed=1",
                     'rm -f -- "$BASELINE"',
                     'touch -- "$READY_MARKER" && systemctl start inudoge.service',
                     "final_health", "published content version")
        # The service is started in exactly one place before the commit point:
        # withdrawal of a verified original, after its own health check.
        starts = [line for line in SHELL.splitlines() if "systemctl start" in line]
        self.assertEqual(len(starts), 2)
        self.ordered(body("withdraw"), "run_engine health production", "systemctl start")
        # The marker is only restored after the commit point or a verified withdrawal.
        touches = [line.strip() for line in SHELL.splitlines() if 'touch -- "$READY_MARKER"' in line]
        self.assertEqual(len(touches), 2)
        self.ordered(body("withdraw"), "run_engine health production", "(( had_marker ))",
                     'touch -- "$READY_MARKER"')

    def test_script_boundaries(self):
        subprocess.run(["bash", "-n"], input=PUBLISH, text=True, check=True)
        self.assertNotRegex(SHELL, r"DISCORD_TOKEN|ADMIN_WEBHOOK_URL|set -x|local/\.env|"
                                   r"inudoge\.env|deploy-commands")
        self.assertIn('source "$repo_root/deploy/lib/lock.sh" || exit 1', SHELL)
        self.assertIn('source "$repo_root/deploy/lib/engine.sh" || exit 1', SHELL)
        self.assertTrue(SHELL.rstrip().endswith('if [[ ${BASH_SOURCE[0]} == "$0" ]]; then\n'
                                                '    main "$@"\n    exit $?\nfi'))
        # Root never opens SQLite or runs the engine directly; health only.
        self.assertNotRegex(SHELL, r"\bsqlite3\b|\$ENGINE_BIN")
        self.assertEqual(sorted(re.findall(r"run_engine (\w+(?: \w+)?)", SHELL)),
                         ["health production", "health production", "health staging"])
        # The content version goes through the installed backup.sh, nested in the lock.
        self.assertEqual(re.findall(r'"\$APP_DIR/deploy/backup\.sh" (\w+)', SHELL), ["content"])
        # Never restore an old database, update program files or touch /opt.
        self.assertNotRegex(SHELL, r"backup\.sh\" restore|inudoge\.db|mv[^\n]*\$APP_DIR")
        self.assertTrue(os.access(DEPLOY / "publish.sh", os.X_OK))

    # ---- AC5 failure, withdrawal and interruption -----------------------

    def test_failures_before_stop(self):
        switch = body("switch_locked")
        before_stop = switch.split("stopping=1", 1)[0]
        # Nothing before the stop withdraws, stops or moves anything.
        self.assertNotRegex(before_stop, r"withdraw|systemctl stop|mv -T|rm -")
        failures = re.findall(r"\{ fail '([^']+)'; return \"\$PUBLISH_FAILED\"; \}", before_stop)
        self.assertGreaterEqual(len(failures), 8)
        self.assertIn("fail 'cannot block service start; nothing changed'", switch)

    def test_withdrawal_by_progress(self):
        switch = body("switch_locked")
        after_stop = switch.split("systemctl stop inudoge.service && !", 1)[1].split("committed=1", 1)[0]
        self.assertGreaterEqual(after_stop.count("withdraw '"), 5)
        withdraw = body("withdraw")
        self.ordered(withdraw, 'fail "$reason"', "systemctl stop inudoge.service",
                     "if systemctl is-active --quiet inudoge.service; then",
                     "hold 'service did not stop; nothing withdrawn'",
                     "if (( moved == 2 )); then", "set_aside_failed",
                     'mv -T -- "$DATA_DIR" "$FAILED_DIR" && moved=1',
                     "if (( moved == 1 )); then", 'mv -T -- "$PREV_DIR" "$DATA_DIR" && moved=0',
                     "check_runtime_permissions && run_engine health production",
                     "(( had_marker && was_active ))",
                     "systemctl start inudoge.service && final_health",
                     'rm -f -- "$READY_MARKER"', "health failed on the restored content",
                     "'inudoge content withdrawn'", "service: $(service_state)")
        # A failed move back never falls through to a start.
        self.assertIn("{ hold 'cannot move data.prev back'; return; }", withdraw)
        self.ordered(body("set_aside_failed"), "-e $FAILED_DIR || -L $FAILED_DIR",
                     "$FAILED_DIR-$(date -u +%Y%m%dT%H%M%SZ)",
                     "[[ ! -e $dest && ! -L $dest ]]", 'mv -T -- "$FAILED_DIR" "$dest"')
        self.ordered(body("hold"), "systemctl stop inudoge.service", 'rm -f -- "$READY_MARKER"',
                     "scene kept")

    def test_uncommitted_archive_isolated(self):
        self.ordered(body("switch_locked"), "before=$(archive_names)",
                     'if ! name=$("$APP_DIR/deploy/backup.sh" content); then',
                     'no_new_commit "$before"', "hold 'content commit uncertain",
                     "withdraw 'content archive failed'", "committed=1")
        self.ordered(body("no_new_commit"), "after=$(archive_names) || return 1",
                     "comm -13", "|| return 1", "*.sha256")
        for command, expected in (("true", 0), ("echo archive.sha256", 1),
                                  ("return 1", 1)):
            result = subprocess.run(["bash", "-c", 'source "$1"; archive_names(){ ' +
                                     command + '; }; no_new_commit ""', "bash",
                                     str(DEPLOY / "publish.sh")], cwd=self.root)
            self.assertEqual(result.returncode, expected)
        content = self.root / "content"
        content.mkdir()
        orphan = content / "inudoge-content-20261221T010000Z.tar.gz"
        orphan.write_bytes(b"incomplete")
        subprocess.run(["bash", "-c", 'source "$1"; BACKUP_DIR=$PWD; no_new_commit ""',
                        "bash", str(DEPLOY / "publish.sh")], cwd=self.root, check=True)
        self.assertFalse(orphan.exists())
        self.assertEqual(list(self.root.glob("uncommitted-*/" + orphan.name))[0].read_bytes(),
                         b"incomplete")

    def test_after_commit(self):
        switch = body("switch_locked")
        after = switch.split("committed=1", 1)[1]
        self.assertNotIn("withdraw", after)
        self.assertEqual(after.count("after_commit_failure '"), 2)
        commit = body("after_commit_failure")
        self.ordered(commit, "systemctl stop inudoge.service", 'rm -f -- "$READY_MARKER"',
                     "committed content kept")
        # Never switch back or restore the database after the commit point.
        self.assertNotRegex(commit, r"mv |PREV_DIR|backup\.sh|restore")

    def test_interruption(self):
        for dirs, stage, expected in (
            (["data", "candidate"], "switch", "withdraw-0"),
            (["prev", "candidate"], "switch", "withdraw-1"),
            (["prev", "data"], "switch", "withdraw-2"),
            (["prev", "data"], "archive content", "hold"),
            (["prev"], "switch", "hold"),
        ):
            with tempfile.TemporaryDirectory() as scene:
                for name in dirs:
                    (Path(scene) / name).mkdir()
                result = subprocess.run(["bash", "-c", """
source "$1"
DATA_DIR=data PREV_DIR=prev CANDIDATE=candidate READY_MARKER=marker
stopping=1 stage=$2
require_publication_lock(){ :; }
require_operations_lock(){ :; }
withdraw(){ echo withdraw-$moved; }
hold(){ echo hold; }
switch_interrupted
""", "bash", str(DEPLOY / "publish.sh"), stage], cwd=scene, text=True, capture_output=True)
                self.assertEqual(result.returncode, 3)
                self.assertEqual(result.stdout.strip(), expected)
        self.assertIn("trap switch_interrupted INT TERM HUP", body("switch_locked"))
        session = body("publish_session")
        self.ordered(session, "trap ':' INT TERM HUP", 'trap \'exit "$PUBLISH_CANCELLED"\' '
                     "INT TERM HUP", "read -r answer", "trap ':' INT TERM HUP")
        self.ordered(body("main"), "trap ':' INT TERM HUP", "with_publication_lock",
                     '"$PUBLISH_CANCELLED")', "staging/data and data.base kept")

    def test_signal_during_archive(self):
        for committed in (False, True):
            root = self.root / str(committed)
            for folder in ("data", "candidate", "deploy", "backups/content"):
                (root / folder).mkdir(parents=True)
            (root / "data/old").touch()
            (root / "candidate/new").touch()
            (root / "ready").touch()
            backup = root / "deploy/backup.sh"
            backup.write_text('#!/bin/bash\nkill -TERM "$PUBLISH_PID"\nexit ' +
                              ("0" if committed else "1") + "\n")
            backup.chmod(0o755)
            (root / "deploy/notify.sh").symlink_to("/bin/true")
            result = subprocess.run(["bash", "-c", """
source "$1" || exit 90
export PUBLISH_PID=$BASHPID
APP_DIR=$PWD DATA_DIR=data CANDIDATE=candidate BASELINE=base PREV_DIR=prev
STAGING_DIR=$PWD BACKUP_DIR=$PWD/backups READY_MARKER=ready FAILED_DIR=failed
systemctl(){ [[ $1 != is-active ]]; }
require_operations_lock(){ :; }
require_publication_lock(){ :; }
publish_tool(){ echo baseline; }
content_fingerprint(){ echo baseline; }
check_runtime_permissions(){ :; }
run_engine(){ :; }
switch_locked
""", "bash", str(DEPLOY / "publish.sh")], cwd=root, capture_output=True, text=True,
                                    env={"PATH": "/usr/bin:/bin"}, timeout=10)
            self.assertEqual(result.returncode, 3, result.stderr)
            self.assertTrue((root / ("data/new" if committed else "data/old")).exists())
            self.assertTrue((root / ("prev/old" if committed else "failed/new")).exists())
            self.assertEqual((root / "ready").exists(), not committed)

    def test_notifications(self):
        self.ordered(body("fail"), 'ops_error "publish failed at $stage: $1"',
                     '"$APP_DIR/deploy/notify.sh" \'inudoge publish failed\' "stage: $stage; $1"',
                     "return 1")
        # Only fixed titles and summaries: no command output is captured into a message.
        notify = [line for line in SHELL.splitlines() if "notify.sh" in line]
        self.assertEqual(len(notify), 2)
        for message in re.findall(r"fail '([^']+)'", SHELL) + re.findall(r'fail "([^"]+)"', SHELL):
            self.assertNotRegex(message, r"\$\((?!service_state)")
        stages = re.findall(r"stage='([^']+)'", SHELL)
        self.assertEqual(sorted(set(stages)), sorted({
            "publication lock", "leftover", "copy", "baseline", "identity", "staging health",
            "stop", "switch", "production health", "archive content", "withdraw", "start",
            "final health"}))


if __name__ == "__main__":
    unittest.main()
