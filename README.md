# MeshNameBot

People on a [MeshCore](https://meshcore.co.uk) mesh know each other by node names such as "Banshee⚡". This bot lets anyone who wants to put their first name to their node, and lets others look it up. It is an app for [banshee-v](https://github.com/nathanallmont/banshee-v), which gives it its own node and airtime share on the radio.

Made by [Nathan](https://github.com/nathanallmont).

## Using it

Send the bot's node a direct message:

| Message | Answer |
| --- | --- |
| `name Nathan` | Saves the name for your node; anyone can then look it up |
| `who is Banshee` | "Banshee⚡ is Nathan", or "Not listed". Letter case, emoji, symbols and spaces in the node name do not matter |
| `forget me` | Removes your name at once |
| `help`, or anything else | How to use it: the three commands, one to a line |

- A first name is 1 to 20 letters, with hyphens and apostrophes allowed inside it.
- Each sender gets at most one reply every 10 seconds; other messages in that time are ignored, except `forget me`, which is always done.
- After 3 messages in an hour that are no command, only commands are answered, so two bots cannot talk to each other for ever.
- Names are not checked: someone could give a false one.

The bot keeps first names by node key, and nothing else: no messages, and no record of who asked about whom. For the owner's count of replies it keeps the times they were sent in the last hour, not to whom.

## Install

On the computer that runs banshee-v (Python 3.11 or newer, systemd):

1. On banshee-v's admin screen choose **Add role**, kind **App**, and a node name, such as `MeshNameBot`.
2. Download the bot and install it:

```sh
git clone https://github.com/nathanallmont/MeshNameBot
cd MeshNameBot
sudo bash deploy/install.sh
```

If banshee-v has more than one app, add this one's name to the command; the installer lists them. The bot's service and command are called `name-bot`. The port and the token come from banshee-v's settings. To update, run `git pull` and the install command again; run it too after changing the app's port. After **New token** on the admin screen the bot picks the new one up by itself within about half a minute.

## For the owner

| Command | What it does |
| --- | --- |
| `sudo name-bot list` | The names held, and the replies sent in the last hour |
| `sudo name-bot remove <key>` | Removes one name, by the start of its key as `list` shows it |
| `journalctl -u name-bot` | The log. It never holds names, keys or messages |

To remove the bot, remove the app on the admin screen, then:

```sh
sudo systemctl disable --now name-bot
sudo rm -r /opt/name-bot /var/lib/name-bot /usr/local/bin/name-bot /etc/systemd/system/name-bot.service /etc/systemd/system/name-bot.service.d
sudo systemctl daemon-reload
sudo userdel name-bot
```

## Working on it

```sh
python -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements-dev.lock
bash scripts/check.sh
```

## Licence

[MIT](LICENSE), copyright 2026 Nathan (nathanallmont).
