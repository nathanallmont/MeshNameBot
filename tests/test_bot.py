"""The bot against a stand-in for banshee-v (AC1, AC2, AC5, AC6, AC8, AC9)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

from fake_banshee import TOKEN, FakeBanshee
from meshnamebot import bot as bot_module
from meshnamebot.bot import Bot, TurnedAwayError
from meshnamebot.commands import HELP, RULE, saved
from meshnamebot.names import Names, Replies

A, B, C = "a1" * 32, "b2" * 32, "c3" * 32


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.banshee = FakeBanshee()
        self.names = Names(tmp_path)
        self.replies = Replies(tmp_path)
        self.now = 1000.0
        self.bot: Bot = None  # type: ignore[assignment]

    async def say(self, sender: str, text: str) -> str:
        """Send one message and return the bot's reply to it."""
        before = len(self.banshee.sent)
        self.now += 60
        await self.banshee.hear(sender, text)
        await until(lambda: len(self.banshee.sent) > before)
        await until(lambda: self.bot.idle)
        assert self.banshee.sent[-1]["to"] == sender
        return self.banshee.sent[-1]["text"]

    async def quiet(self) -> None:
        await asyncio.sleep(0.1)


async def until(true: Callable[[], Any], tries: int = 200) -> None:
    for _ in range(tries):
        if true():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("it did not happen")


def run(tmp_path: Path, body: Callable[[World], Awaitable[None]]) -> None:
    async def main() -> None:
        w = World(tmp_path)
        await w.banshee.start()
        w.replies.start()
        w.bot = Bot(w.banshee.url, TOKEN, w.names, w.replies, clock=lambda: w.now)
        task = asyncio.create_task(w.bot.run())
        await until(lambda: w.banshee.ws)
        await body(w)
        assert not task.done(), task
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await w.banshee.stop()

    asyncio.run(main())


@pytest.fixture(autouse=True)
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bot_module, "RETRY_S", 0.02)
    monkeypatch.setattr(bot_module, "LEAST_WAIT_S", 0.02)
    monkeypatch.setattr(bot_module, "BUSY_WAIT_S", 0.05)
    monkeypatch.setattr(bot_module, "CHECK_S", 0.01)


def test_the_commands_end_to_end(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        w.banshee.contacts = [{"name": "Banshee⚡", "key": A}, {"name": "Zed", "key": B}]
        assert await w.say(B, "who is banshee") == "Not listed"
        assert await w.say(A, "name Nathan") == saved("Nathan")
        assert await w.say(B, "WHO IS BANSHEE") == "Banshee⚡ is Nathan"
        assert await w.say(A, "name Nate") == saved("Nate")
        assert await w.say(B, "who banshee") == "Banshee⚡ is Nate"
        assert await w.say(A, "name N8") == RULE
        assert w.names.all() == {A: "Nate"}
        assert await w.say(A, "forget me") == "Removed"
        assert w.names.all() == {}
        assert await w.say(C, "forget me") == "Removed"
        assert await w.say(B, "who is banshee") == "Not listed"
        assert await w.say(C, "help") == await w.say(C, "good morning") == HELP
        assert w.replies.last_hour() == 11

    run(tmp_path, body)


def test_help_is_the_text_the_bot_was_given(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        w.bot._help = "Mine"
        assert await w.say(A, "help") == await w.say(A, "good morning") == "Mine"

    run(tmp_path, body)


def test_ac8_only_direct_messages_are_asked_for_and_answered(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        assert w.banshee.asked == [{"subscribe": ["messages"]}]
        assert w.banshee.ws is not None
        await w.banshee.hear(A, "help", type="channel")
        for odd in ("[]", "nonsense", '{"type": "message"}', '{"type": "message", "from": 5}'):
            await w.banshee.ws.send_str(odd)
        await w.quiet()
        assert w.banshee.sent == []
        assert await w.say(A, "help") == HELP

    run(tmp_path, body)


def test_ac9_a_burst_gets_one_reply(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        for _ in range(20):
            await w.banshee.hear(A, "help")
        await until(lambda: w.banshee.sent)
        await w.banshee.hear(B, "help")  # Somebody else is not held up.
        await until(lambda: len(w.banshee.sent) == 2)
        await w.quiet()
        assert [reply["to"] for reply in w.banshee.sent] == [A, B]
        w.now += 9.9
        await w.banshee.hear(A, "help")
        await w.quiet()
        assert len(w.banshee.sent) == 2 and w.bot.idle  # The same again: one answer will do.
        w.now += 0.2
        await w.banshee.hear(A, "help")
        await until(lambda: len(w.banshee.sent) == 3)

    run(tmp_path, body)


def test_ac9_a_quick_next_message_is_held_and_answered(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        w.names.save(A, "Nathan")
        assert await w.say(A, "forget me") == "Removed"
        sent = len(w.banshee.sent)
        w.now += 8
        await w.banshee.hear(A, "name Nathan")
        await until(lambda: w.names.all() == {A: "Nathan"})
        await w.quiet()
        assert len(w.banshee.sent) == sent
        w.now += 2.1
        await until(lambda: len(w.banshee.sent) == sent + 1)
        assert w.banshee.sent[-1] == {"to": A, "text": saved("Nathan")}

    run(tmp_path, body)


def test_ac9_the_newest_held_message_counts(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        await w.say(A, "help")
        sent = len(w.banshee.sent)
        for text in ("who is one", "name Nathan", "thanks"):
            await w.banshee.hear(A, text)
        await until(lambda: w.names.all() == {A: "Nathan"})
        await w.quiet()
        w.now += 10
        await until(lambda: w.bot.idle)
        assert [reply["text"] for reply in w.banshee.sent[sent:]] == [saved("Nathan")]

    run(tmp_path, body)


def test_ac5_forget_me_is_never_lost_to_the_limit(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        await w.say(A, "name Nathan")
        await w.banshee.hear(A, "forget me")  # Within the 10 seconds.
        await until(lambda: w.names.all() == {})
        await w.quiet()
        assert len(w.banshee.sent) == 1
        w.now += 10  # Its reply is not dropped either, only held until it is due.
        await until(lambda: len(w.banshee.sent) == 2)
        assert w.banshee.sent[-1]["text"] == "Removed"

    run(tmp_path, body)


def test_ac9_replies_wait_for_airtime(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        refused = {"result": "refused", "reason": "over_budget", "wait_s": 0.05}
        w.banshee.answers = [(429, refused), (429, {**refused, "wait_s": None}), (503, refused)]
        assert await w.say(A, "help") == HELP
        assert len(w.banshee.sent) == 1 and w.banshee.answers == []

    run(tmp_path, body)


def test_a_reply_that_waited_never_gives_a_name_since_forgotten(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        w.banshee.contacts = [{"name": "Banshee⚡", "key": A}]
        w.names.save(A, "Nathan")
        w.banshee.answers = [(429, {"wait_s": 0.3})]
        await w.banshee.hear(B, "who is banshee")
        await until(lambda: not w.banshee.answers)
        await w.banshee.hear(A, "forget me")
        await until(lambda: len(w.banshee.sent) == 2)
        assert w.banshee.sent[0] == {"to": B, "text": "Not listed"}

    run(tmp_path, body)


def test_forget_me_while_a_reply_is_on_its_way_is_answered_too(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        w.banshee.go.clear()
        await w.banshee.hear(A, "name Nathan")
        await until(lambda: w.banshee.sending)
        await w.banshee.hear(A, "forget me")
        await until(lambda: w.names.all() == {})
        w.banshee.go.set()
        await until(lambda: w.replies.last_hour() == 1)
        w.now += 10
        await until(lambda: len(w.banshee.sent) == 2)
        assert w.banshee.sent[-1]["text"] == "Removed"

    run(tmp_path, body)


def test_saved_is_not_said_after_forget_me(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        w.banshee.answers = [(429, {"wait_s": 0.3})]
        await w.banshee.hear(A, "name Nathan")
        await until(lambda: not w.banshee.answers)
        await w.banshee.hear(A, "forget me")
        await until(lambda: w.banshee.sent)
        await w.quiet()
        assert [reply["text"] for reply in w.banshee.sent] == ["Removed"]
        assert w.names.all() == {}

    run(tmp_path, body)


@pytest.mark.parametrize("status", [400, 404, 409, 413])
def test_a_reply_that_can_never_go_does_not_hold_up_the_rest(tmp_path: Path, status: int) -> None:
    async def body(w: World) -> None:
        w.banshee.answers = [(status, {"error": "no such contact"})]
        await w.banshee.hear(A, "help")
        assert await w.say(B, "help") == HELP
        assert w.replies.last_hour() == 1

    run(tmp_path, body)


def test_two_bots_do_not_talk_for_ever(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        for _ in range(3):
            assert await w.say(A, "Sorry, I did not understand") == HELP
        w.now += 60
        await w.banshee.hear(A, "Sorry, I did not understand")
        await w.quiet()
        assert len(w.banshee.sent) == 3
        assert await w.say(A, "help") == HELP  # Asked for by name, it always comes.
        w.now += 3600
        assert await w.say(A, "Sorry, I did not understand") == HELP

    run(tmp_path, body)


def test_a_name_that_cannot_be_written_is_not_called_saved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def body(w: World) -> None:
        def full(*_: Any) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(w.names, "save", full)
        monkeypatch.setattr(w.names, "remove", full)
        assert "try again" in await w.say(A, "name Nathan")
        assert "try again" in await w.say(A, "forget me")

    run(tmp_path, body)


def test_ac1_it_reconnects_when_banshee_v_restarts(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        assert await w.say(A, "help") == HELP
        await w.banshee.stop()
        await w.quiet()
        await w.banshee.start()
        await until(lambda: w.banshee.connections == 2)
        assert await w.say(A, "help") == HELP

    run(tmp_path, body)


def test_a_reply_in_hand_is_sent_after_a_restart(tmp_path: Path) -> None:
    async def body(w: World) -> None:
        w.banshee.answers = [(429, {"wait_s": 0.2})]
        await w.banshee.hear(A, "help")
        await until(lambda: not w.banshee.answers)
        await w.banshee.stop()
        await asyncio.sleep(0.3)
        await w.banshee.start()
        await until(lambda: w.banshee.sent)

    run(tmp_path, body)


def test_a_wrong_token_stops_it_with_the_reason(tmp_path: Path) -> None:
    async def main() -> None:
        banshee = FakeBanshee()
        await banshee.start()
        bot = Bot(banshee.url, "wrong", Names(tmp_path), Replies(tmp_path))
        with pytest.raises(TurnedAwayError, match="token"):
            await asyncio.wait_for(bot.run(), 5)
        await banshee.stop()

    asyncio.run(main())


def test_no_name_key_or_message_reaches_the_log(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    async def body(w: World) -> None:
        w.banshee.contacts = [{"name": "Pelican", "key": A}]
        await w.say(A, "name Nathan")
        assert await w.say(B, "who is pelican") == "Pelican is Nathan"
        w.banshee.answers = [(404, {"error": "no such contact"})]
        await w.banshee.hear(C, "secret")
        await w.quiet()

    with caplog.at_level(logging.DEBUG, logger="meshnamebot"):
        run(tmp_path, body)
    assert "connected" in caplog.text
    for private in ("Nathan", "elican", "secret", A[:8], B[:8], C[:8], TOKEN):
        assert private not in caplog.text
