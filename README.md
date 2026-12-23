# 👋 MeshNameBot

**You've been chatting to "👻 Ghost" for three weeks. Who on earth is Ghost?**

Ask the bot:

> 🧑 `who is ghost`
>
> 🤖 Ghost 👻 is Nathan

Mystery solved. No internet, no accounts, no app. Just a tiny robot on your [MeshCore](https://meshcore.co.uk) mesh that's good with names. 📡

Made by [Nathan](https://github.com/nathanallmont). Yes, that one.

## 💬 Say hello

Got a MeshCore node? Any MeshCore node? You're in. Send the bot a direct message:

| Send | And it will |
| --- | --- |
| 📝 `name Sam` | Remember you as Sam |
| 🔍 `who is ghost` | Unmask Ghost. Don't worry about capitals, spaces or emoji |
| ❌ `forget me` | Forget you ever met |
| 🤷 literally anything else | Remind you how this works |

## 🤐 It can keep a secret

- **It only knows you if you tell it.** Everyone else is "Not listed", whether it has heard their node or not.
- **It remembers first names, not conversations.** No messages, and no record of who asked about whom.
- **`forget me` means it.** Gone, straight away.

## 🧐 House rules

- First names only: 1 to 20 letters, with hyphens and apostrophes inside if you're an Anne-Marie or a D'Arcy.
- One reply every 10 seconds each. The airwaves are for sharing. `forget me` never has to queue.
- Send it 3 bits of nonsense in an hour and it stops explaining itself. Real commands still work.
- It takes your word for it. If someone says they're Batman, they're Batman. 🦇

## 🚀 Get your own

Talking to a bot takes nothing special. Running your own does: you'll need **banshee-v**.

### 🎩 What's banshee-v?

One LoRa radio normally means one MeshCore node. [banshee-v](https://github.com/nathanallmont/banshee-v) makes one radio act as several at once: your companion, a room server, a repeater and bots like this one, all sharing it politely so nobody hogs the airwaves. It runs on a small Linux system with a LoRa board plugged in, and you manage it from a web page. It's free, open source, and also by Nathan.

👉 **[Get banshee-v](https://github.com/nathanallmont/banshee-v#install-and-update)** · [How apps like this one plug in](https://github.com/nathanallmont/banshee-v/blob/main/APP-INTERFACE.md)

Use its latest code from the main branch: apps are newer than its last numbered release.

### 🤖 Then add the bot

On the same system, with Python 3.11 or newer:

1. On banshee-v's admin screen choose **Add role**, kind **App**, and give it a node name.
2. Then:

```sh
git clone https://github.com/nathanallmont/MeshNameBot
cd MeshNameBot
sudo bash deploy/install.sh
```

That's it. It finds its own port and token. If you have more than one app, it asks which one it is.

To update, or after changing the app's port, run `git pull` and the install command again. If you make a new token, it picks it up by itself within about half a minute.

### 🔗 Got a page about your bot?

Its instructions can end with a link to it, in place of Batman. Run `sudo systemctl edit meshnamebot`, add this and restart the bot:

```ini
[Service]
Environment=MESHNAMEBOT_PAGE=https://example.com/bot
```

A message only holds so much, so keep the address to 48 characters.

## 🔧 Running it

| Command | What it does |
| --- | --- |
| `sudo meshnamebot list` | The names held, and the replies sent in the last hour |
| `sudo meshnamebot remove <key>` | Removes one name, by the start of its key as `list` shows it |
| `journalctl -u meshnamebot` | The log. It never holds names, keys or messages |

To remove the bot, remove the app on the admin screen, then:

```sh
sudo systemctl disable --now meshnamebot
sudo rm -r /opt/meshnamebot /var/lib/meshnamebot /usr/local/bin/meshnamebot /etc/systemd/system/meshnamebot.service /etc/systemd/system/meshnamebot.service.d
sudo systemctl daemon-reload
sudo userdel meshnamebot
```

## 🛠️ Hacking on it

```sh
python -m venv .venv
.venv/bin/pip install --require-hashes --no-deps -r requirements-dev.lock
bash scripts/check.sh
```

## Licence

[MIT](LICENSE), copyright 2026 Nathan (nathanallmont).
