"""Local static checks and independent dry runs. Never execute deploy scripts.

The embedded release tool runs on temporary fixtures only, the same way
test_backup.py runs the embedded backup tool.
"""

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
INSTALL = (DEPLOY / "install.sh").read_text(encoding="utf-8")
TOOL = INSTALL.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
SHELL = INSTALL.replace(TOOL, "")
UNITS = ["inudoge.service", "inudoge-backup.service", "inudoge-backup.timer",
         "inudoge-notify@.service", "inudoge-check.service", "inudoge-check.timer"]


def body(name):
    """Return a shell function body, ending at the closing brace in column 0."""
    return SHELL.split(f"\n{name}() {{\n", 1)[1].split("\n}\n", 1)[0]


def words(text):
    return " ".join(text.replace("\\\n", " ").split())


class InstallTest(unittest.TestCase):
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

    # ---- fixtures -------------------------------------------------------

    def fake_repo(self, extra=()):
        repo = self.root / "repo"
        names = (["bot/index.js", "bot/deploy-commands.js", "bot/package.json",
                  "bot/package-lock.json", "bot/config/env.js", "engine/sql/001_initial.sql",
                  "deploy/backup.sh", "deploy/notify.sh", "deploy/check.sh",
                  "deploy/lib/common.sh", "deploy/lib/engine.sh", "deploy/lib/lock.sh"]
                 + [f"deploy/systemd/{unit}" for unit in UNITS] + list(extra))
        for name in names:
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(name, encoding="utf-8")
        # Present in the working copy but untracked: never copied.
        (repo / "bot/node_modules/dev").mkdir(parents=True, exist_ok=True)
        (repo / "bot/node_modules/dev/x.js").write_text("dev")
        (repo / "local").mkdir(exist_ok=True)
        (repo / "local/.env").write_text("DISCORD_TOKEN=fake")
        engine = self.root / "inudoge-engine"
        engine.write_bytes(b"\x7fELF fake")
        return repo, engine, names

    def listing(self, names):
        path = self.root / "listing"
        path.write_bytes(b"".join(name.encode() + b"\0" for name in names))
        return path

    def assemble(self, names, target="release"):
        repo, engine, _ = self.fake_repo()
        return self.tool("assemble", repo, self.root / target, engine, self.listing(names))

    def content(self, parent, series=("dragonmaid", "retired"), ranges=None):
        data = Path(parent) / "data"
        for name in series:
            (data / "cards" / name).mkdir(parents=True)
            (data / "cards" / name / "cards.json").write_text(json.dumps({"series": name, "cards": []}))
        (data / "cards/issued_series.json").write_text(json.dumps({"series": sorted(series)}))
        (data / "config").mkdir()
        (data / "config/settings.json").write_text("{}")
        (data / "config/pool.json").write_text(json.dumps(
            {"series": {"dragonmaid": {"active": True}, "retired": {"active": False}}}))
        registry = Path(parent) / "card_ranges.json"
        if ranges is None:
            ranges = {"dragonmaid": {"start_id": 1000, "reserved_count": 100},
                      "retired": {"start_id": 1100, "reserved_count": 100}}
        registry.write_text(json.dumps(ranges))
        return data, registry

    # ---- AC1 assembly ---------------------------------------------------

    def test_assembly_layout(self):
        repo, engine, names = self.fake_repo()
        target = self.root / "release"
        self.ok("assemble", repo, target, engine, self.listing(names))
        files = {path.relative_to(target).as_posix(): path for path in target.rglob("*")
                 if path.is_file()}
        expected = {"bin/inudoge-engine", "bot/index.js", "bot/deploy-commands.js",
                    "bot/package.json", "bot/package-lock.json", "bot/config/env.js",
                    "sql/001_initial.sql", "deploy/backup.sh", "deploy/notify.sh",
                    "deploy/check.sh", "deploy/lib/common.sh", "deploy/lib/engine.sh",
                    "deploy/lib/lock.sh", *(f"systemd/{unit}" for unit in UNITS)}
        self.assertEqual(set(files), expected)
        self.assertEqual(files["bin/inudoge-engine"].read_bytes(), engine.read_bytes())
        self.assertEqual(files["sql/001_initial.sql"].read_text(), "engine/sql/001_initial.sql")
        self.assertEqual(files["systemd/inudoge.service"].read_text(),
                         "deploy/systemd/inudoge.service")
        for name, path in files.items():
            executable = name == "bin/inudoge-engine" or re.fullmatch(r"deploy/\w+\.sh", name)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755 if executable else 0o644, name)
        for path in [target, *target.rglob("*")]:
            if path.is_dir():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755, path)
        # Installed scripts find lib/ beside themselves (C§8.4).
        self.assertTrue((target / "deploy/lib").is_dir())

    def test_assembly_from_this_repository(self):
        # The real tracked layout must assemble into the C§4.2 version directory.
        listing = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--", "bot", "engine/sql",
             "deploy/systemd", "deploy/lib", "deploy/backup.sh", "deploy/notify.sh",
             "deploy/check.sh"], capture_output=True, check=True).stdout
        path = self.root / "listing"
        path.write_bytes(listing)
        engine = self.root / "inudoge-engine"
        engine.write_bytes(b"engine")
        target = self.root / "release"
        self.ok("assemble", ROOT, target, engine, path)
        self.assertEqual(sorted(p.name for p in (target / "systemd").iterdir()), sorted(UNITS))
        self.assertFalse((target / "bot/node_modules").exists())
        self.assertEqual((target / "bot/index.js").read_bytes(), (ROOT / "bot/index.js").read_bytes())
        # After npm ci the same tree still passes, including npm's .bin links.
        (target / "bot/node_modules/.bin").mkdir(parents=True)
        (target / "bot/node_modules/pkg").mkdir()
        (target / "bot/node_modules/.bin/tool").symlink_to("../pkg")
        (target / "REVISION").write_text("a" * 40 + "\n")
        self.ok("verify", target, os.getuid())

    def test_assembly_rejections(self):
        _, _, names = self.fake_repo()
        cases = {
            "traversal": names + ["bot/../local/.env"],
            "absolute": names + ["/etc/passwd"],
            "node_modules": names + ["bot/node_modules/dev/x.js"],
            "other unit": names + ["deploy/systemd/extra.service"],
            "other script": names + ["deploy/install.sh"],
            "non-sql migration": names + ["engine/sql/readme.md"],
        }
        for label, listing in cases.items():
            with self.subTest(label):
                self.assertEqual(self.assemble(listing, label).returncode, 1)
        # Missing pieces fail the final layout check.
        for missing in ("deploy/systemd/inudoge-check.timer", "deploy/lib/lock.sh",
                        "deploy/notify.sh", "engine/sql/001_initial.sql", "bot/package-lock.json"):
            with self.subTest(missing=missing):
                self.assertEqual(self.assemble([n for n in names if n != missing],
                                               missing.replace("/", "_")).returncode, 1)

    def test_assembly_never_reuses_target(self):
        repo, engine, names = self.fake_repo()
        target = self.root / "release"
        target.mkdir()
        (target / "old").write_text("keep")
        self.fails("assemble", repo, target, engine, self.listing(names))
        self.assertEqual((target / "old").read_text(), "keep")
        # A tracked link is refused instead of being followed.
        (repo / "bot/index.js").unlink()
        (repo / "bot/index.js").symlink_to(repo / "local/.env")
        self.fails("assemble", repo, self.root / "other", engine, self.listing(names))

    def test_verify_permissions(self):
        repo, engine, names = self.fake_repo()
        target = self.root / "release"
        self.ok("assemble", repo, target, engine, self.listing(names))
        self.fails("verify", target, os.getuid())
        revision = target / "REVISION"
        revision.write_text("a" * 40 + "\n")
        self.fails("verify", target, os.getuid(), message="bot/node_modules")
        (target / "bot/node_modules").mkdir()
        self.ok("verify", target, os.getuid())
        self.fails("verify", target, os.getuid() + 1)

        def broken(change, undo):
            change()
            self.fails("verify", target, os.getuid())
            undo()
            self.ok("verify", target, os.getuid())

        broken(lambda: revision.write_text("b" * 41 + "\n"),
               lambda: revision.write_text("b" * 64 + "\n"))
        lib = target / "deploy/lib/common.sh"
        broken(lambda: lib.chmod(0o664), lambda: lib.chmod(0o644))
        broken(lambda: lib.chmod(0o755), lambda: lib.chmod(0o644))
        engine_bin = target / "bin/inudoge-engine"
        broken(lambda: engine_bin.chmod(0o644), lambda: engine_bin.chmod(0o755))
        sql = target / "sql"
        broken(lambda: sql.chmod(0o775), lambda: sql.chmod(0o755))
        link = target / "bot/link.js"
        broken(lambda: link.symlink_to("index.js"), link.unlink)
        extra = target / "deploy/install.sh"
        broken(lambda: extra.write_text("x"), extra.unlink)
        unit = target / "systemd/inudoge-check.timer"
        broken(lambda: unit.rename(target / "moved"), lambda: (target / "moved").rename(unit))

    def test_assemble_steps(self):
        self.ordered(body("assemble_release"), 'rev-parse HEAD', "listing=$(mktemp)",
                     'as_admin git -C "$repo_root" ls-files -z -- bot engine/sql deploy/systemd '
                     'deploy/lib deploy/backup.sh deploy/notify.sh deploy/check.sh >"$listing"',
                     'release_tool assemble "$repo_root" "$target" '
                     '"$repo_root/engine/build/inudoge-engine" "$listing"',
                     "cd -- \"$target/bot\" && npm ci --omit=dev",
                     'chown -R -h root:root -- "$target"', 'chmod -R go-w -- "$target"',
                     '"$target/REVISION"', 'release_tool verify "$target" 0', 'rm -f -- "$listing"')
        self.ordered(body("build_and_test"), "as_admin /bin/bash -c",
                     "cmake -S engine -B engine/build -DCMAKE_BUILD_TYPE=Release",
                     "cmake --build engine/build -j", "(cd bot && npm ci)", "python3 tests/run_all.py")
        self.ordered(body("main"), "lock_assembly", 'stage=\'build and test\'', "build_and_test ||",
                     'rm -rf -- "$APP_DIR.new" && assemble_release "$APP_DIR.new"',
                     "with_publication_lock with_operations_lock publish install_locked")

    def test_build_refreshes_test_dependencies(self):
        (self.root / "bin").mkdir()
        bot = self.root / "bot"
        bot.mkdir()
        for cmd, script in {
            "cmake": "exit 0",
            "npm": '[[ $* == ci ]] && read -r version <package-lock.json && '
                   '[[ $version != bad ]] && echo "$version" >installed',
            "python3": '[[ $* == tests/run_all.py ]] && read -r want <bot/package-lock.json && '
                       'read -r have <bot/installed && [[ $have == "$want" ]] && echo "$have"',
        }.items():
            binary = self.root / "bin" / cmd
            binary.write_text("#!/bin/bash\n" + script + "\n")
            binary.chmod(0o755)
        for version in ("clean", "changed", "bad"):
            (bot / "package-lock.json").write_text(version + "\n")
            probe = subprocess.run(["bash", "-c", """
source "$1" || exit 1
repo_root=$2
as_admin(){ PATH="$repo_root/bin" "$@"; }
build_and_test
""", "bash", str(DEPLOY / "install.sh"), str(self.root)],
                                   env={"PATH": "/usr/bin:/bin"}, text=True, capture_output=True)
            self.assertEqual(probe.returncode == 0, version != "bad", probe.stderr)
            self.assertEqual(probe.stdout.strip(), "" if version == "bad" else version)

    # ---- AC2 system, account and directories ----------------------------

    def test_system_and_account(self):
        self.ordered(body("check_system"), "dpkg-query", "apt-get install", "command -v", "/usr/bin/node",
                     "timedatectl set-ntp true",
                     "systemctl enable --now systemd-time-wait-sync.service",
                     "timedatectl show -p NTPSynchronized --value", "== yes")
        account = body("ensure_runtime_user")
        self.ordered(account, "id -u inudoge", "useradd --system --user-group --home-dir /nonexistent "
                     "--no-create-home --shell /usr/sbin/nologin inudoge",
                     "$(id -u inudoge) != 0", '"$(id -u -- "$ADMIN")"',
                     "' sudo '", "' wheel '", "*/nologin || $shell == */false",
                     "LC_ALL=C sudo -n -l -U inudoge", "$status == 1", "is not allowed")
        self.ordered(body("admin_account"), "SUDO_USER", "!= root")
        for command in ("as_admin", "as_inudoge"):
            self.assertIn("/usr/bin/env -i", body(command))

    def test_sudo_denial_must_be_explicit(self):
        for status, policy, allowed in (
            (1, "User inudoge is not allowed to run sudo on pi.", True),
            (0, "Benutzer inudoge darf Befehle ausführen", False),
            (0, "User inudoge may run commands", False),
            (1, "sudo: unavailable", False), (1, "", False),
        ):
            probe = subprocess.run(["bash", "-c", """
source "$1"
ADMIN=admin
id(){ case "$*" in '-nG inudoge') echo inudoge;; '-u inudoge') echo 100;; *) echo 1000;; esac; }
getent(){ echo inudoge:x:100:100::/nonexistent:/usr/sbin/nologin; }
fail(){ return 1; }
useradd(){ return 1; }
sudo(){ [[ $LC_ALL == C ]] || return 2; echo "$POLICY"; return "$STATUS"; }
ensure_runtime_user
""", "bash", str(DEPLOY / "install.sh")], env={"PATH": "/usr/bin:/bin", "POLICY": policy,
                                             "STATUS": str(status)}, capture_output=True)
            self.assertEqual(probe.returncode == 0, allowed, policy)

    def test_directories_and_env_files(self):
        dirs = body("prepare_state_dirs")
        self.ordered(dirs, "! -L $dir",
                     'install -d -o "$ADMIN" -g "$ADMIN_GROUP" -m 0755 -- "$STATE_DIR" "$STAGING_DIR"',
                     'install -d -o inudoge -g inudoge -m 0750 -- "${DB_PATH%/*}" "$LOG_DIR"',
                     'install -d -o root -g root -m 0700 -- "$BACKUP_DIR" "$BACKUP_DIR/db" '
                     '"$BACKUP_DIR/content" "$MONITOR_DIR"',
                     'stat -c %d -- "$STAGING_DIR"', 'stat -c %d -- "$STATE_DIR"')
        # C§8.4 step 2 forbids an empty production data/ in place of provisioning.
        for line in SHELL.splitlines():
            if re.search(r"\b(mkdir|install -d)\b", line):
                self.assertNotRegex(line, r"\$DATA_DIR|\$STATE_DIR/data\b", line)
        self.ordered(body("check_env_files"), '"$ENV_FILE" /etc/inudoge-admin.env',
                     "0:0:600")
        self.ordered(body("main"), "check_system", "ensure_runtime_user && prepare_state_dirs && "
                     "check_env_files")

    def test_script_boundaries(self):
        subprocess.run(["bash", "-n"], input=INSTALL, text=True, check=True)
        self.assertNotRegex(SHELL, r"DISCORD_TOKEN|ADMIN_WEBHOOK_URL|set -x|local/\.env")
        self.assertIn('source "$repo_root/deploy/lib/lock.sh" || exit 1', SHELL)
        self.assertIn('source "$repo_root/deploy/lib/engine.sh" || exit 1', SHELL)
        self.assertTrue(SHELL.rstrip().endswith('if [[ ${BASH_SOURCE[0]} == "$0" ]]; then\n'
                                                '    main "$@"\n    exit $?\nfi'))
        # Root never opens SQLite or runs the engine directly (C§8.1, E§2.3).
        for line in SHELL.splitlines():
            if re.search(r"\bsqlite3 -", line):
                self.assertIn("as_inudoge sqlite3", line)
            self.assertNotIn('"$ENGINE_BIN"', line)
        self.assertEqual(sorted(re.findall(r"run_engine (\w+(?: \w+)?)", SHELL)),
                         ["health production", "health staging", "migrate"])
        # Backups always go through the installed backup.sh nested in the held lock.
        self.assertEqual(re.findall(r'"\$APP_DIR/deploy/backup\.sh" (\w+)', SHELL),
                         ["db", "content", "db"])

    # ---- AC3 order of steps 4-10 ----------------------------------------

    def test_install_order(self):
        self.ordered(body("install_locked"),
                     "database_state", "release_tool classify", "release_tool registry",
                     'rm -f -- "$READY_MARKER"',
                     "systemctl stop inudoge.service", "! systemctl is-active --quiet inudoge.service",
                     'rm -rf -- "$APP_DIR.prev" && mv -T -- "$APP_DIR" "$APP_DIR.prev"',
                     'mv -T -- "$APP_DIR.new" "$APP_DIR"',
                     "install_units",
                     'if [[ -e $DB_PATH || -L $DB_PATH ]]; then',
                     '"$APP_DIR/deploy/backup.sh" db', "fresh_db=1",
                     "run_engine migrate",
                     'prepare_staging "$source"', 'mv -T -- "$STAGING_DIR/data" "$DATA_DIR"',
                     'release_tool content-check "$DATA_DIR"',
                     "check_runtime_permissions && run_engine health production",
                     "register_commands",
                     "if [[ $mode != keep ]]; then",
                     '"$APP_DIR/deploy/backup.sh" content) && touch -- "$READY_MARKER"',
                     'systemctl enable --now "${TIMERS[@]}" && systemctl enable inudoge.service',
                     "systemctl start inudoge.service",
                     "final_health", "systemctl stop inudoge.service",
                     "if (( fresh_db )); then", '"$APP_DIR/deploy/backup.sh" db')
        self.ordered(body("install_units"), 'for unit in "${UNITS[@]}"',
                     'install -o root -g root -m 0644 -- "$APP_DIR/systemd/$unit" '
                     '"/etc/systemd/system/$unit"', "systemctl daemon-reload")
        units = re.search(r"^UNITS=\(([^)]*)\)", SHELL, re.M)[1].split()
        self.assertEqual(units, UNITS)
        self.assertEqual(sorted(UNITS), sorted(p.name for p in (DEPLOY / "systemd").iterdir()))

    def test_staging_preparation(self):
        self.ordered(body("prepare_staging"),
                     'as_admin mkdir -m 0755 -- "$STAGING_DIR/data"',
                     'as_admin cp -R -- "$source/cards" "$STAGING_DIR/data/cards"',
                     'as_admin cp -R -- "$source/config" "$STAGING_DIR/data/config"',
                     "for file in settings.json pool.json",
                     '|| -L $STAGING_DIR/data/config/$file ]] ||',
                     'as_admin cp -- "$repo_root/config/$file"',
                     'as_admin python3 "$repo_root/tools/build_cards_json.py" "${series%/}"',
                     'release_tool content-check "$STAGING_DIR/data" '
                     '"$repo_root/tools/card_ranges.json"',
                     'set_content_permissions "$STAGING_DIR/data"',
                     'check_runtime_permissions "$STAGING_DIR/data"',
                     "run_engine health staging")
        self.ordered(body("set_content_permissions"), 'chown -R -h -- "$ADMIN:$ADMIN_GROUP"',
                     "-type d -exec chmod 0755", "-type f -exec chmod 0644")
        # The publication lock is outermost, then the operations lock (C§6.7, C§8.4 step 6).
        self.assertEqual(SHELL.count("with_publication_lock with_operations_lock publish"), 1)

    def test_command_registration(self):
        register = body("register_commands")
        self.ordered(register, "systemd-run", "--wait --pipe", "--uid=inudoge --gid=inudoge",
                     '-p EnvironmentFile="$ENV_FILE"', '--working-directory="$APP_DIR/bot"',
                     '"$npm_bin" run deploy-commands')
        self.assertNotIn("source", register)
        self.assertNotIn("cat ", register)
        # Simulated order: after production health, before any service start (B§2.3).
        locked = body("install_locked")
        self.assertLess(locked.index("run_engine health production"),
                        locked.index("register_commands"))
        self.assertLess(locked.index("register_commands"),
                        locked.index("systemctl start inudoge.service"))

    # ---- AC4 content state, D5 and first-install interruption -----------

    def state(self, *paths, archive=False):
        state = self.root / "state"
        (state / "staging").mkdir(parents=True, exist_ok=True)
        (state / "backups/content").mkdir(parents=True, exist_ok=True)
        for path in paths:
            (state / path).mkdir(parents=True, exist_ok=True) if not path.endswith("ready") \
                else (state / path).write_text("")
        if archive:
            (state / "backups/content/inudoge-content-20261220T000000Z.tar.gz").write_bytes(b"x")
        return state

    def classify(self, state, source=0, discard=0, db="none"):
        return self.tool("classify", state, source, discard, db)

    def test_classify_matrix(self):
        def expect(mode, *paths, archive=False, **kwargs):
            state = self.state(*paths, archive=archive)
            result = self.classify(state, **kwargs)
            if mode is None:
                self.assertEqual(result.returncode, 1, result.stdout)
            else:
                self.assertEqual((result.returncode, result.stdout.strip()), (0, mode),
                                 result.stderr)
            shutil.rmtree(state)

        # Reinstall keeps committed content; never a source or discard.
        expect("keep", "data", "content-ready", archive=True)
        expect("keep", "data", "content-ready", db="players")
        expect(None, "data", "content-ready", source=1)
        expect(None, "data", "content-ready", discard=1)
        # Step 7 done earlier, no archive yet: verify, never regenerate.
        expect(None, "data")
        expect(None, "data", "data.prev", db="empty")
        expect(None, "content-ready", source=1, db="empty")
        expect(None, "staging/data.base", source=1, db="none")
        expect(None, "data", "content-ready", "update-in-progress")
        state = self.state("data")
        (state / "initial-content.sha256").write_text("a" * 64 + "\n")
        self.assertEqual(self.classify(state, db="empty").stdout.strip(), "verify")
        self.assertEqual(self.classify(state, db="players").returncode, 1)
        shutil.rmtree(state)
        expect(None, "data", source=1)
        # Uncommitted publication or restore in progress: stop.
        expect(None, "data", archive=True)
        # Production directory lost or history unclear: never a first install.
        expect(None, archive=True, source=1)
        expect(None, "data.prev", source=1)
        expect(None, "backups/updates", source=1, db="empty")
        expect(None, "backups/db/inudoge-db-20261220T000000Z.sqlite.gz", source=1)
        expect(None, "backups/db/inudoge-db-20261220T000000Z.sqlite.gz", source=1, db="empty")
        expect(None, source=1, db="players")
        expect(None, source=1, db="unknown")
        # New content needs a source.
        expect(None)
        expect("new", source=1)
        expect("new", source=1, db="empty")
        # Interrupted first install: only with the explicit confirmation.
        expect(None, "staging/data", source=1)
        expect("new-discard", "staging/data", source=1, discard=1)
        expect(None, "staging/data", source=1, discard=1, db="players")
        expect(None, source=1, discard=1)

    def test_content_check(self):
        data, registry = self.content(self.root)
        self.ok("content-check", data, registry)

        def broken(change, undo, message=None):
            change()
            self.fails("content-check", data, registry, message=message)
            undo()
            self.ok("content-check", data, registry)

        issued = data / "cards/issued_series.json"
        original = issued.read_text()
        for value in ({"series": ["dragonmaid"]}, {"series": ["retired", "dragonmaid"]},
                      {"series": ["dragonmaid", "dragonmaid", "retired"]},
                      {"series": ["dragonmaid", "retired", "extra"]}, {"series": "x"}, []):
            broken(lambda v=value: issued.write_text(json.dumps(v)),
                   lambda: issued.write_text(original))
        broken(issued.unlink, lambda: issued.write_text(original))
        manifest = data / "cards/retired/cards.json"
        broken(lambda: manifest.rename(self.root / "m"), lambda: (self.root / "m").rename(manifest),
               message="FileNotFoundError")
        original_manifest = manifest.read_text()
        broken(lambda: manifest.write_text(json.dumps({"series": "retired",
                                                       "cards": [{"id": "999999"}]})),
               lambda: manifest.write_text(original_manifest), message="outside registered range")
        stray = data / "cards/stray.txt"
        broken(lambda: stray.write_text("x"), stray.unlink)
        pool = data / "config/pool.json"
        pool_text = pool.read_text()
        for value in ({"series": {}}, {"series": {"dragonmaid": {"active": False}}},
                      {"series": {"dragonmaid": {"active": True}, "other": {"active": True}}},
                      {"series": {"dragonmaid": {"active": 1}}}, {"series": ["dragonmaid"]}):
            broken(lambda v=value: pool.write_text(json.dumps(v)),
                   lambda: pool.write_text(pool_text))
        broken(lambda: pool.write_text('{"series": {"dragonmaid": {"active": true}}, "series": {}}'),
               lambda: pool.write_text(pool_text))
        settings = data / "config/settings.json"
        broken(settings.unlink, lambda: settings.write_text("{}"))
        reg_text = registry.read_text()
        broken(lambda: registry.write_text(json.dumps({"dragonmaid": {"start_id": 1,
                                                                       "reserved_count": 9}})),
               lambda: registry.write_text(reg_text), message="series without a registered range")

    def test_d5_gate(self):
        registry = self.root / "card_ranges.json"
        for value in ({}, [], "x"):
            registry.write_text(json.dumps(value))
            self.fails("registry", registry, message="D5")
        registry.write_text('{"a": {"start_id": 1, "reserved_count": 1}}')
        self.ok("registry", registry)
        for invalid in ({"a": {"start_id": True, "reserved_count": 1}},
                        {"a": {"start_id": 1, "reserved_count": 2},
                         "b": {"start_id": 2, "reserved_count": 1}}):
            registry.write_text(json.dumps(invalid))
            self.fails("registry", registry)
        data, empty = self.content(self.root / "x", ranges={})
        self.fails("content-check", data, empty, message="D5")
        locked = body("install_locked")
        self.ordered(locked, "if [[ $mode != keep ]]; then",
                     'release_tool registry "$repo_root/tools/card_ranges.json"',
                     "stage='switch program'")

    def test_interruption_handling(self):
        locked = body("install_locked")
        self.ordered(locked, "new|new-discard)", "if [[ $mode == new-discard ]]; then",
                     "discarded-$(date -u +%Y%m%dT%H%M%SZ)", '[[ ! -e $name ]] && mv -T -- '
                     '"$STAGING_DIR/data" "$name"', 'prepare_staging "$source"',
                     "staging/data kept", "verify)", "release_tool content-check",
                     "service kept stopped")
        self.assertNotRegex(SHELL, r"rm -rf? -- \"?\$STAGING_DIR/data|rm -rf? -- \"?\$DATA_DIR")
        self.assertNotIn("issued_series.json", SHELL)
        self.ordered(body("database_state"), 'as_inudoge sqlite3 -bail "file:$DB_PATH?mode=ro"',
                     "FROM users", "FROM inventory", "FROM draw_history", "empty", "players")

    # ---- AC5 failure handling -------------------------------------------

    def test_failures_notify_and_stop(self):
        self.ordered(body("fail"), 'ops_error "install failed at $stage: $1"',
                     '"$repo_root/deploy/notify.sh" \'inudoge install failed\' "stage: $stage; $1"',
                     "return 1")
        locked = body("install_locked")
        failures = re.findall(r"\{ (?:systemctl stop inudoge\.service; )?fail '([^']+)'", locked)
        self.assertGreaterEqual(len(failures), 14)
        self.assertEqual(locked.count('return "$INSTALL_FAILED"'), len(failures))
        for message in ("final health failed; service stopped", "cannot start units"):
            self.assertIn(f"systemctl stop inudoge.service; fail '{message}'", locked)
        main = body("main")
        self.ordered(main, "status=$?", "(( status == INSTALL_FAILED )) || fail "
                     "'publication or operations lock unavailable'", "return 1",
                     "install complete")
        # Each stage is named so a notification says where the install stopped.
        stages = re.findall(r"stage='([^']+)'", SHELL)
        self.assertEqual(sorted(stages), sorted([
            "check system", "accounts and directories", "build and test", "assemble",
            "content state", "switch program", "install units", "migrate", "prepare content",
            "switch content", "verify content", "production health", "register commands",
            "archive content", "start", "final health", "first database backup"]))


if __name__ == "__main__":
    unittest.main()
