"""Local static checks and independent dry runs. Never execute deploy scripts.

The embedded update tool runs on temporary fixtures, the same way
test_install.py runs the embedded release tool. The dry runs load update.sh
into a bash process that only defines its functions, replace every command
with a system effect (systemctl, units, engine, registration, backup.sh,
notify.sh, git, build, assembly, the lock) by a logging stub, point all paths
into a temporary directory and call main, update_locked or rollback there.
Nothing runs as root, and no service, database, account or Discord is touched.
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
UPDATE = (DEPLOY / "update.sh").read_text(encoding="utf-8")
INSTALL = (DEPLOY / "install.sh").read_text(encoding="utf-8")
TOOL = UPDATE.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
SHELL = UPDATE.replace(TOOL, "")

# Stubs for every command with an effect outside the temporary directory.
# FAIL holds tokens: "name" fails every call, "name#N" only the N-th call.
HARNESS = r'''
source "$REPO/deploy/update.sh" || exit 90
APP_DIR=$T/opt/inudoge
STATE_DIR=$T/state
BACKUP_DIR=$STATE_DIR/backups
READY_MARKER=$STATE_DIR/content-ready
UPDATE_MARKER=$STATE_DIR/update-in-progress
ASSEMBLY_LOCK=$T/assembly.lock
sync() { [[ $1 != -d ]] || ! _hit record; }
DB_PATH=$STATE_DIR/db/inudoge.db
UPDATE_DIR=$BACKUP_DIR/updates
RECORD=$T/record
export BACKUP_DIR
_hit() {
    local n=$1 c
    c=$(( $(cat "$T/count.$n" 2>/dev/null || echo 0) + 1 ))
    echo "$c" >"$T/count.$n"
    [[ " $FAIL " == *" $n "* || " $FAIL " == *" $n#$c "* ]]
}
_ver() { cat "$APP_DIR/version" 2>/dev/null || echo none; }
_log() { printf '%s\n' "$*" >>"$LOG"; }
require_root() { :; }
admin_account() { ADMIN=admin; }
require_operations_lock() { _log lock-check; ! _hit lockcheck; }
with_operations_lock() { _log "with_operations_lock $1"; _hit lock && return 1; "${@:2}"; }
start_record() { RECORD=$T/record; record deployed=old; }
as_admin() {
    _log "as_admin $*"
    case "$*" in
        *rev-parse*) _hit revparse && return 1; echo "c$(cat "$T/count.revparse")" ;;
        *status*) [[ " $FAIL " != *" dirty "* ]] || echo ' M bot/index.js' ;;
        *pull*) ! _hit pull ;;
        *) return 1 ;;
    esac
}
build_and_test() { _log build_and_test; ! _hit build; }
assemble_release() {
    _log "assemble_release $1"
    _hit assemble && return 1
    mkdir -- "$1" && echo new >"$1/version" && echo c2 >"$1/REVISION" && mkdir "$1/deploy" &&
        cp "$T/backup.sh" "$1/deploy/backup.sh"
}
systemctl() {
    _log "systemctl $*"
    case "$1:${*: -1}" in
        stop:inudoge.service) _hit stop && return 1; rm -f -- "$T/active" ;;
        start:inudoge.service)
            [[ -f $UPDATE_MARKER && -f $READY_MARKER ]] || return 1
            _hit start && return 1; touch -- "$T/active" ;;
        is-active:inudoge.service) [[ -f $T/active ]] ;;
        is-enabled:*|is-active:*) ! _hit timers ;;
        *) return 0 ;;
    esac
}
mv() {
    local c
    _hit mv && return 1
    command mv "$@" || return 1
    c=$(cat "$T/count.mv")
    [[ " $FAIL " != *" signal-mv#$c "* ]] || kill -TERM $$
}
install_units() { _log "install_units $(_ver)"; ! _hit units; }
schema_count() {
    _log schema_count
    _hit schema && return 1
    if [[ $(cat "$T/count.schema") == 1 ]]; then echo "$BEFORE"; else echo "$AFTER"; fi
}
run_engine() {
    _log "run_engine $* $(_ver)"
    if [[ $1 == migrate ]]; then
        [[ " $FAIL " != *" signal-migrate "* ]] || kill -TERM $$
        _hit migrate && return 1
        printf '{"schema_version": %s, "applied_count": %s}\n' "$AFTER" "$APPLIED"
    else
        ! _hit health
    fi
}
check_runtime_permissions() { _log check_runtime_permissions; ! _hit perms; }
register_commands() { _log "register_commands $(_ver)"; ! _hit register; }
final_health() { _log "final_health $(_ver)"; ! _hit final; }
notify() { _log "notify $1 | $2"; }
"$@"
'''

# Installed backup.sh of each version: logs the call and seals a real pair.
BACKUP = r'''#!/bin/bash
c=$(( $(cat "$T/count.backup" 2>/dev/null || echo 0) + 1 ))
echo "$c" >"$T/count.backup"
printf 'backup.sh[%s] %s\n' "$(cat "$(dirname -- "$0")/../version")" "$*" >>"$LOG"
[[ " $FAIL " != *" backup "* && " $FAIL " != *" backup#$c "* ]] || exit 1
case $1 in
    db)
        name=inudoge-db-20261221T000000Z.sqlite.gz
        mkdir -p -- "$BACKUP_DIR/db" && echo snapshot >"$BACKUP_DIR/db/$name" &&
            (cd -- "$BACKUP_DIR/db" && sha256sum -- "$name" >"$name.sha256")
        [[ " $FAIL " != *" bad-checksum "* ]] || echo broken >"$BACKUP_DIR/db/$name"
        echo "$name" ;;
    restore) rm -f -- "$T/state/content-ready"; echo "$T/state/staging/restore-x" ;;
esac
'''


def body(name):
    """Return a shell function body, ending at the closing brace in column 0."""
    return SHELL.split(f"\n{name}() {{\n", 1)[1].split("\n}\n", 1)[0]


def words(text):
    return " ".join(text.replace("\\\n", " ").split())


class UpdateTest(unittest.TestCase):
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

    # ---- dry-run fixtures -----------------------------------------------

    def run_update(self, command="update_locked", fail="", before="1", after="1",
                   applied="0", failed_scene=False, new=True):
        """Run one function of update.sh against stubs in a fresh directory."""
        base = Path(tempfile.mkdtemp(dir=self.root))
        backup = base / "backup.sh"
        backup.write_text(BACKUP, encoding="utf-8")
        backup.chmod(0o755)
        versions = {"inudoge": "old", "inudoge.prev": "older"}
        if new:
            versions["inudoge.new"] = "new"
        if failed_scene:
            versions["inudoge.failed"] = "earlier-failure"
        for name, version in versions.items():
            (base / "opt" / name / "deploy").mkdir(parents=True)
            (base / "opt" / name / "version").write_text(version + "\n")
            (base / "opt" / name / "deploy/backup.sh").write_text(BACKUP, encoding="utf-8")
            (base / "opt" / name / "deploy/backup.sh").chmod(0o755)
        (base / "state/db").mkdir(parents=True)
        (base / "state/db/inudoge.db").write_text("db")
        (base / "state/content-ready").write_text("")
        if "unfinished" in fail:
            (base / "state/update-in-progress").touch()
        (base / "active").write_text("")
        (base / "log").write_text("")
        harness = base / "harness.sh"
        harness.write_text(HARNESS, encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
               "REPO": str(ROOT), "T": str(base), "LOG": str(base / "log"), "FAIL": fail,
               "BEFORE": before, "AFTER": after, "APPLIED": applied}
        process = subprocess.run(["bash", str(harness), *command.split()], env=env,
                                 capture_output=True, text=True, timeout=60)
        dirs = {path.name: (path / "version").read_text().strip()
                for path in (base / "opt").iterdir()}
        record = base / "record"
        return {
            "status": process.returncode,
            "stderr": process.stderr,
            "log": (base / "log").read_text().splitlines(),
            "dirs": dirs,
            "record": record.read_text().splitlines() if record.exists() else [],
            "active": (base / "active").exists(),
            "marker": (base / "state/content-ready").exists(),
            "blocked": (base / "state/update-in-progress").exists(),
        }

    def assert_sequence(self, log, *expected):
        """Each expected line appears in log, in this order (others may interleave)."""
        position = 0
        for item in expected:
            for index in range(position, len(log)):
                if log[index].startswith(item):
                    position = index + 1
                    break
            else:
                self.fail(f"{item!r} not found in order in {log}")

    def notices(self, result):
        return [line for line in result["log"] if line.startswith("notify ")]

    def rolled_back(self, result, object_="program"):
        self.assertEqual(result["status"], 3, result["stderr"])
        self.assertIn("result=rolled-back", result["record"])
        self.assertIn(f"rollback_object={object_}", result["record"])
        self.assertTrue(result["active"])
        self.assertTrue(result["marker"])
        self.assertFalse(result["blocked"])
        notices = self.notices(result)
        self.assertEqual(len(notices), 2, notices)
        self.assertTrue(notices[0].startswith("notify inudoge update failed | stage: "))
        self.assertEqual(notices[1], "notify inudoge update rolled back | "
                         f"object: {object_}; result: rolled back; service: active")
        # C§8.8 steps 3, 5, 6 always run with the restored version.
        self.assert_sequence(result["log"], "systemctl stop inudoge.service",
                             notices[0], "install_units old",
                             "register_commands old", "check_runtime_permissions",
                             "run_engine health production old",
                             "systemctl start inudoge.service", "final_health old")

    def held(self, result, reason, stopped=True):
        self.assertEqual(result["status"], 3, result["stderr"])
        self.assertIn("result=held", result["record"])
        self.assertIn(f"rollback_stopped={reason}", result["record"])
        # A start stays blocked even when the service could not be stopped.
        self.assertEqual(result["active"], not stopped)
        self.assertFalse(result["marker"])
        self.assertTrue(result["blocked"])
        notices = self.notices(result)
        self.assertTrue(notices[-1].startswith(
            f"notify inudoge update rolled back | result: rollback stopped: {reason}"), notices)
        state = "stopped" if stopped else "active"
        self.assertTrue(notices[-1].endswith(f"service {state}"), notices)

    # ---- AC1 assembly reuse ---------------------------------------------

    def test_reuses_install_assembly(self):
        self.assertIn('source "$repo_root/deploy/install.sh" || exit 1', SHELL)
        # install.sh stays the single implementation and runs main only when executed.
        self.assertTrue(INSTALL.rstrip().endswith('if [[ ${BASH_SOURCE[0]} == "$0" ]]; then\n'
                                                  '    main "$@"\n    exit $?\nfi'))
        for own in ("release_tool", "npm ci", "ls-files", "cmake", "run_all.py", "chown -R"):
            self.assertNotIn(own, SHELL, own)
        self.ordered(body("main"), "build_and_test ||",
                     'rm -rf -- "$APP_DIR.new" && assemble_release "$APP_DIR.new"')
        # Loading only defines functions; the reused ones resolve to install.sh.
        result = subprocess.run(
            ["bash", "-c", 'source "$1" && declare -F build_and_test assemble_release '
             "install_units register_commands as_admin as_inudoge admin_account main "
             "rollback update_locked && [[ $(type main) == *update_locked* ]]",
             "bash", str(DEPLOY / "update.sh")], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("main", result.stdout)

    # ---- AC2 steps 1-3 leave the old version running ---------------------

    def test_steps_before_lock(self):
        main = body("main")
        self.ordered(main, "require_root", "admin_account", "stage='preflight'",
                     "-d $APP_DIR", "-f $DB_PATH", "start_record",
                     "stage='pull'", 'pre=$(as_admin git -C "$repo_root" rev-parse HEAD)',
                     'record "pre_pull_commit=$pre"',
                     'as_admin git -C "$repo_root" status --porcelain --untracked-files=no',
                     'as_admin git -C "$repo_root" pull --ff-only',
                     'commit=$(as_admin git -C "$repo_root" rev-parse HEAD)',
                     'record "commit=$commit"', "stage='build and test'", "build_and_test",
                     "stage='assemble'", 'rm -rf -- "$APP_DIR.new"', "stage='lock'",
                     "with_operations_lock update update_locked")
        before_lock = main.split("with_operations_lock", 1)[0]
        self.assertNotIn("systemctl", before_lock)
        self.ordered(body("abort"), 'fail "$1; old version kept running"',
                     'record "failed_stage=$stage" \'result=aborted\'')

        success = self.run_update("main")
        self.assertEqual(success["status"], 0, success["stderr"])
        self.assertEqual(success["record"][:3], ["deployed=old", "pre_pull_commit=c1",
                                                 "commit=c2"])
        self.assertEqual(success["record"][-1], "result=updated")
        self.assertEqual(success["dirs"], {"inudoge": "new", "inudoge.prev": "old"})

        for fail, stage in (("revparse#1", "pull"), ("dirty", "pull"), ("pull", "pull"),
                            ("build", "build and test"), ("assemble", "assemble"),
                            ("lock", "lock")):
            with self.subTest(fail):
                result = self.run_update("main", fail=fail, new=False)
                self.assertEqual(result["status"], 1, result["stderr"])
                self.assertFalse(any(line.startswith(("systemctl", "backup.sh", "install_units",
                                                      "run_engine", "register_commands"))
                                     for line in result["log"]), result["log"])
                self.assertTrue(result["active"])
                self.assertEqual(result["dirs"]["inudoge"], "old")
                self.assertEqual(result["dirs"]["inudoge.prev"], "older")
                self.assertEqual(result["record"][-2:], [f"failed_stage={stage}",
                                                         "result=aborted"])
                self.assertEqual(self.notices(result), [
                    f"notify inudoge update failed | stage: {stage}; "
                    + {"pull": "git pull failed or the working copy has changes",
                       "build and test": "build or local tests failed",
                       "assemble": "version assembly failed",
                       "lock": "operations lock unavailable"}[stage]
                    + "; old version kept running"])
                if fail == "dirty":
                    self.assertFalse(any("pull --ff-only" in line for line in result["log"]))

    # ---- AC3 steps 4-13 -------------------------------------------------

    def test_update_order(self):
        self.ordered(body("update_locked"), "require_operations_lock", "stage='stop'",
                     'sync -f "$STATE_DIR"', "trap update_interrupted INT TERM HUP",
                     "systemctl stop inudoge.service && "
                     "! systemctl is-active --quiet inudoge.service",
                     "stage='backup'", 'backup=$("$APP_DIR/deploy/backup.sh" db)',
                     'sha256sum --quiet --strict -c -- "$backup.sha256"',
                     'record "backup=$BACKUP_DIR/db/$backup"',
                     "stage='switch program'", 'rm -rf -- "$APP_DIR.prev"',
                     'mv -T -- "$APP_DIR" "$APP_DIR.prev" && switched=1',
                     'mv -T -- "$APP_DIR.new" "$APP_DIR" && switched=2',
                     "stage='install units'", "install_units",
                     "stage='migrate'", "before=$(schema_count)", "migration=unknown",
                     "summary=$(run_engine migrate)", "after=$(schema_count)",
                     'update_tool migration "$before" "$after" "$summary"',
                     'record "schema_before=$before" "schema_after=$after" "migration=$migration"',
                     "stage='production health'",
                     "check_runtime_permissions && run_engine health production",
                     "stage='register commands'", "register_commands",
                     "stage='start'", "systemctl start inudoge.service",
                     "stage='final health'", "final_health", "finish_update 'result=updated'")

        result = self.run_update(before="1", after="2", applied="1")
        self.assertEqual(result["status"], 0, result["stderr"])
        self.assertEqual(result["log"], [
            "lock-check", "systemctl stop inudoge.service",
            "systemctl is-active --quiet inudoge.service", "backup.sh[old] db",
            "install_units new", "schema_count", "run_engine migrate new", "schema_count",
            "check_runtime_permissions", "run_engine health production new",
            "register_commands new", "systemctl start inudoge.service", "final_health new"])
        self.assertEqual(result["dirs"], {"inudoge": "new", "inudoge.prev": "old"})
        self.assertEqual(result["record"][1:], [
            "schema_before=1", "schema_after=2", "migration=committed", "result=updated"])
        self.assertTrue(result["record"][0].startswith("backup="))
        self.assertTrue(result["record"][0].endswith(
            "/state/backups/db/inudoge-db-20261221T000000Z.sqlite.gz"))
        self.assertTrue(result["active"] and result["marker"])
        self.assertFalse(result["blocked"])
        self.assertEqual(self.notices(result), [])

    def test_command_registration(self):
        locked = body("update_locked")
        # B§2.3: after the pre-start health, before the start; failure is no success.
        self.assertLess(locked.index("run_engine health production"),
                        locked.index("register_commands"))
        self.assertLess(locked.index("register_commands"),
                        locked.index("systemctl start inudoge.service"))
        self.assertNotIn("register_commands()", SHELL)  # install.sh's systemd-run call
        result = self.run_update(fail="register#1")
        self.rolled_back(result)
        self.assertNotIn("result=updated", result["record"])
        self.assert_sequence(result["log"], "register_commands new", "register_commands old")

    def test_lock(self):
        unfinished = self.run_update(fail="unfinished")
        self.assertEqual(unfinished["status"], 3)
        self.assertTrue(unfinished["blocked"])
        self.assertFalse(any("systemctl" in entry for entry in unfinished["log"]))
        self.ordered(body("main"), "with_operations_lock update update_locked",
                     "status=$?", '"$UPDATE_FAILED") return 1',
                     "*) abort 'operations lock unavailable'")
        # A lost lock changes nothing and never rolls back without the lock.
        result = self.run_update(fail="lockcheck")
        self.assertEqual(result["status"], 3)
        self.assertEqual(result["log"][1:], [
            "notify inudoge update failed | stage: start; operations lock lost; "
            "old version kept running"])
        self.assertEqual(result["dirs"]["inudoge"], "old")
        lock = (DEPLOY / "lib/lock.sh").read_text(encoding="utf-8")
        self.assertIn("update|timer|check) ;;", lock)

    # ---- AC4 migration commit state -------------------------------------

    def test_migration_state(self):
        cases = [
            ("1", "1", '{"schema_version": 1, "applied_count": 0}', "none"),
            ("1", "3", '{"schema_version": 3, "applied_count": 2}', "committed"),
            ("1", "1", "", "none"),          # failed, nothing committed
            ("1", "2", "", "committed"),     # failed after a partial commit
            ("1", "3", '{"schema_version": 3, "applied_count": 1}', "unknown"),
            ("2", "1", "", "unknown"),
            ("1", "", "", "unknown"),
            ("", "1", "", "unknown"),
            ("1", "x", "", "unknown"),
            ("01", "1", "", "unknown"),
            ("1", "2", "not json", "unknown"),
            ("1", "2", '{"applied_count": "1"}', "unknown"),
            ("1", "2", "[]", "unknown"),
        ]
        for before, after, summary, expected in cases:
            with self.subTest(before=before, after=after, summary=summary):
                self.assertEqual(self.ok("migration", before, after, summary), expected)
        self.ordered(body("schema_count"),
                     'as_inudoge sqlite3 -bail "file:$DB_PATH?mode=ro"',
                     "SELECT count(*) FROM schema_migrations;")

    def test_migration_outcomes(self):
        none = self.run_update(fail="health#1", before="1", after="1", applied="0")
        self.rolled_back(none)
        self.assertIn("migration=none", none["record"])
        self.assertFalse(any("restore" in line for line in none["log"]))

        partial = self.run_update(fail="migrate", before="1", after="2")
        self.rolled_back(partial, "program and database")
        self.assertIn("migration=committed", partial["record"])
        self.assert_sequence(partial["log"], "run_engine migrate new", "schema_count",
                             "systemctl stop inudoge.service", "install_units old",
                             "backup.sh[old] restore --no-start ", "register_commands old",
                             "run_engine health production old",
                             "systemctl start inudoge.service", "final_health old",
                             "systemctl start inudoge-backup.timer inudoge-check.timer",
                             "systemctl is-enabled --quiet inudoge-backup.timer",
                             "systemctl is-active --quiet inudoge-backup.timer")
        restore = next(line for line in partial["log"] if "restore --no-start" in line)
        self.assertTrue(restore.endswith("/state/backups/db/inudoge-db-20261221T000000Z.sqlite.gz"))

        failed_none = self.run_update(fail="migrate", before="1", after="1")
        self.rolled_back(failed_none)
        self.assertFalse(any("restore" in line for line in failed_none["log"]))

        complete = self.run_update(fail="final#1", before="1", after="3", applied="2")
        self.rolled_back(complete, "program and database")
        self.assert_sequence(complete["log"], "final_health new", "systemctl stop inudoge.service",
                             "backup.sh[old] restore --no-start ")

        unknown = self.run_update(fail="migrate schema#2", before="1", after="2")
        self.held(unknown, "migration commit state unknown; database kept")
        self.assertIn("migration=unknown", unknown["record"])
        # Program and units are back; database and registration are left alone.
        self.assertEqual(unknown["dirs"]["inudoge"], "old")
        self.assertIn("install_units old", unknown["log"])
        self.assertFalse(any(line.startswith(("backup.sh[old] restore", "register_commands old"))
                             for line in unknown["log"]))

        mismatch = self.run_update(fail="health#1", before="1", after="3", applied="1")
        self.held(mismatch, "migration commit state unknown; database kept")

    # ---- AC5 rollback by switch progress --------------------------------

    def test_rollback_order(self):
        self.ordered(body("rollback"), "trap '' INT TERM HUP",
                     "if ! systemctl stop inudoge.service || systemctl is-active --quiet inudoge.service; then",
                     'fail "$reason"', "hold",
                     'record "rollback_switched=$switched" "rollback_migration=$migration"',
                     "if (( switched == 2 )); then", "set_aside_failed",
                     'mv -T -- "$APP_DIR" "$APP_DIR.failed" && switched=1',
                     "if (( switched == 1 )); then",
                     'mv -T -- "$APP_DIR.prev" "$APP_DIR" && switched=0',
                     "install_units", "case $migration in", "committed)",
                     '"$APP_DIR/deploy/backup.sh" restore --no-start "$BACKUP_DIR/db/$backup"',
                     "restored=1", "none) ;;", "*) hold 'migration commit state unknown",
                     "register_commands",
                     "check_runtime_permissions && run_engine health production",
                     "systemctl start inudoge.service && final_health",
                     "if (( restored )); then", "resume_timers", "finish_update", "'result=rolled-back'",
                     "notify 'inudoge update rolled back'",
                     '"object: $object; result: $result; service: $(service_state)"',
                     )
        self.ordered(body("set_aside_failed"), "$APP_DIR.failed",
                     "dest=$APP_DIR.failed-$(date -u +%Y%m%dT%H%M%SZ)",
                     'mv -T -- "$APP_DIR.failed" "$dest"')
        # Every failure after the lock rolls back; nothing else returns early.
        locked = body("update_locked")
        rollbacks = re.findall(r"\{ (?:backup=; )?rollback '([^']+)'; return \"\$UPDATE_FAILED\"; \}",
                               words(locked))
        self.assertEqual(len(rollbacks), 15, rollbacks)
        self.assertEqual(locked.count('return "$UPDATE_FAILED"'), len(rollbacks) + 3)

    def test_rollback_by_progress(self):
        # Before the switch: the old version never left; .prev is not touched.
        for fail in ("backup", "bad-checksum"):
            with self.subTest(fail):
                result = self.run_update(fail=fail)
                self.rolled_back(result)
                self.assertEqual(result["dirs"], {"inudoge": "old", "inudoge.prev": "older",
                                                  "inudoge.new": "new"})
                self.assertIn("rollback_switched=0", result["record"])
                self.assertFalse(any("restore" in line for line in result["log"]))

        # rm of the old .prev done, current not moved: nothing to reverse.
        first = self.run_update(fail="mv#1")
        self.rolled_back(first)
        self.assertEqual(first["dirs"], {"inudoge": "old", "inudoge.new": "new"})

        # Only the first move happened: reverse just that one.
        second = self.run_update(fail="mv#2")
        self.rolled_back(second)
        self.assertIn("rollback_switched=1", second["record"])
        self.assertEqual(second["dirs"], {"inudoge": "old", "inudoge.new": "new"})
        self.assertNotIn("inudoge.failed", second["dirs"])

        # Complete switch: the failed version becomes the scene, .prev returns.
        units = self.run_update(fail="units#1")
        self.rolled_back(units)
        self.assertIn("rollback_switched=2", units["record"])
        self.assertEqual(units["dirs"], {"inudoge": "old", "inudoge.failed": "new"})
        self.assert_sequence(units["log"], "install_units new", "install_units old")

        # An earlier failure scene is set aside first, never overwritten.
        scene = self.run_update(fail="start#1", failed_scene=True)
        self.rolled_back(scene)
        aside = [name for name in scene["dirs"] if name.startswith("inudoge.failed-")]
        self.assertEqual(len(aside), 1)
        self.assertEqual(scene["dirs"][aside[0]], "earlier-failure")
        self.assertEqual(scene["dirs"]["inudoge.failed"], "new")
        self.assertEqual(scene["dirs"]["inudoge"], "old")

    def test_rollback_failures_hold(self):
        cases = {
            "stop": "service did not stop; nothing rolled back",
            "units#1 mv#3": "cannot move the failed version to /opt/inudoge.failed",
            "units#1 mv#4": "cannot move /opt/inudoge.prev back",
            "units": "cannot reinstall units",
            "register": "command registration failed",
            "final": "health, start or final health failed",
            "migrate backup#2": "database restore failed",
        }
        for fail, reason in cases.items():
            with self.subTest(fail):
                after = "2" if "migrate" in fail else "1"
                result = self.run_update(fail=fail, after=after)
                self.held(result, reason, stopped=fail != "stop")
        # Stop failure: nothing moved, nothing restored.
        stop = self.run_update(fail="stop")
        self.assertEqual(stop["dirs"]["inudoge"], "old")
        self.assertFalse(any(line.startswith(("install_units", "register")) for line in stop["log"]))
        # A rollback with a restore keeps reporting when timers do not resume.
        timers = self.run_update(fail="migrate timers", after="2")
        self.held(timers, "timers are not running")
        for position in (2, 3, 4):
            self.held(self.run_update(fail=f"migrate timers#{position}", after="2"),
                      "timers are not running")

    def test_interruption(self):
        self.ordered(body("update_interrupted"), 'rollback "interrupted at $stage"',
                     'exit "$UPDATE_FAILED"')
        self.ordered(body("update_locked"), "trap 'interrupted=1' INT TERM HUP",
                     'rm -rf -- "$APP_DIR.prev"', "trap update_interrupted INT TERM HUP",
                     "(( ! interrupted )) || update_interrupted")
        self.ordered(body("main"), "trap ':' INT TERM HUP", "stage='preflight'")
        # Interrupted while migrating: the commit state is unknown, so hold.
        migrate = self.run_update(fail="signal-migrate", after="2")
        self.held(migrate, "migration commit state unknown; database kept")
        self.assertIn("failed_stage=migrate", migrate["record"])
        self.assertEqual(migrate["dirs"]["inudoge"], "old")
        # Interrupted between the two moves: both finish, then a full rollback.
        moves = self.run_update(fail="signal-mv#1")
        self.rolled_back(moves)
        self.assertIn("rollback_switched=2", moves["record"])
        self.assertEqual(moves["dirs"], {"inudoge": "old", "inudoge.failed": "new"})

    # ---- AC6 records and notifications ----------------------------------

    def test_deployed_version(self):
        self.ordered(body("start_record"), "! -L $UPDATE_DIR", "0:0:700",
                     'deployed=$(cat -- "$APP_DIR/REVISION")',
                     'engine=$(sha256sum -- "$ENGINE_BIN")',
                     "update-$(date -u +%Y%m%dT%H%M%SZ).log", "umask 077",
                     '"deployed=$deployed"', '"deployed_engine_sha256=${engine%% *}"')
        self.assertNotIn("update_tool deployed", SHELL)
        self.ordered(body("main"), "lock_assembly", "start_record", "assemble_release",
                     '"$APP_DIR.new/REVISION"', "with_operations_lock")
        # Do not trust a prior log after reinstall. Exercise start_record with
        # an isolated "installed" release and simulated ownership checks.
        for revision in ("a" * 40, "b" * 40):
            result = subprocess.run(["bash", "-c", """
source "$1"
BACKUP_DIR=$2
APP_DIR=$2
UPDATE_DIR=$2/logs-$3
ENGINE_BIN=$2/REVISION
stat(){ echo 0:0:700; }
install(){ mkdir "$UPDATE_DIR"; }
echo "$3" >"$APP_DIR/REVISION"
start_record && cat "$RECORD"
""", "bash", str(DEPLOY / "update.sh"), str(self.root), revision],
                                    capture_output=True, text=True, check=True)
            self.assertIn("deployed=" + revision, result.stdout)

    def test_record_errors_fail_closed(self):
        for failure in ("record#1", "record#2", "record#3"):
            self.rolled_back(self.run_update(fail=failure))
        self.held(self.run_update(fail="record"), "cannot record failure")
        self.held(self.run_update(fail="record#4 final#1"), "cannot record rollback state")
        self.held(self.run_update(fail="record#5 final#1"), "cannot finalize rollback")
        result = subprocess.run(["bash", "-c",
                                 'source "$1"; RECORD=/dev/full; record result=updated',
                                 "bash", str(DEPLOY / "update.sh")], capture_output=True)
        self.assertNotEqual(result.returncode, 0)

    def test_notifications(self):
        self.ordered(body("fail"), 'ops_error "update failed at $stage: $1"',
                     "notify 'inudoge update failed' \"stage: $stage; $1\"", "return 1")
        self.ordered(body("hold"), "systemctl stop inudoge.service", 'rm -f -- "$READY_MARKER"',
                     "notify 'inudoge update rolled back'", "result: rollback stopped: $1",
                     "service $(service_state)", "'result=held'")
        self.ordered(body("notify"), "$APP_DIR/deploy/notify.sh",
                     "script=$APP_DIR.prev/deploy/notify.sh", '"$script" "$1" "$2" || :')
        # Fixed titles and summaries only: no command output reaches a notification.
        for line in SHELL.splitlines():
            if "notify '" in line:
                self.assertNotRegex(line, r"\$\((?!service_state\))")
        stages = re.findall(r"stage='([^']+)'", SHELL)
        self.assertEqual(sorted(set(stages)), sorted([
            "preflight", "pull", "build and test", "assemble", "lock", "stop", "backup",
            "switch program", "install units", "migrate", "production health",
            "register commands", "start", "final health", "rollback"]))

    # ---- AC7 boundaries -------------------------------------------------

    def test_script_boundaries(self):
        subprocess.run(["bash", "-n"], input=UPDATE, text=True, check=True)
        self.assertNotRegex(SHELL, r"DISCORD_TOKEN|ADMIN_WEBHOOK_URL|set -x|local/\.env|"
                                   r"inudoge\.env")
        # C§8.6: a program update never changes data/ or the staging copies.
        self.assertNotRegex(SHELL, r"\$DATA_DIR|\$STAGING_DIR|\$CARDS_DIR|\$CONFIG_DIR|data\.prev")
        # Root never opens SQLite or runs the engine (C§8.1, C§8.4, E§2.3).
        for line in SHELL.splitlines():
            if re.search(r"\bsqlite3\b", line):
                self.assertIn("as_inudoge sqlite3", line)
            if '"$ENGINE_BIN"' in line:
                self.assertIn('sha256sum -- "$ENGINE_BIN"', line)
        self.assertEqual(sorted(set(re.findall(r"run_engine (\w+(?: \w+)?)", SHELL))),
                         ["health production", "migrate"])
        # Backups only through the installed backup.sh, nested in the held lock.
        self.assertEqual(re.findall(r'"\$APP_DIR/deploy/backup\.sh" ([\w-]+(?: --no-start)?)',
                                    SHELL), ["restore --no-start", "db"])
        self.assertIn('if [[ ${BASH_SOURCE[0]} == "$0" ]]; then\n    main "$@"', SHELL)
        mode = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s", "deploy/update.sh"],
                              capture_output=True, text=True, check=True).stdout
        self.assertTrue(mode.startswith("100755"), mode)

    def test_no_data_change_in_dry_runs(self):
        # The stubs fail on any unexpected command; data/ does not exist in the
        # fixture and must not appear after a success, a rollback or a hold.
        for fail, after in (("", "1"), ("final#1", "2"), ("migrate schema#2", "2")):
            with self.subTest(fail):
                base_before = set(self.root.iterdir())
                self.run_update(fail=fail, after=after, applied="1" if after == "2" else "0")
                new = set(self.root.iterdir()) - base_before
                for directory in new:
                    if directory.is_dir():
                        self.assertFalse((directory / "state/data").exists())
                        self.assertFalse((directory / "state/data.prev").exists())


if __name__ == "__main__":
    unittest.main()
