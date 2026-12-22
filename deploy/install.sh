#!/usr/bin/env bash
# Installs or updates name-bot with systemd; run as root from a checkout of the repo:
#   sudo bash deploy/install.sh [the app's name in banshee-v, if it is not "name-bot"]
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
app="${1:-name-bot}"
settings=/etc/banshee-v/banshee-v.toml
[ -f "$settings" ] || { echo "banshee-v is not installed here ($settings is missing)" >&2; exit 1; }
# The port and the token's file, from banshee-v's own settings.
found=$(python3 - "$settings" "$app" <<'PY'
import pathlib, sys, tomllib
settings, app = pathlib.Path(sys.argv[1]), sys.argv[2]
for role in tomllib.loads(settings.read_text("utf-8"))["roles"]:
    if role["name"] == app and role["kind"] == "app":
        print(role["port"], settings.parent / role["token_file"])
PY
)
[ -n "$found" ] || { echo "banshee-v has no app called $app: add one on its admin screen first (Add role, kind App)" >&2; exit 1; }
port="${found%% *}"; token="${found#* }"
id name-bot >/dev/null 2>&1 || useradd --system --user-group --no-create-home --home /var/lib/name-bot --shell /usr/sbin/nologin name-bot
install -d -m 0755 /opt/name-bot
python3 -m venv /opt/name-bot/venv
/opt/name-bot/venv/bin/pip install --quiet --require-hashes --no-deps -r "$repo/requirements.lock"
/opt/name-bot/venv/bin/pip install --quiet --no-deps --force-reinstall "$repo"
ln -sf /opt/name-bot/venv/bin/name-bot /usr/local/bin/name-bot
install -m 0644 "$repo/deploy/name-bot.service" /etc/systemd/system/name-bot.service
install -d -m 0755 /etc/systemd/system/name-bot.service.d
cat > /etc/systemd/system/name-bot.service.d/banshee-v.conf <<CONF
# Written by name-bot's deploy/install.sh from banshee-v's settings.
[Service]
Environment=NAME_BOT_URL=http://127.0.0.1:$port
LoadCredential=token:$token
CONF
systemctl daemon-reload
systemctl enable --quiet name-bot
systemctl restart name-bot
echo "name-bot is running as the app $app on port $port"
