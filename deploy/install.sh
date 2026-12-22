#!/usr/bin/env bash
# Installs or updates MeshNameBot with systemd; run as root from a checkout of the repo:
#   sudo bash deploy/install.sh [the app's name in banshee-v, if it has more than one app]
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
settings=/etc/banshee-v/banshee-v.toml
[ -f "$settings" ] || { echo "banshee-v is not installed here ($settings is missing)" >&2; exit 1; }
# The app's name, port and token file, from banshee-v's own settings.
found=$(python3 - "$settings" "${1:-}" <<'PY'
import pathlib, sys, tomllib
settings, wanted = pathlib.Path(sys.argv[1]), sys.argv[2]
roles = tomllib.loads(settings.read_text("utf-8"))["roles"]
apps = {role["name"]: role for role in roles if role["kind"] == "app"}
if not apps:
    sys.exit("banshee-v has no app: add one on its admin screen first (Add role, kind App)")
if wanted not in apps and (wanted or len(apps) > 1):
    sys.exit(f"which app? Add its name to the command, one of: {', '.join(apps)}")
app = apps[wanted or next(iter(apps))]
print(app["name"], app["port"], settings.parent / app["token_file"])
PY
)
read -r app port token <<<"$found"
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
echo "MeshNameBot is running as the app $app on port $port"
