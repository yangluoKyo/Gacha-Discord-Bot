#!/bin/bash
# Callers supply a fixed title and a sanitized summary, never command output.
source "$(dirname -- "${BASH_SOURCE[0]}")/lib/common.sh" || exit 1
require_root || exit 1

# Keep the URL out of argv, the environment, temporary files and diagnostics.
# Neither the HTTP response nor a parsing error is safe to log.
if ! python3 -I - "$@" 2>/dev/null <<'PY'
import json
import os
import re
import shlex
import stat
import subprocess
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit


def webhook():
    fd = os.open("/etc/inudoge-admin.env", os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, encoding="utf-8") as config:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_gid
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError
        entry, = shlex.split(config.read(), comments=True)
    key, _, value = entry.partition("=")
    url = urlsplit(value)
    if key != "ADMIN_WEBHOOK_URL" or url.scheme != "https" or not url.hostname:
        raise ValueError
    query = dict(parse_qsl(url.query))
    query["wait"] = "true"
    return url._replace(query=urlencode(query), fragment="").geturl()


_, title, summary = sys.argv
content = f"{title}\n{summary}"
if re.search(r"(?i)://|/webhooks/|DISCORD_TOKEN|ADMIN_WEBHOOK_URL|(?:token|secret|password|key)\s*=", content):
    sys.exit(1)
payload = json.dumps({"content": content, "allowed_mentions": {"parse": []}})
config = f"url = {json.dumps(webhook())}\ndata-binary = {json.dumps(payload)}\n"
result = subprocess.run(
    ["curl", "--disable", "--silent", "--fail", "--globoff", "--max-time", "15",
     "--header", "Content-Type: application/json", "--config", "-",
     "--write-out", "\n%{http_code}"],
    input=config.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
)
body, _, status = result.stdout.rpartition(b"\n")
if result.returncode != 0 or status != b"200":
    sys.exit(1)
message = json.loads(body)
message_id = message.get("id")
if not isinstance(message_id, str) or not re.fullmatch(r"[1-9][0-9]*", message_id):
    sys.exit(1)
PY
then
    ops_error 'notification delivery failed' 2>&1 | systemd-cat -t inudoge-notify
fi
# Notification delivery is best effort, including journal failures.
exit 0
