#!/bin/bash
# First installation and reinstallation (C§8.4). Run with sudo from the
# administrator's working copy:
#   sudo deploy/install.sh [--content SOURCE] [--discard-failed-staging]
# SOURCE holds cards/<series>/ images and an optional config/. It is required
# only while /var/lib/inudoge/data does not exist, and refused otherwise.
# --discard-failed-staging is the administrator's confirmation that a leftover
# staging/data comes from an interrupted first install that never issued cards.
# update.sh (TASK-0605) sources this file for build_and_test and assemble_release,
# the single implementation of version assembly; main runs only when executed.
# Each "A && B || handler" runs its handler when any step fails (SC2015). The
# single-quoted bash -c bodies expand in the child (SC2016).
# shellcheck disable=SC2015,SC2016
repo_root=$(CDPATH='' cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd) || exit 1
source "$repo_root/deploy/lib/lock.sh" || exit 1
source "$repo_root/deploy/lib/engine.sh" || exit 1

# Shared with inudoge.service ConditionPathExists (TASK-0612).
READY_MARKER=$STATE_DIR/content-ready
INITIAL_PROOF=$STATE_DIR/initial-content.sha256
UNITS=(inudoge.service inudoge-backup.service inudoge-backup.timer
       inudoge-notify@.service inudoge-check.service inudoge-check.timer)
TIMERS=(inudoge-backup.timer inudoge-check.timer)
INSTALL_FAILED=3
stage=start

# release_tool assemble REPO TARGET ENGINE LIST (NUL-separated tracked paths)
#              verify TARGET UID | registry FILE | content-check DATA REGISTRY
#              classify STATE_DIR HAS_SOURCE DISCARD DB_STATE
release_tool() {
    python3 -I - "$@" <<'PY'
import json
import os
import re
import shutil
import stat
import sys
from pathlib import Path, PurePosixPath

UNITS = {"inudoge.service", "inudoge-backup.service", "inudoge-backup.timer",
         "inudoge-notify@.service", "inudoge-check.service", "inudoge-check.timer"}
SCRIPTS = {"backup.sh", "notify.sh", "check.sh"}
LIBS = {"common.sh", "engine.sh", "lock.sh"}
BOT = {"index.js", "deploy-commands.js", "package.json", "package-lock.json"}
ENGINE = PurePosixPath("bin/inudoge-engine")
EXECUTABLES = {ENGINE} | {PurePosixPath("deploy", name) for name in SCRIPTS}


class Invalid(ValueError):
    pass


def destination(name):
    """Map a tracked repository path to its place in a version directory (C§8.4)."""
    path = PurePosixPath(name)
    parts = path.parts
    if name != str(path) or path.is_absolute() or ".." in parts or len(parts) < 2:
        raise Invalid(name)
    if parts[0] == "bot" and parts[1] != "node_modules":
        return path
    if parts[:2] == ("engine", "sql") and len(parts) == 3 and parts[2].endswith(".sql"):
        return PurePosixPath("sql", parts[2])
    if parts[:2] == ("deploy", "systemd") and len(parts) == 3 and parts[2] in UNITS:
        return PurePosixPath("systemd", parts[2])
    if parts[0] == "deploy" and len(parts) == 2 and parts[1] in SCRIPTS:
        return path
    if parts[:2] == ("deploy", "lib") and len(parts) == 3 and parts[2] in LIBS:
        return path
    raise Invalid(name)


def assemble(repo, target, engine, listing):
    names = [name for name in Path(listing).read_bytes().decode("utf-8").split("\0") if name]
    plan = {}
    for name in names:
        dest = destination(name)
        if dest in plan:
            raise Invalid(name)
        plan[dest] = Path(repo, name)
    plan[ENGINE] = Path(engine)
    target = Path(target)
    target.mkdir()  # never reuse an existing directory
    target.chmod(0o755)
    for dest, source in sorted(plan.items()):
        if not stat.S_ISREG(os.lstat(source).st_mode):
            raise Invalid(str(source))
        out = target / dest
        for parent in reversed(dest.parents[:-1]):
            directory = target / parent
            if not directory.exists():
                directory.mkdir()
                directory.chmod(0o755)
        shutil.copyfile(source, out, follow_symlinks=False)
        out.chmod(0o755 if dest in EXECUTABLES else 0o644)
    verify(target, os.getuid(), installed=False)


def verify(target, uid, installed=True):
    """Layout and C§8.2 permissions: no group or other write anywhere."""
    target = Path(target)
    expected = {
        "": {"bin", "bot", "sql", "deploy", "systemd"},
        "bin": {"inudoge-engine"},
        "deploy": SCRIPTS | {"lib"},
        "deploy/lib": LIBS,
        "systemd": UNITS,
    }
    if installed:
        expected[""].add("REVISION")
    for directory, names in expected.items():
        if {entry.name for entry in (target / directory).iterdir()} != names:
            raise Invalid(directory or ".")
    sql = list((target / "sql").iterdir())
    if not sql or any(not entry.name.endswith(".sql") for entry in sql):
        raise Invalid("sql")
    required = ([PurePosixPath("bot", name) for name in BOT]
                + [PurePosixPath("deploy/lib", name) for name in LIBS]
                + [PurePosixPath("systemd", name) for name in UNITS]
                + [PurePosixPath("sql", entry.name) for entry in sql] + sorted(EXECUTABLES))
    if installed:
        required.append(PurePosixPath("REVISION"))
    for path in required:
        mode = os.lstat(target / path).st_mode
        wanted = 0o755 if path in EXECUTABLES else 0o644
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != wanted:
            raise Invalid(str(path))
    if installed and not re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?\n",
                                      (target / "REVISION").read_bytes()):
        raise Invalid("REVISION")
    if installed and not (target / "bot/node_modules").is_dir():
        raise Invalid("bot/node_modules")
    modules = target / "bot/node_modules"
    for current, dirs, files in os.walk(target):
        for name in [""] + dirs + files:
            path = Path(current, name) if name else Path(current)
            info = os.lstat(path)
            if info.st_uid != uid or (not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o022):
                raise Invalid(str(path.relative_to(target)))
            # npm links executables under node_modules/.bin; nothing else may link.
            if stat.S_ISLNK(info.st_mode) and modules not in path.parents:
                raise Invalid(str(path.relative_to(target)))


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Invalid("duplicate key")
    return result


def reject_constant(value):
    raise Invalid(value)


def load(path):
    if not stat.S_ISREG(os.lstat(path).st_mode):
        raise Invalid(str(path))
    with open(path, encoding="utf-8") as source:
        return json.load(source, object_pairs_hook=unique_object,
                         parse_constant=reject_constant)


def registry(path):
    """D5 (C§4.4): formal ranges must be recorded before formal content."""
    ranges = load(path)
    if not isinstance(ranges, dict) or not ranges:
        raise Invalid("card_ranges.json has no confirmed series (D5)")
    bounds = {}
    for name, entry in ranges.items():
        if not re.fullmatch(r"[a-z0-9_-]{1,32}", name) or not isinstance(entry, dict):
            raise Invalid("invalid series range")
        start, count = entry.get("start_id"), entry.get("reserved_count")
        if type(start) is not int or type(count) is not int or min(start, count) <= 0:
            raise Invalid("invalid series range")
        bounds[name] = start, start + count
    ordered = sorted(bounds.values())
    if any(a[1] > b[0] for a, b in zip(ordered, ordered[1:])):
        raise Invalid("overlapping series ranges")
    return bounds


def content_check(data, registry_path):
    """Issued series record, manifests, ranges and pool agree (C§8.4 step 6, S§7.3)."""
    ranges = registry(registry_path)
    cards = Path(data, "cards")
    issued = load(cards / "issued_series.json")
    series = issued.get("series") if isinstance(issued, dict) else None
    if (not isinstance(series, list) or not all(isinstance(name, str) for name in series)
            or series != sorted(set(series), key=str.encode)):
        raise Invalid("issued_series.json")
    found = set()
    for entry in cards.iterdir():
        if entry.name == "issued_series.json":
            continue
        if not stat.S_ISDIR(os.lstat(entry).st_mode):
            raise Invalid(entry.name)
        manifest = load(entry / "cards.json")
        if entry.name not in ranges:
            raise Invalid("series without a registered range")
        if (not isinstance(manifest, dict) or manifest.get("series") != entry.name
                or not isinstance(manifest.get("cards"), list)):
            raise Invalid(f"{entry.name}/cards.json")
        start, end = ranges[entry.name]
        for card in manifest["cards"]:
            number = card.get("id") if isinstance(card, dict) else None
            if (not isinstance(number, str) or not re.fullmatch(r"[1-9][0-9]*", number)
                    or not start <= int(number) < end):
                raise Invalid(f"card outside registered range: {entry.name}")
        found.add(entry.name)
    if set(series) != found:
        raise Invalid("issued series record does not match manifests")
    pool = load(Path(data, "config/pool.json"))
    entries = pool.get("series") if isinstance(pool, dict) else None
    if (not isinstance(entries, dict) or not entries or not entries.keys() <= found
            or not all(isinstance(value, dict) and type(value.get("active")) is bool
                       for value in entries.values())
            or not any(value["active"] for value in entries.values())):
        raise Invalid("pool.json does not match confirmed series")
    load(Path(data, "config/settings.json"))


def classify(state, has_source, discard, db):
    """Decide what an install may do with content (C§8.4 steps 6-7, 9 and notes)."""
    state = Path(state)
    exists = os.path.lexists
    content = state / "backups/content"
    archives = content.is_dir() and any(content.iterdir())
    ready = state / "content-ready"
    proof = state / "initial-content.sha256"
    history = any(exists(state / name) for name in
                  ("data.prev", "staging/data.base", "staging/data.failed", "backups/updates"))
    snapshots = state / "backups/db"
    if snapshots.is_dir():
        # A retry after migrate may already have backed up the empty database.
        history |= any(db != "empty" or not (snapshots / (p.name + ".extra")).is_file()
                       for p in snapshots.glob("inudoge-db-*.sqlite.gz"))
    if exists(state / "update-in-progress"):
        raise Invalid("unfinished program update")
    if exists(state / "data"):
        if has_source or discard:
            raise Invalid("data/ exists; content is kept and no source may be used")
        if not (state / "data").is_dir() or (state / "data").is_symlink():
            raise Invalid("production data directory is not safe")
        if ready.is_file() and not ready.is_symlink():
            return "keep"
        if archives or history or db != "empty" or not proof.is_file() or proof.is_symlink():
            raise Invalid("content not committed or blocked; finish publication or restore first")
        return "verify"
    if archives or history or exists(ready) or (exists(proof) and
            (not discard or not proof.is_file() or proof.is_symlink())):
        raise Invalid("production content missing; restore the newest verified version")
    if db != "none" and db != "empty":
        raise Invalid("database holds player records; history unclear")
    if not has_source:
        raise Invalid("a content source is required for a new data/")
    if exists(state / "staging/data"):
        if not discard:
            raise Invalid("leftover staging/data; inspect it before --discard-failed-staging")
        return "new-discard"
    if discard:
        raise Invalid("no staging/data to discard")
    return "new"


try:
    command, *args = sys.argv[1:]
    if command == "assemble":
        assemble(*args)
    elif command == "verify":
        verify(args[0], int(args[1]))
    elif command == "registry":
        registry(*args)
    elif command == "content-check":
        content_check(*args)
    elif command == "classify":
        print(classify(args[0], args[1] == "1", args[2] == "1", args[3]))
    else:
        raise Invalid(command)
except (ValueError, OSError, KeyError, TypeError, IndexError, RecursionError) as error:
    message = str(error) if isinstance(error, Invalid) else type(error).__name__
    sys.exit(f"release: {message}")
PY
}

# Notify with the stage and a fixed summary only (C§7.2), never command output.
fail() {
    ops_error "install failed at $stage: $1" || :
    "$repo_root/deploy/notify.sh" 'inudoge install failed' "stage: $stage; $1" || :
    return 1
}

as_inudoge() {
    runuser -u inudoge -- /usr/bin/env -i PATH=/usr/bin:/bin "$@"
}

as_admin() {
    runuser -u "$ADMIN" -- /usr/bin/env -i HOME="$ADMIN_HOME" PATH=/usr/local/bin:/usr/bin:/bin \
        LANG=C.UTF-8 "$@"
}

# The administrator is the sudo caller. Builds, tests, staging and the generator
# run as that account, so the working copy and staging never gain root files.
admin_account() {
    [[ -n ${SUDO_USER:-} && $SUDO_USER != root ]] &&
        ADMIN=$SUDO_USER && ADMIN_HOME=$(getent passwd -- "$ADMIN" | cut -d: -f6) &&
        ADMIN_GROUP=$(id -gn -- "$ADMIN") && [[ -n $ADMIN_HOME && -n $ADMIN_GROUP ]]
}

# Step 1. Use only the configured system repositories. The administrator
# provisions Node 24 when the distribution does not provide that major.
check_system() {
    local cmd package missing=()
    for package in git cmake build-essential python3 sqlite3 libsqlite3-dev util-linux \
                   gzip tar curl systemd-timesyncd; do
        [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null) == 'install ok installed' ]] ||
            missing+=("$package")
    done
    [[ -x /usr/bin/node ]] || missing+=(nodejs)
    if (( ${#missing[@]} )); then
        apt-get update && apt-get install -y --no-remove -- "${missing[@]}" ||
            { fail 'system dependency installation failed'; return 1; }
    fi
    if ! command -v npm >/dev/null; then
        apt-get update && apt-get install -y --no-remove -- npm ||
            { fail 'npm installation failed'; return 1; }
    fi
    for cmd in git cmake c++ python3 sqlite3 npm flock runuser systemctl systemd-run \
               timedatectl useradd getent install tar gzip sha256sum curl; do
        command -v "$cmd" >/dev/null || { fail "missing dependency: $cmd"; return 1; }
    done
    /usr/bin/node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a===24 && b>=2 ? 0 : 1)' &&
        python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
        { fail 'Node ^24.2.0 and Python 3.11+ required'; return 1; }
    timedatectl set-ntp true || { fail 'cannot enable network time'; return 1; }
    systemctl enable --now systemd-time-wait-sync.service ||
        { fail 'cannot enable systemd-time-wait-sync.service'; return 1; }
    [[ $(timedatectl show -p NTPSynchronized --value) == yes ]] ||
        { fail 'system clock is not synchronized'; return 1; }
}

# Step 2. C§8.1: a dedicated, unprivileged account without a login shell or sudo.
ensure_runtime_user() {
    local groups shell policy status
    id -u inudoge >/dev/null 2>&1 ||
        useradd --system --user-group --home-dir /nonexistent --no-create-home \
            --shell /usr/sbin/nologin inudoge || { fail 'cannot create inudoge'; return 1; }
    groups=" $(id -nG inudoge) " && shell=$(getent passwd inudoge | cut -d: -f7) &&
        (( $(id -u inudoge) != 0 )) && [[ $(id -u inudoge) != "$(id -u -- "$ADMIN")" ]] &&
        [[ $groups != *' sudo '* && $groups != *' wheel '* && $groups != *' admin '* ]] &&
        [[ $shell == */nologin || $shell == */false ]] &&
        { policy=$(LC_ALL=C sudo -n -l -U inudoge 2>&1); status=$?
          [[ $status == 1 && $policy == "User inudoge is not allowed to run sudo on "* &&
             $policy != *$'\n'* ]]; } ||
        { fail 'inudoge must be an unprivileged account without sudo or a shell'; return 1; }
}

# Step 2. C§8.2 owners and modes. data/ is never created here.
prepare_state_dirs() {
    local dir
    for dir in "$STATE_DIR" "$STAGING_DIR" "${DB_PATH%/*}" "$LOG_DIR" "$BACKUP_DIR" \
               "$BACKUP_DIR/db" "$BACKUP_DIR/content" "$MONITOR_DIR"; do
        [[ ! -L $dir ]] || { fail "$dir must not be a link"; return 1; }
    done
    install -d -o "$ADMIN" -g "$ADMIN_GROUP" -m 0755 -- "$STATE_DIR" "$STAGING_DIR" &&
        install -d -o inudoge -g inudoge -m 0750 -- "${DB_PATH%/*}" "$LOG_DIR" &&
        install -d -o root -g root -m 0700 -- "$BACKUP_DIR" "$BACKUP_DIR/db" \
            "$BACKUP_DIR/content" "$MONITOR_DIR" ||
        { fail 'cannot prepare state directories'; return 1; }
    [[ $(stat -c %d -- "$STAGING_DIR") == "$(stat -c %d -- "$STATE_DIR")" ]] ||
        { fail 'staging must share the state file system'; return 1; }
}

# Step 2. The administrator writes both files; the script only checks them.
check_env_files() {
    local file
    for file in "$ENV_FILE" /etc/inudoge-admin.env; do
        [[ -f $file && ! -L $file && $(stat -c '%u:%g:%a' -- "$file") == 0:0:600 ]] ||
            { fail "$file must exist as root:root 0600"; return 1; }
    done
}

# Step 3 and C§8.6 step 2: release build and every local automated test (C§11.6).
build_and_test() {
    as_admin /bin/bash -c 'cd -- "$1" &&
        cmake -S engine -B engine/build -DCMAKE_BUILD_TYPE=Release &&
        cmake --build engine/build -j &&
        (cd bot && npm ci) &&
        python3 tests/run_all.py' bash "$repo_root"
}

# Step 3 and C§8.6 step 3: assemble a complete version into a new directory.
# Only tracked files are copied, so local data, credentials and dev packages stay out.
assemble_release() {
    local target=$1 listing revision changes status=1
    revision=$(as_admin git -C "$repo_root" rev-parse HEAD) &&
        changes=$(as_admin git -C "$repo_root" status --porcelain --untracked-files=no) &&
        [[ -z $changes && $revision =~ ^[0-9a-f]{40,64}$ ]] || return 1
    listing=$(mktemp) || return 1
    if as_admin git -C "$repo_root" ls-files -z -- bot engine/sql deploy/systemd deploy/lib \
            deploy/backup.sh deploy/notify.sh deploy/check.sh >"$listing" &&
        release_tool assemble "$repo_root" "$target" "$repo_root/engine/build/inudoge-engine" \
            "$listing" &&
        (CDPATH='' cd -- "$target/bot" && npm ci --omit=dev) &&
        chown -R -h root:root -- "$target" && chmod -R go-w -- "$target" &&
        printf '%s\n' "$revision" >"$target/REVISION" && chmod 0644 "$target/REVISION" &&
        release_tool verify "$target" 0; then
        status=0
    fi
    rm -f -- "$listing"
    return "$status"
}

install_units() {
    local unit
    for unit in "${UNITS[@]}"; do
        install -o root -g root -m 0644 -- "$APP_DIR/systemd/$unit" "/etc/systemd/system/$unit" ||
            return 1
    done
    systemctl daemon-reload
}

# Whether an existing database already holds player records.
database_state() {
    local rows
    if [[ ! -e $DB_PATH && ! -L $DB_PATH ]]; then
        printf 'none\n'
        return 0
    fi
    rows=$(as_inudoge sqlite3 -bail "file:$DB_PATH?mode=ro" \
        'SELECT (SELECT COUNT(*) FROM users) + (SELECT COUNT(*) FROM inventory) + (SELECT COUNT(*) FROM draw_history);') ||
        return 1
    if [[ $rows == 0 ]]; then printf 'empty\n'; else printf 'players\n'; fi
}

set_content_permissions() {
    chown -R -h -- "$ADMIN:$ADMIN_GROUP" "$1" &&
        find "$1" -type d -exec chmod 0755 {} + &&
        find "$1" -type f -exec chmod 0644 {} +
}

# Step 6 under the publication lock: a fresh staging/data with complete cards/
# and config/, templates only for missing configuration files.
prepare_staging() {
    local source=$1 file series
    as_admin mkdir -m 0755 -- "$STAGING_DIR/data" &&
        as_admin cp -R -- "$source/cards" "$STAGING_DIR/data/cards" || return 1
    if [[ -d $source/config ]]; then
        as_admin cp -R -- "$source/config" "$STAGING_DIR/data/config" || return 1
    else
        as_admin mkdir -m 0755 -- "$STAGING_DIR/data/config" || return 1
    fi
    for file in settings.json pool.json; do
        [[ -e $STAGING_DIR/data/config/$file || -L $STAGING_DIR/data/config/$file ]] ||
            as_admin cp -- "$repo_root/config/$file" "$STAGING_DIR/data/config/$file" || return 1
    done
    for series in "$STAGING_DIR"/data/cards/*/; do
        [[ -d $series ]] || continue
        as_admin python3 "$repo_root/tools/build_cards_json.py" "${series%/}" || return 1
    done
    release_tool content-check "$STAGING_DIR/data" "$repo_root/tools/card_ranges.json" &&
        set_content_permissions "$STAGING_DIR/data" &&
        check_runtime_permissions "$STAGING_DIR/data" &&
        run_engine health staging >/dev/null
}

# Step 8. systemd reads the environment file for the registration process only,
# as the runtime account, so no credential reaches argv, this shell or the engine.
register_commands() {
    local npm_bin
    npm_bin=$(command -v npm) || return 1
    systemd-run --quiet --wait --pipe --collect --uid=inudoge --gid=inudoge \
        -p EnvironmentFile="$ENV_FILE" -p PrivateTmp=yes -E HOME=/tmp \
        --working-directory="$APP_DIR/bot" "$npm_bin" run deploy-commands
}

# Steps 4-10 hold the publication lock and then the operations lock.
install_locked() {
    local source=$1 discard=$2 mode db name fresh_db=0
    stage='content state'
    if [[ ! -f $READY_MARKER || ! -d $DATA_DIR ]]; then
        db=$(database_state) || { fail 'cannot verify existing database'; return "$INSTALL_FAILED"; }
    else
        db=unknown
    fi
    mode=$(release_tool classify "$STATE_DIR" "$([[ -n $source ]] && echo 1 || echo 0)" \
        "$discard" "$db") || { fail 'content state does not allow this install'; return "$INSTALL_FAILED"; }
    if [[ $mode == verify ]]; then
        local fingerprint
        fingerprint=$(content_fingerprint "$DATA_DIR") &&
            printf '%s\n' "$fingerprint" | cmp -s - "$INITIAL_PROOF" ||
            { fail 'original content cannot be confirmed'; return "$INSTALL_FAILED"; }
    fi
    # D5 must be confirmed before formal content is prepared or verified.
    if [[ $mode != keep ]]; then
        release_tool registry "$repo_root/tools/card_ranges.json" ||
            { fail 'D5 ranges are not confirmed'; return "$INSTALL_FAILED"; }
        # C§8.3: nothing may start before content is checked and archived.
        rm -f -- "$READY_MARKER" || { fail 'cannot block service start'; return "$INSTALL_FAILED"; }
    fi

    stage='switch program'
    # A first install has no loaded unit yet; stop only what is running.
    { ! systemctl is-active --quiet inudoge.service || systemctl stop inudoge.service; } &&
        ! systemctl is-active --quiet inudoge.service ||
        { fail 'cannot stop service'; return "$INSTALL_FAILED"; }
    if [[ -e $APP_DIR || -L $APP_DIR ]]; then
        rm -rf -- "$APP_DIR.prev" && mv -T -- "$APP_DIR" "$APP_DIR.prev" ||
            { fail 'cannot move the current program aside'; return "$INSTALL_FAILED"; }
    fi
    mv -T -- "$APP_DIR.new" "$APP_DIR" || { fail 'cannot place the program'; return "$INSTALL_FAILED"; }

    stage='install units'
    install_units || { fail 'cannot install units'; return "$INSTALL_FAILED"; }

    stage='migrate'
    if [[ -e $DB_PATH || -L $DB_PATH ]]; then
        name=$("$APP_DIR/deploy/backup.sh" db) ||
            { fail 'pre-migration backup failed'; return "$INSTALL_FAILED"; }
        printf 'inudoge: pre-migration backup %s\n' "$name" >&2
    else
        fresh_db=1
    fi
    run_engine migrate >/dev/null || { fail 'migrate failed'; return "$INSTALL_FAILED"; }

    case $mode in
        new|new-discard)
            stage='prepare content'
            if [[ $mode == new-discard ]]; then
                name=$STAGING_DIR/discarded-$(date -u +%Y%m%dT%H%M%SZ)
                [[ ! -e $name ]] && mv -T -- "$STAGING_DIR/data" "$name" ||
                    { fail 'cannot set the failed staging copy aside'; return "$INSTALL_FAILED"; }
                printf 'inudoge: failed staging copy kept in %s\n' "$name" >&2
            fi
            prepare_staging "$source" ||
                { fail 'staging content checks failed; staging/data kept'; return "$INSTALL_FAILED"; }
            stage='switch content'
            content_fingerprint "$STAGING_DIR/data" >"$INITIAL_PROOF" &&
                mv -T -- "$STAGING_DIR/data" "$DATA_DIR" ||
                { fail 'cannot move staging/data to data'; return "$INSTALL_FAILED"; } ;;
        verify)
            # Step 7 already happened in an earlier run: check the original mapping.
            stage='verify content'
            release_tool content-check "$DATA_DIR" "$repo_root/tools/card_ranges.json" ||
                { fail 'production content mapping check failed; service kept stopped'
                  return "$INSTALL_FAILED"; } ;;
    esac

    stage='production health'
    check_runtime_permissions && run_engine health production >/dev/null ||
        { fail 'production health failed'; return "$INSTALL_FAILED"; }

    stage='register commands'
    register_commands || { fail 'command registration failed'; return "$INSTALL_FAILED"; }

    # Step 9. Reinstalls keep existing content and archives.
    if [[ $mode != keep ]]; then
        stage='archive content'
        name=$("$APP_DIR/deploy/backup.sh" content) && touch -- "$READY_MARKER" ||
            { fail 'first content version failed; service kept blocked'; return "$INSTALL_FAILED"; }
        rm -f -- "$INITIAL_PROOF" || { fail 'cannot retire initial content proof'; return "$INSTALL_FAILED"; }
        printf 'inudoge: first content version %s\n' "$name" >&2
    fi

    stage='start'
    systemctl enable --now "${TIMERS[@]}" && systemctl enable inudoge.service &&
        systemctl start inudoge.service ||
        { systemctl stop inudoge.service; fail 'cannot start units'; return "$INSTALL_FAILED"; }
    stage='final health'
    final_health >/dev/null ||
        { systemctl stop inudoge.service; fail 'final health failed; service stopped'
          return "$INSTALL_FAILED"; }
    if (( fresh_db )); then
        stage='first database backup'
        name=$("$APP_DIR/deploy/backup.sh" db) ||
            { fail 'first database backup failed'; return "$INSTALL_FAILED"; }
        printf 'inudoge: first database backup %s\n' "$name" >&2
    fi
}

usage() {
    ops_error 'usage: sudo deploy/install.sh [--content SOURCE] [--discard-failed-staging]'
}

main() {
    local source='' discard=0 status
    while (( $# )); do
        case $1 in
            --content)
                (( $# >= 2 )) && source=$(realpath -e -- "$2") && [[ -d $source/cards ]] ||
                    { usage; return 2; }
                shift 2 ;;
            --discard-failed-staging) discard=1; shift ;;
            *) usage; return 2 ;;
        esac
    done
    require_root || return 1
    admin_account || { ops_error 'run with sudo from the administrator account'; return 1; }
    [[ -z $source ]] || runuser -u "$ADMIN" -- test -r "$source/cards" -a -x "$source/cards" ||
        { ops_error 'content source must be readable by the administrator'; return 2; }

    stage='check system'
    lock_assembly || { fail 'program assembly busy'; return 1; }
    check_system || return 1
    stage='accounts and directories'
    ensure_runtime_user && prepare_state_dirs && check_env_files || return 1
    stage='build and test'
    build_and_test || { fail 'build or local tests failed'; return 1; }
    stage='assemble'
    rm -rf -- "$APP_DIR.new" && assemble_release "$APP_DIR.new" ||
        { fail 'version assembly failed'; return 1; }

    with_publication_lock with_operations_lock publish install_locked "$source" "$discard"
    status=$?
    if (( status != 0 )); then
        (( status == INSTALL_FAILED )) || fail 'publication or operations lock unavailable'
        return 1
    fi
    printf 'inudoge: install complete\n' >&2
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    main "$@"
    exit $?
fi
