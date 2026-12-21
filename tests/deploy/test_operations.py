"""Local checks only. Never source a deployment script or run a service command."""

import ast
import hashlib
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"


def read(name):
    return (DEPLOY / (name + ".sh")).read_text(encoding="utf-8")


COMMON = read("lib/common")
ENGINE = read("lib/engine")
LOCK = read("lib/lock")


class OperationsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def ordered(self, script, *steps):
        for step in steps:
            self.assertIn(step, script)
            script = script.split(step, 1)[1]

    def test_syntax_and_dependencies(self):
        for name in ("lib/common", "lib/engine", "lib/lock", "start", "stop", "logs"):
            source = read(name)
            subprocess.run(["bash", "-n"], input=source, text=True, cwd=self.root, check=True)
            self.assertNotRegex(source, r"DISCORD_TOKEN|ADMIN_WEBHOOK_URL|REPO_ROOT|set -x")
        for lib in ENGINE, LOCK:
            self.assertIn('source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh" || return 1', lib)

    def test_paths_and_permissions(self):
        paths = {}
        for key, value in re.findall(r"^    ([A-Z_]+)=(\S+)$", COMMON, re.M):
            paths[key] = re.sub(r"\$(\w+)", lambda m: paths[m[1]], value)
        self.assertEqual(paths["ENGINE_BIN"], "/opt/inudoge/bin/inudoge-engine")
        self.assertEqual(paths["MIGRATION_DIR"], "/opt/inudoge/sql")
        self.assertEqual(paths["DATA_DIR"], "/var/lib/inudoge/data")
        self.assertEqual(paths["DB_PATH"], "/var/lib/inudoge/db/inudoge.db")
        self.assertEqual(paths["STAGING_DIR"], "/var/lib/inudoge/staging")
        self.ordered(COMMON, "EUID == 0", "sudo -u inudoge /usr/bin/env -i",
                     "-x $engine && ! -w $engine", "-w $db_dir", "-d $data/cards",
                     "-d $data/config", "! -readable -o -writable", "-type d ! -executable",
                     '[[ -z $invalid ]]', "ops_error 'runtime permission check failed'")

    def test_fingerprint(self):
        # Run the specified GNU utilities on fixtures only, using a fixed command
        # independent of the script. Check its pipeline and error handling match.
        reject = "find . ! -type f ! -type d -printf x -quit"
        pipeline = "find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum | sha256sum"
        self.ordered(" ".join(COMMON.split()), "set -o pipefail", "! -L $1",
                     f"invalid=$({reject}) || return 1", '[[ -z $invalid ]] || return 1',
                     f"digest=$({pipeline}) || return 1", '"${digest%% *}"')

        def digest():
            return subprocess.run(["bash", "-o", "pipefail", "-c", pipeline],
                                  cwd=self.root, capture_output=True, timeout=5)

        files = {"z": b"last", "A b": b"first", "卡/图": b"card", ".hidden": b"also"}
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(content)
        manifest = b"".join(
            f"{hashlib.sha256(files[name]).hexdigest()}  ./{name}\n".encode()
            for name in sorted(files, key=os.fsencode)
        )
        initial = digest()
        self.assertEqual(initial.returncode, 0)
        self.assertEqual(initial.stdout.split()[0], hashlib.sha256(manifest).hexdigest().encode())
        (self.root / "z").write_bytes(b"changed")
        self.assertNotEqual(initial.stdout, digest().stdout)
        if os.geteuid() != 0:
            (self.root / "z").chmod(0)
            self.assertNotEqual(digest().returncode, 0)
        bad = self.root / "bad"
        bad.symlink_to("missing")
        for kind in ("symlink", "fifo"):
            if kind == "fifo":
                bad.unlink()
                os.mkfifo(bad)
            self.assertEqual(subprocess.check_output(reject.split(), cwd=self.root), b"x")

    def test_engine_commands(self):
        self.ordered(ENGINE, 'paths=("DB_PATH=$DB_PATH" "MIGRATION_DIR=$MIGRATION_DIR")',
                     'health:production) paths+=("DATA_DIR=$DATA_DIR")',
                     'health:staging) paths+=("DATA_DIR=$STAGING_DIR/data")', 'migrate:) ;;',
                     'sudo -u inudoge /usr/bin/env -i "${paths[@]}" "$ENGINE_BIN"',
                     '{"protocol_version": 1, "action": action}', 'input=request.encode()',
                     "systemctl is-active --quiet inudoge.service ||", "return 1",
                     "run_engine health production")

    def test_response_guards(self):
        code = ENGINE.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
        tree = ast.parse(code)
        checks = ast.literal_eval(next(node.value for node in tree.body
                                      if isinstance(node, ast.Assign)
                                      and getattr(node.targets[0], "id", None) == "CHECKS"))
        self.assertEqual(checks, ("database", "schema", "migration_dir", "settings", "pool",
                                  "cards", "card_refs", "active_pool"))
        self.ordered(code, '["timeout",', "stderr=subprocess.DEVNULL", "returncode == 124",
                     "sys.exit", "returncode != 0", "sys.exit", "validate(action, process.stdout)")
        self.ordered(code, 'json.loads(raw.decode("utf-8")', 'type(result.get("protocol_version"))',
                     'result["protocol_version"] != 1', 'result.get("action") != action',
                     'type(result.get("ok")) is not bool', '"error_code" in result',
                     'type(version) is not int', 'code not in allowed | REQUEST_ERRORS',
                     'code not in REQUEST_ERRORS and "checks" not in result',
                     'checks.keys() != set(CHECKS)',
                     'if ok or status not in', 'failures[0][1] != code', 'raise SystemExit',
                     'if not ok:', 'raise SystemExit', 'type(count) is not int',
                     'not 0 <= count <= version', 'return summary')

    def test_real_protocol_decision(self):
        code = ENGINE.split("<<'PY'\n")[1].split("\nPY\n")[0]

        def run(action, raw, status=0):
            response = SimpleNamespace(returncode=status, stdout=raw)
            with patch.object(subprocess, "run", return_value=response) as proc, \
                    patch.object(sys, "argv", ["-", action, "fake-engine"]), \
                    redirect_stdout(StringIO()) as out:
                exec(code, {})
                self.assertEqual(json.loads(proc.call_args.kwargs["input"]),
                                 {"protocol_version": 1, "action": action})
                return json.loads(out.getvalue())

        checks = dict.fromkeys(("database", "schema", "migration_dir", "settings",
                                "pool", "cards", "card_refs", "active_pool"), "ok")
        health = dict(action="health", protocol_version=1, ok=True, schema_version=1,
                      checks=checks)
        raw = json.dumps(health).encode()
        self.assertEqual(run("health", raw), {"schema_version": 1})
        for status, message in ((124, "timeout"), (2, "process failed")):
            with self.assertRaisesRegex(SystemExit, message):
                run("health", raw, status)
        for bad in (raw + raw, raw[:-1], b"[]", b"\\xff",
                    raw.replace(b'"ok": true', b'"ok": true, "ok": true'),
                    json.dumps(dict(health, protocol_version=True)).encode(),
                    json.dumps(dict(health, action="draw")).encode(),
                    json.dumps(dict(health, checks={})).encode(),
                    json.dumps(dict(health, checks=dict(checks, schema="skipped"))).encode()):
            with self.assertRaisesRegex(SystemExit, "invalid response"):
                run("health", bad)
        failure = dict(health, ok=False, error_code="DB_ERROR", message="never logged",
                       checks=dict(checks, database="DB_ERROR", card_refs="skipped",
                                   pool="POOL_INVALID"))
        with self.assertRaisesRegex(SystemExit, "database=DB_ERROR, pool=POOL_INVALID$"):
            run("health", json.dumps(failure).encode())
        with self.assertRaisesRegex(SystemExit, "invalid response"):
            run("health", json.dumps(dict(failure, error_code="POOL_INVALID")).encode())
        migration = dict(action="migrate", ok=True, protocol_version=1, schema_version=1)
        for count in (-1, True, 2, None):
            with self.assertRaisesRegex(SystemExit, "invalid response"):
                run("migrate", json.dumps(dict(migration, applied_count=count)).encode())
        self.assertEqual(run("migrate", json.dumps(dict(migration, applied_count=1)).encode())
                         ["applied_count"], 1)

    def test_real_lock_callbacks(self):
        script = r"""
set -eu
source "$1"
OPS_LOCK=$PWD/ops PUBLICATION_LOCK=$PWD/pub ASSEMBLY_LOCK=$PWD/build
lock_assembly
( exec 7>&-; lock_assembly ) && exit 21
nested(){
    require_operations_lock
    with_operations_lock backup require_operations_lock
    with_operations_lock restore require_operations_lock
    require_operations_lock
    with_operations_lock check false && exit 22 || [[ $? == 75 ]]
    ( exec 9>&-; require_operations_lock ) && exit 23
    return 0
}
session(){
    with_operations_lock publish nested
    flock -n "$OPS_LOCK" true
    with_publication_lock true && exit 24
    with_operations_lock publish require_operations_lock
    ( exec 8>&-; with_operations_lock publish true ) && exit 25
    return 0
}
with_publication_lock session
with_operations_lock timer require_operations_lock
with_operations_lock check require_operations_lock
"""
        result = subprocess.run(["bash", "-c", script, "bash", str(DEPLOY / "lib/lock.sh")],
                                cwd=self.root, env={"PATH": "/usr/bin:/bin"},
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_lock_modes_and_lifetime(self):
        self.ordered(LOCK, "OPS_LOCK=/run/lock/inudoge.lock",
                     "PUBLICATION_LOCK=/run/lock/inudoge-publish.lock",
                     "/proc/self/fd/$1 -ef $2", "FLOCK +ADVISORY +WRITE", "/proc/self/fdinfo/$1",
                     'with_publication_lock() (', 'exec 8>"$PUBLICATION_LOCK"', "flock -n 8",
                     '"$@"', 'with_operations_lock() (', 'backup|restore)', 'INUDOGE_LOCK_HELD',
                     'require_operations_lock || return 1', '"$@"', 'return $?',
                     'publish) require_publication_lock', 'exec 9>"$OPS_LOCK" && flock -n 9', 'return 75',
                     'exec 9>"$OPS_LOCK"', 'flock -w 3600 9 || return 1', 'flock 9 || return 1',
                     'export INUDOGE_LOCK_HELD=1', 'require_publication_lock || return 1', '"$@"')
        self.assertNotRegex(LOCK, r"(?m)^\s*flock -u")
        # Dry run on two temporary inodes. Closing a child's duplicate must
        # not release the caller's lock. Editing keeps only publication locked.
        def available(path):
            return subprocess.run(["flock", "-n", path, "true"], timeout=3).returncode == 0

        pub, ops = self.root / "publish", self.root / "ops"
        with pub.open("w") as session:
            self.acquire(session)
            for _ in ("copy", "switch"):
                self.assertFalse(available(pub))
                self.assertTrue(available(ops))
                with ops.open("w") as outer:
                    self.acquire(outer)
                    self.assertFalse(available(ops))
                    self.assertFalse(available(pub))
                self.assertTrue(available(ops))
                self.assertFalse(available(pub))
        self.assertTrue(available(pub))

    def acquire(self, stream):
        fd = stream.fileno()
        subprocess.run(["flock", "-n", str(fd)], pass_fds=(fd,), check=True)
        info = subprocess.check_output(["cat", f"/proc/self/fdinfo/{fd}"], pass_fds=(fd,))
        self.assertRegex(info, rb"lock:.* FLOCK +ADVISORY +WRITE ")

    def test_service_commands(self):
        self.assertEqual(read("stop").splitlines()[1:], ["exec sudo systemctl stop inudoge.service"])
        self.assertEqual(read("logs").splitlines()[1:], ["exec journalctl -u inudoge.service -f"])
        self.ordered(read("start"), "sudo systemctl start inudoge.service ||", "status=$?",
                     "systemctl status inudoge.service", "journalctl -u inudoge.service -n 100 --no-pager",
                     'exit "$status"')


if __name__ == "__main__":
    unittest.main()
