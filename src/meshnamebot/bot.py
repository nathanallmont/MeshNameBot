"""The bot: direct messages in from banshee-v, one reply at a time back out."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import deque
from collections.abc import Callable
from typing import Any

import aiohttp

from meshnamebot import commands
from meshnamebot.commands import Command, Forget, Name, Unknown, Who
from meshnamebot.names import Names, Replies

log = logging.getLogger(__name__)

EVERY_S = 10.0  # One reply to a sender in this time (AC9).
MAX_WAITING = 50  # Replies waiting for airtime; more are dropped.
MAX_GUESSES = 3  # Replies an hour to a sender whose messages are no command: it may be a bot too.
GUESSES_S = 3600.0
RETRY_S = 1.0  # The first wait before connecting again; it doubles up to RETRY_MOST_S.
RETRY_MOST_S = 60.0
LEAST_WAIT_S = 1.0
BUSY_WAIT_S = 5.0
CHECK_S = 0.2  # How often a reply held for EVERY_S is looked at.
ASK_LIMIT = aiohttp.ClientTimeout(total=90)  # A send is answered once it is on the air.

Reply = str | Who  # Who is answered from the names as they are when the reply goes out.


class TurnedAwayError(Exception):
    """banshee-v is there but will not have this bot; trying again would not help."""


def _refusal(status: int) -> str | None:
    if status in (401, 403):
        return "banshee-v refused the token"
    if status in (404, 410):
        return "this banshee-v does not serve version 1 of the app interface"
    return None


class Bot:
    def __init__(
        self,
        url: str,
        token: str,
        names: Names,
        replies: Replies,
        clock: Callable[[], float] = time.monotonic,
        help_text: str = commands.HELP,
    ) -> None:
        self._url = url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}
        self._names = names
        self._replies = replies
        self._clock = clock
        self._help = help_text
        self._waiting: dict[str, Reply] = {}  # By sender, oldest first.
        self._replied: dict[str, float] = {}
        self._asked: dict[str, Command] = {}  # The last command, to spot repeats.
        self._guesses: dict[str, deque[float]] = {}
        self._wake = asyncio.Event()

    @property
    def idle(self) -> bool:
        """True when no reply is waiting."""
        return not self._waiting

    async def run(self) -> None:
        """Until cancelled; TurnedAwayError if banshee-v will not have it."""
        async with aiohttp.ClientSession(headers=self._headers, timeout=ASK_LIMIT) as http:
            tasks = [
                asyncio.create_task(self._listen(http)),
                asyncio.create_task(self._reply(http)),
            ]
            try:
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in tasks:
                    if task.done():
                        task.result()
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    # What comes in.

    async def _listen(self, http: aiohttp.ClientSession) -> None:
        wait, told = RETRY_S, False
        while True:
            began = time.monotonic()
            try:
                async with http.ws_connect(f"{self._url}/v1/events", heartbeat=30) as events:
                    await events.send_json({"subscribe": ["messages"]})
                    async for event in events:
                        if event.type != aiohttp.WSMsgType.TEXT:
                            continue
                        if self._take(event.data):
                            log.info("connected to banshee-v")
                            told = False
            except aiohttp.WSServerHandshakeError as err:
                if why := _refusal(err.status):
                    raise TurnedAwayError(why) from None
            except (aiohttp.ClientError, OSError, TimeoutError):
                pass
            if not told:
                log.warning("no connection to banshee-v; trying until there is one")
                told = True
            if time.monotonic() - began > RETRY_MOST_S:
                wait = RETRY_S
            await asyncio.sleep(wait)
            wait = min(wait * 2, RETRY_MOST_S)

    def _take(self, data: str) -> bool:
        """True for banshee-v's answer to the subscription."""
        try:
            event = json.loads(data)
        except ValueError:
            return False
        if not isinstance(event, dict):
            return False
        sender, text = event.get("from"), event.get("text")
        if event.get("type") == "message" and isinstance(sender, str) and isinstance(text, str):
            self._heard(sender, text)
            self._wake.set()
        return event.get("type") == "subscribed"

    def _heard(self, sender: str, text: str) -> None:
        """A message within EVERY_S of a reply is held until it is due; the newest one counts."""
        command = commands.read(text)
        if isinstance(command, Forget):  # Always done and answered, whatever the limit (AC5).
            self._asked[sender] = command
            self._waiting[sender] = self._forget(sender)
            return
        waiting = sender in self._waiting
        if (waiting or self._due_in(sender) > 0) and command == self._asked.get(sender):
            return  # Sent again: one answer will do.
        if not waiting and len(self._waiting) >= MAX_WAITING:
            return
        if isinstance(command, Unknown) and (waiting or not self._may_guess(sender)):
            return
        self._asked = {
            who: last
            for who, last in self._asked.items()
            if who in self._waiting or who in self._replied
        }
        self._asked[sender] = command
        if isinstance(command, Name):
            self._waiting[sender] = self._save(sender, command.given)
        elif isinstance(command, Who):
            self._waiting[sender] = command
        else:
            self._waiting[sender] = self._help

    def _save(self, sender: str, given: str) -> str:
        name = commands.first_name(given)
        if name is None:
            return commands.RULE
        try:
            self._names.save(sender, name)
        except OSError as err:
            log.error("a name could not be saved: %s", err.strerror or type(err).__name__)
            return commands.TROUBLE
        return commands.saved(name)

    def _forget(self, sender: str) -> str:
        try:
            self._names.remove(sender)
        except OSError as err:
            log.error("a name could not be removed: %s", err.strerror or type(err).__name__)
            return commands.TROUBLE
        return commands.REMOVED

    def _due_in(self, sender: str) -> float:
        now = self._clock()
        self._replied = {who: at for who, at in self._replied.items() if now - at < EVERY_S}
        return self._replied[sender] + EVERY_S - now if sender in self._replied else 0.0

    def _may_guess(self, sender: str) -> bool:
        now = self._clock()
        self._guesses = {w: t for w, t in self._guesses.items() if now - t[-1] < GUESSES_S}
        times = self._guesses.setdefault(sender, deque(maxlen=MAX_GUESSES))
        if len(times) == MAX_GUESSES and now - times[0] < GUESSES_S:
            return False
        times.append(now)
        return True

    # What goes out.

    async def _reply(self, http: aiohttp.ClientSession) -> None:
        while True:
            sender = next((who for who in self._waiting if self._due_in(who) <= 0), None)
            if sender is None:
                if not self._waiting:
                    self._wake.clear()
                    await self._wake.wait()
                else:
                    await asyncio.sleep(CHECK_S)
                continue
            reply = self._waiting[sender]
            try:
                wait = await self._send(http, sender, reply)
            except (aiohttp.ClientError, OSError, TimeoutError, ValueError):
                wait = BUSY_WAIT_S
            if wait is None:
                if self._waiting[sender] is reply:
                    del self._waiting[sender]
            else:
                await asyncio.sleep(wait)

    async def _send(self, http: aiohttp.ClientSession, sender: str, reply: Reply) -> float | None:
        """None when done with, or the seconds to wait before trying again."""
        text = reply if isinstance(reply, str) else await self._look_up(http, reply)
        body = {"to": sender, "text": text}
        async with http.post(f"{self._url}/v1/messages", json=body) as answer:
            if answer.status == 200:
                self._replied[sender] = self._clock()
                self._count()
                return None
            if answer.status in (401, 403, 410):
                raise TurnedAwayError(_refusal(answer.status))
            if answer.status in (429, 500, 503):
                wait = (await answer.json()).get("wait_s") if answer.status != 500 else None
                return max(LEAST_WAIT_S, float(wait)) if wait else BUSY_WAIT_S
            # Not the reason banshee-v gives: it is about a person's message.
            log.warning("a reply could not be sent (%d) and was dropped", answer.status)
            return None

    async def _look_up(self, http: aiohttp.ClientSession, who: Who) -> str:
        async with http.get(f"{self._url}/v1/contacts") as answer:
            answer.raise_for_status()
            nodes: list[dict[str, Any]] = (await answer.json())["contacts"]
        return commands.who_is(who.node, nodes, self._names.all())

    def _count(self) -> None:
        try:
            self._replies.note()
        except (OSError, ValueError):
            log.warning("a reply could not be counted")
