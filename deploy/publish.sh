#!/bin/bash
# Content publication (C§6.6-6.7). Run with sudo from the administrator's working copy:
#   sudo deploy/publish.sh [--set-aside-leftover]
# One session holds the publication lock from step 1 until success, cancel or
# the end of failure handling. After step 1 the script waits: prepare staging/data
# in another terminal (steps 2-3, including tools/build_cards_json.py), then type
# "publish" to run steps 4-8 or "cancel" to stop and keep the candidate.
# --set-aside-leftover is the administrator's confirmation that a leftover
# staging/data and data.base from an earlier session were inspected; both are
# moved, never deleted, into staging/leftover-<UTC timestamp>/.
# Each "A && B || handler" runs its handler when any step fails (SC2015).
# shellcheck disable=SC2015
repo_root=$(CDPATH='' cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd) || exit 1
source "$repo_root/deploy/lib/lock.sh" || exit 1
source "$repo_root/deploy/lib/engine.sh" || exit 1

# Shared with inudoge.service ConditionPathExists (TASK-0612).
READY_MARKER=$STATE_DIR/content-ready
CANDIDATE=$STAGING_DIR/data
BASELINE=$STAGING_DIR/data.base
FAILED_DIR=$STAGING_DIR/data.failed
PREV_DIR=$STATE_DIR/data.prev
PUBLISH_FAILED=3
PUBLISH_CANCELLED=4
stage=start
# Switch progress for withdrawal: 0 nothing moved, 1 data is data.prev,
# 2 the candidate is data. committed=1 once the commit point is reached.
moved=0
committed=0
stopping=0
was_active=0
had_marker=0

# publish_tool baseline FILE | compare PRODUCTION_DATA CANDIDATE_DATA
publish_tool() {
    python3 -I - "$@" <<'PY'
import json
import os
import re
import stat
import sys
from pathlib import Path, PurePosixPath

SERIES = re.compile(r"[a-z0-9_-]{1,32}")
CARD_ID = re.compile(r"[1-9][0-9]*")
FINGERPRINT = re.compile(r"[0-9a-f]{64}\n")


class Invalid(ValueError):
    pass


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


def baseline(path):
    """data.base holds one content fingerprint: 64 lowercase hex digits (C§6.7)."""
    if not stat.S_ISREG(os.lstat(path).st_mode):
        raise Invalid("data.base")
    text = Path(path).read_bytes().decode("ascii")
    if not FINGERPRINT.fullmatch(text):
        raise Invalid("data.base")
    return text.strip()


def side(data):
    """Issued series record, manifests and every card identity of one data/ (S§7.3).

    No first-install exception: a missing or invalid record always fails (C§6.6).
    """
    cards = Path(data, "cards")
    if not stat.S_ISDIR(os.lstat(cards).st_mode):
        raise Invalid("cards/")
    issued = load(cards / "issued_series.json")
    series = issued.get("series") if isinstance(issued, dict) else None
    if (not isinstance(issued, dict) or issued.keys() != {"series"}
            or not isinstance(series, list)
            or not all(isinstance(name, str) and SERIES.fullmatch(name) for name in series)
            or series != sorted(set(series), key=str.encode)):
        raise Invalid("issued_series.json")
    found = set()
    for entry in cards.iterdir():
        if entry.name == "issued_series.json":
            continue
        if not stat.S_ISDIR(os.lstat(entry).st_mode):
            raise Invalid(f"cards/{entry.name}")
        found.add(entry.name)
    if set(series) != found:
        names = ", ".join(sorted(set(series) ^ found, key=str.encode))
        raise Invalid(f"issued series record does not match manifests: {names}")
    identities = {}
    for name in sorted(found, key=str.encode):
        try:
            manifest = load(cards / name / "cards.json")
        except (OSError, ValueError, RecursionError) as error:
            raise Invalid(f"{name}/cards.json: {type(error).__name__}") from None
        entries = manifest.get("cards") if isinstance(manifest, dict) else None
        if not isinstance(entries, list) or manifest.get("series") != name:
            raise Invalid(f"{name}/cards.json")
        for card in entries:
            card = card if isinstance(card, dict) else {}
            card_id, image, rarity = card.get("id"), card.get("image_path"), card.get("rarity")
            if not isinstance(card_id, str) or not CARD_ID.fullmatch(card_id):
                raise Invalid(f"{name}/cards.json: card id")
            path = PurePosixPath(image) if isinstance(image, str) else None
            if (path is None or not image or path.is_absolute() or ".." in path.parts
                    or not isinstance(rarity, str)):
                raise Invalid(f"{name}/{card_id}")
            if card_id in identities:
                raise Invalid(f"duplicate id {card_id}: {identities[card_id][0]}/{card_id}, {name}/{card_id}")
            identities[card_id] = (name, image, rarity)
    return set(series), identities


def read(data, label):
    try:
        return side(data)
    except Invalid as error:
        raise Invalid(f"{label}: {error}") from None
    except (OSError, ValueError, TypeError, RecursionError) as error:
        raise Invalid(f"{label}: {type(error).__name__}") from None


def compare(production, candidate):
    """C§6.6: every original series and id keeps series, image_path and rarity."""
    old_series, old = read(production, "production")
    new_series, new = read(candidate, "candidate")
    problems = [f"series removed: {name}"
                for name in sorted(old_series - new_series, key=str.encode)]
    for card_id in sorted(old, key=int):
        series = old[card_id][0]
        if new.get(card_id) != old[card_id]:
            problems.append(f"card changed or removed: {series}/{card_id}")
            continue
        try:
            present = stat.S_ISREG(os.lstat(Path(candidate, "cards", series,
                                                 old[card_id][1])).st_mode)
        except OSError:
            present = False
        if not present:
            problems.append(f"image missing: {series}/{card_id}")
    if problems:
        raise Invalid("; ".join(problems))


try:
    command, *args = sys.argv[1:]
    if command == "baseline":
        print(baseline(*args))
    elif command == "compare":
        compare(*args)
    else:
        raise Invalid(command)
except (ValueError, OSError, TypeError, RecursionError) as error:
    message = str(error) if isinstance(error, Invalid) else type(error).__name__
    sys.exit(f"publish: {message}")
PY
}

# Notify with the stage and a fixed summary only (C§7.2), never command output.
fail() {
    ops_error "publish failed at $stage: $1" || :
    "$APP_DIR/deploy/notify.sh" 'inudoge publish failed' "stage: $stage; $1" || :
    return 1
}

service_state() {
    if systemctl is-active --quiet inudoge.service; then echo active; else echo stopped; fi
}

same_file_system() {
    [[ -d $DATA_DIR && ! -L $DATA_DIR && -d $STAGING_DIR && ! -L $STAGING_DIR &&
       $(stat -c %d -- "$STAGING_DIR") == "$(stat -c %d -- "$DATA_DIR")" ]]
}

# A new session never overwrites an earlier candidate or baseline.
check_leftover() {
    local set_aside=$1 dest
    if [[ -e $CANDIDATE || -L $CANDIDATE || -e $BASELINE || -L $BASELINE ]]; then
        (( set_aside )) || {
            fail 'leftover staging/data or data.base; inspect it, then use --set-aside-leftover'
            return 1
        }
        dest=$STAGING_DIR/leftover-$(date -u +%Y%m%dT%H%M%SZ)
        [[ ! -e $dest && ! -L $dest ]] && mkdir -m 0755 -- "$dest" ||
            { fail 'cannot create the leftover directory'; return 1; }
        { [[ ! -e $CANDIDATE && ! -L $CANDIDATE ]] || mv -T -- "$CANDIDATE" "$dest/data"; } &&
            { [[ ! -e $BASELINE && ! -L $BASELINE ]] || mv -T -- "$BASELINE" "$dest/data.base"; } ||
            { fail 'cannot set the leftover copy aside'; return 1; }
        printf 'inudoge: leftover copy kept in %s\n' "$dest" >&2
    elif (( set_aside )); then
        fail 'no leftover staging/data or data.base to set aside'
        return 1
    fi
}

write_baseline() {
    printf '%s\n' "$1" >"$BASELINE.tmp" && chmod 0644 -- "$BASELINE.tmp" &&
        mv -T -- "$BASELINE.tmp" "$BASELINE"
}

# Step 1 under both locks: a complete copy and the fingerprint of production.
prepare_locked() {
    local base
    stage='copy'
    require_publication_lock && require_operations_lock ||
        { fail 'lock lost'; return "$PUBLISH_FAILED"; }
    same_file_system ||
        { fail 'staging and data must be directories on one file system'; return "$PUBLISH_FAILED"; }
    if cp -a -- "$DATA_DIR" "$CANDIDATE" && base=$(content_fingerprint "$DATA_DIR") &&
        write_baseline "$base"; then
        return 0
    fi
    # Only this step's own copy, created after check_leftover found none.
    rm -rf -- "$CANDIDATE"
    rm -f -- "$BASELINE" "$BASELINE.tmp"
    fail 'cannot copy production content or compute its fingerprint'
    return "$PUBLISH_FAILED"
}

# The state is unclear or past the point of a safe withdrawal: stay stopped,
# keep the scene and every directory as it is (C§6.7 failure and interruption).
hold() {
    systemctl stop inudoge.service
    rm -f -- "$READY_MARKER"
    fail "$1; moved $moved, committed $committed; scene kept, service $(service_state)"
}

# Keep an earlier failure scene instead of nesting this one into it.
set_aside_failed() {
    local dest
    [[ -e $FAILED_DIR || -L $FAILED_DIR ]] || return 0
    dest=$FAILED_DIR-$(date -u +%Y%m%dT%H%M%SZ)
    [[ ! -e $dest && ! -L $dest ]] && mv -T -- "$FAILED_DIR" "$dest"
}

archive_names() {
    find "$BACKUP_DIR/content" -maxdepth 1 -name 'inudoge-content-*' -printf '%f\n' |
        LC_ALL=C sort
}

# A new checksum may already have been published when a child is interrupted.
# Never withdraw a committed version or rely on a failed listing.
no_new_commit() {
    local before=$1 after changes name scene
    after=$(archive_names) || return 1
    changes=$(LC_ALL=C comm -13 <(printf '%s\n' "$before") <(printf '%s\n' "$after")) || return 1
    while IFS= read -r name; do
        [[ -n $name ]] || continue
        [[ $name != *.sha256 && $name =~ ^inudoge-content-[0-9]{8}T[0-9]{6}Z\.tar\.gz$ ]] ||
            return 1
    done <<<"$changes"
    [[ -n $changes ]] || return 0
    scene=$(mktemp -d "$BACKUP_DIR/uncommitted-XXXXXXXX") || return 1
    while IFS= read -r name; do
        mv -T -- "$BACKUP_DIR/content/$name" "$scene/$name" || return 1
    done <<<"$changes"
}

# Before the commit point: confirm the stop, undo the moves that actually
# happened, check the restored content and only then reopen.
withdraw() {
    local reason=$1 result
    fail "$reason" || :
    systemctl stop inudoge.service
    if systemctl is-active --quiet inudoge.service; then
        hold 'service did not stop; nothing withdrawn'
        return
    fi
    stage='withdraw'
    if (( moved == 2 )); then
        set_aside_failed && mv -T -- "$DATA_DIR" "$FAILED_DIR" && moved=1 ||
            { hold 'cannot move the failed content to staging/data.failed'; return; }
    fi
    if (( moved == 1 )); then
        mv -T -- "$PREV_DIR" "$DATA_DIR" && moved=0 ||
            { hold 'cannot move data.prev back'; return; }
    fi
    if check_runtime_permissions && run_engine health production >/dev/null; then
        result='previous content restored'
        if (( had_marker )); then
            touch -- "$READY_MARKER" || result='previous content restored; start still blocked'
        fi
        if (( had_marker && was_active )); then
            systemctl start inudoge.service && final_health >/dev/null || {
                systemctl stop inudoge.service
                rm -f -- "$READY_MARKER"
                result='previous content restored; start or final health failed'
            }
        fi
    else
        rm -f -- "$READY_MARKER"
        result='health failed on the restored content; service kept stopped'
    fi
    ops_error "withdrawn: $result" || :
    "$APP_DIR/deploy/notify.sh" 'inudoge content withdrawn' \
        "result: $result; service: $(service_state)" || :
}

# After the commit point: stop, keep the new content and its verified archive.
after_commit_failure() {
    systemctl stop inudoge.service
    rm -f -- "$READY_MARKER"
    fail "$1; committed content kept, service $(service_state)"
}

# A signal can arrive between mv and the shell assignment. Reconcile the
# actual directories only while we know the archive command has not begun.
switch_interrupted() {
    trap '' INT TERM HUP
    if (( ! stopping )); then
        fail 'interrupted before the service was stopped; nothing changed'
    elif [[ $stage == switch || $stage == 'production health' ]] &&
         require_publication_lock && require_operations_lock &&
         [[ ! -e $READY_MARKER && ! -L $DATA_DIR && ! -L $PREV_DIR && ! -L $CANDIDATE ]]; then
        if [[ -d $PREV_DIR && ! -e $DATA_DIR && -d $CANDIDATE ]]; then
            moved=1
            withdraw 'interrupted after moving previous content'
        elif [[ -d $PREV_DIR && -d $DATA_DIR && ! -e $CANDIDATE ]]; then
            moved=2
            withdraw 'interrupted before archive'
        elif [[ -d $DATA_DIR && -d $CANDIDATE && ! -e $PREV_DIR ]]; then
            moved=0
            withdraw 'interrupted before moving content'
        else
            hold 'interrupted with uncertain directory state'
        fi
    else
        hold "interrupted at $stage"
    fi
    exit "$PUBLISH_FAILED"
}

# Steps 4-8 hold the operations lock again inside the publication lock.
switch_locked() {
    local base current before name archive_interrupted=0
    trap switch_interrupted INT TERM HUP

    # Step 4. Only an unchanged production since step 1 may be replaced.
    stage='baseline'
    require_publication_lock && require_operations_lock ||
        { fail 'lock lost; switching refused'; return "$PUBLISH_FAILED"; }
    [[ -d $CANDIDATE && ! -L $CANDIDATE ]] ||
        { fail 'staging/data missing; redo from step 1'; return "$PUBLISH_FAILED"; }
    base=$(publish_tool baseline "$BASELINE") ||
        { fail 'data.base missing or invalid; redo from step 1'; return "$PUBLISH_FAILED"; }
    current=$(content_fingerprint "$DATA_DIR") ||
        { fail 'cannot compute the production fingerprint'; return "$PUBLISH_FAILED"; }
    [[ $current == "$base" ]] ||
        { fail 'production content changed since step 1; redo from step 1'; return "$PUBLISH_FAILED"; }
    stage='identity'
    publish_tool compare "$DATA_DIR" "$CANDIDATE" ||
        { fail 'published card identities differ; see the report'; return "$PUBLISH_FAILED"; }
    stage='staging health'
    same_file_system && check_runtime_permissions "$CANDIDATE" &&
        run_engine health staging >/dev/null ||
        { fail 'staging permissions or health failed'; return "$PUBLISH_FAILED"; }

    # Step 5. Block a start first (C§8.3), then stop and switch with two renames.
    stage='stop'
    require_publication_lock && require_operations_lock ||
        { fail 'lock lost; switching refused'; return "$PUBLISH_FAILED"; }
    systemctl is-active --quiet inudoge.service && was_active=1
    [[ -e $READY_MARKER ]] && had_marker=1
    stopping=1
    rm -f -- "$READY_MARKER" ||
        { fail 'cannot block service start; nothing changed'; return "$PUBLISH_FAILED"; }
    systemctl stop inudoge.service && ! systemctl is-active --quiet inudoge.service ||
        { withdraw 'cannot stop service'; return "$PUBLISH_FAILED"; }
    stage='switch'
    rm -rf -- "$PREV_DIR" ||
        { withdraw 'cannot remove the old data.prev'; return "$PUBLISH_FAILED"; }
    mv -T -- "$DATA_DIR" "$PREV_DIR" ||
        { withdraw 'cannot move data to data.prev'; return "$PUBLISH_FAILED"; }
    moved=1
    mv -T -- "$CANDIDATE" "$DATA_DIR" ||
        { withdraw 'cannot move staging/data to data'; return "$PUBLISH_FAILED"; }
    moved=2

    # Step 6. Stay stopped: production health, then the verified content version.
    stage='production health'
    check_runtime_permissions && run_engine health production >/dev/null ||
        { withdraw 'production health failed'; return "$PUBLISH_FAILED"; }
    # Wait for the child to settle before deciding whether it published a pair.
    trap 'archive_interrupted=1' INT TERM HUP
    stage='archive content'
    before=$(archive_names) ||
        { withdraw 'cannot list content versions'; return "$PUBLISH_FAILED"; }
    (( ! archive_interrupted )) ||
        { withdraw 'interrupted before archive'; return "$PUBLISH_FAILED"; }
    if ! name=$("$APP_DIR/deploy/backup.sh" content); then
        no_new_commit "$before" ||
            { hold 'content commit uncertain; preserve archive'; return "$PUBLISH_FAILED"; }
        withdraw 'content archive failed'
        return "$PUBLISH_FAILED"
    fi
    committed=1
    trap switch_interrupted INT TERM HUP
    (( ! archive_interrupted )) ||
        { hold 'interrupted after content commit'; return "$PUBLISH_FAILED"; }
    # The baseline belongs to the candidate that is now production.
    rm -f -- "$BASELINE"

    # Step 7. Open only after the commit point.
    stage='start'
    touch -- "$READY_MARKER" && systemctl start inudoge.service ||
        { after_commit_failure 'cannot start service'; return "$PUBLISH_FAILED"; }
    stage='final health'
    final_health >/dev/null ||
        { after_commit_failure 'final health failed'; return "$PUBLISH_FAILED"; }

    # Step 8. Retention of verified versions is done by backup.sh content.
    printf 'inudoge: published content version %s\n' "$name" >&2
}

# The whole session runs inside with_publication_lock (fd 8).
publish_session() {
    local set_aside=$1 answer='' status
    trap ':' INT TERM HUP
    stage='leftover'
    check_leftover "$set_aside" || return "$PUBLISH_FAILED"

    with_operations_lock publish prepare_locked
    status=$?
    if (( status != 0 )); then
        (( status == PUBLISH_FAILED )) || fail 'operations lock unavailable or copy interrupted'
        return "$PUBLISH_FAILED"
    fi

    # Steps 2-3 hold only the publication lock, so backups keep running.
    printf 'inudoge: candidate ready in %s\n' "$CANDIDATE" >&2
    printf 'inudoge: edit it, run tools/build_cards_json.py for each changed series,\n' >&2
    printf 'inudoge: then type "publish" to switch or "cancel" to stop.\n' >&2
    trap 'exit "$PUBLISH_CANCELLED"' INT TERM HUP
    while IFS= read -r answer; do
        [[ $answer == publish || $answer == cancel ]] && break
        printf 'inudoge: type "publish" or "cancel"\n' >&2
    done
    trap ':' INT TERM HUP
    if [[ $answer != publish ]]; then
        return "$PUBLISH_CANCELLED"
    fi

    with_operations_lock publish switch_locked
    status=$?
    if (( status != 0 )); then
        (( status == PUBLISH_FAILED )) || fail 'operations lock unavailable; nothing switched'
        return "$PUBLISH_FAILED"
    fi
}

usage() {
    ops_error 'usage: sudo deploy/publish.sh [--set-aside-leftover]'
}

main() {
    local set_aside=0 status
    case $# in
        0) ;;
        1) [[ $1 == --set-aside-leftover ]] && set_aside=1 || { usage; return 2; } ;;
        *) usage; return 2 ;;
    esac
    require_root || return 1
    trap ':' INT TERM HUP

    stage='publication lock'
    with_publication_lock publish_session "$set_aside"
    status=$?
    case $status in
        0) printf 'inudoge: publish complete\n' >&2 ;;
        "$PUBLISH_CANCELLED")
            ops_error 'publish cancelled; staging/data and data.base kept' || :
            return 1 ;;
        "$PUBLISH_FAILED") return 1 ;;
        *) fail 'publication lock held by another session; candidate untouched'
           return 1 ;;
    esac
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    main "$@"
    exit $?
fi
