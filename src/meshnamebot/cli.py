"""meshnamebot run (the service); meshnamebot list and meshnamebot remove KEY, for the owner."""

from __future__ import annotations

import argparse
import asyncio
import io
import logging
import os
import sys
from pathlib import Path

from meshnamebot.bot import Bot, TurnedAwayError
from meshnamebot.commands import HELP, help_with
from meshnamebot.names import Names, Replies

DATA = "/var/lib/meshnamebot"
RUN = "/run/meshnamebot"
URL = "http://127.0.0.1:5010"


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # A name can be in any alphabet.
    parser = argparse.ArgumentParser(prog="meshnamebot")
    does = parser.add_subparsers(dest="does", required=True)
    does.add_parser("run", help="run the bot (the service does this)")
    does.add_parser("list", help="the names held, and the replies sent in the last hour")
    removing = does.add_parser("remove", help="remove one name")
    removing.add_argument("key", help="the node's key, or as much of its start as list shows")
    args = parser.parse_args()
    data = Path(os.environ.get("MESHNAMEBOT_DATA", DATA))
    try:
        _be_owner_of(data)
        names = Names(data)
        replies = Replies(Path(os.environ.get("MESHNAMEBOT_RUN", RUN)))
        if args.does == "run":
            return _run(names, replies)
        if args.does == "list":
            return _list(names, replies)
        return _remove(names, args.key.lower())
    except OSError as err:
        hint = " (use sudo)" if isinstance(err, PermissionError) else ""
        what = f"{err.strerror}: {err.filename}" if err.filename else str(err)
        print(f"meshnamebot: {what}{hint}", file=sys.stderr)
        return 1


def _be_owner_of(folder: Path) -> None:
    """Under sudo, act as the bot's own user, so the files stay its own."""
    owner = folder.stat()
    if sys.platform != "win32" and os.geteuid() == 0 and owner.st_uid != 0:
        os.setgroups([])
        os.setgid(owner.st_gid)
        os.setuid(owner.st_uid)


def _token() -> str:
    given = os.environ.get("CREDENTIALS_DIRECTORY")  # From systemd's LoadCredential.
    file = Path(given) / "token" if given else os.environ.get("MESHNAMEBOT_TOKEN_FILE")
    if not file:
        raise FileNotFoundError("no token: set MESHNAMEBOT_TOKEN_FILE to the file that holds it")
    return Path(file).read_text("utf-8").strip()


def _help() -> str:
    """The instructions, with a link to the owner's own page about the bot if one is set."""
    page = os.environ.get("MESHNAMEBOT_PAGE", "").strip()
    text = help_with(page) if page else HELP
    if text is None:
        logging.warning("MESHNAMEBOT_PAGE is not a web address short enough to send; left out")
    return text or HELP


def _run(names: Names, replies: Replies) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = _token()
    replies.start()
    bot = Bot(os.environ.get("MESHNAMEBOT_URL", URL), token, names, replies, help_text=_help())
    try:
        asyncio.run(bot.run())
    except TurnedAwayError as err:
        print(f"meshnamebot: {err}", file=sys.stderr)
    except KeyboardInterrupt:
        return 0
    return 1


def _list(names: Names, replies: Replies) -> int:
    held = names.all()
    for key, name in sorted(held.items(), key=lambda entry: entry[1].casefold()):
        print(f"{key[:12]}  {name}")
    sent = replies.last_hour()
    print(f"{_many(len(held), 'name')} held")
    print(
        "the bot is not running"
        if sent is None
        else f"{_many(sent, 'reply', 'replies')} sent in the last hour"
    )
    return 0


def _remove(names: Names, start: str) -> int:
    found = [key for key in names.all() if start and key.startswith(start)]
    if len(found) != 1:
        why = "more than one key starts with that" if found else "no such key"
        print(f"meshnamebot: {why}; nothing was removed", file=sys.stderr)
        return 1
    names.remove(found[0])
    print("removed")
    return 0


def _many(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"
