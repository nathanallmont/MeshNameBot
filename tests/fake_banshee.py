"""A stand-in for banshee-v's app interface; run as a program, it checks an installed bot."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

TOKEN = "t" * 43


class FakeBanshee:
    def __init__(self) -> None:
        self.token = TOKEN
        self.contacts: list[dict[str, str]] = []
        self.sent: list[dict[str, str]] = []  # What the bot sent, once accepted.
        self.answers: list[tuple[int, dict[str, Any]]] = []  # Given first, one per send.
        self.asked: list[Any] = []
        self.go = asyncio.Event()  # Cleared, a send is not answered until it is set.
        self.go.set()
        self.sending = 0
        self.connections = 0
        self.port = 0
        self.ws: web.WebSocketResponse | None = None
        self._runner: web.AppRunner | None = None

    async def start(self) -> None:
        app = web.Application()
        app.router.add_get("/v1/events", self._events)
        app.router.add_get("/v1/contacts", self._contacts)
        app.router.add_post("/v1/messages", self._messages)
        self._runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self._runner.setup()
        await web.TCPSite(self._runner, "127.0.0.1", self.port).start()
        self.port = int(self._runner.addresses[0][1])

    async def stop(self) -> None:
        if self.ws is not None:
            await self.ws.close()
        self.ws = None
        if self._runner is not None:
            await self._runner.cleanup()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _allowed(self, request: web.Request) -> None:
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            raise web.HTTPUnauthorized()

    async def _events(self, request: web.Request) -> web.StreamResponse:
        self._allowed(request)
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        async for message in ws:
            if message.type == WSMsgType.TEXT:
                asked = json.loads(message.data)
                self.asked.append(asked)
                await ws.send_json({"type": "subscribed", "topics": asked["subscribe"]})
                self.connections += 1
                self.ws = ws
        return ws

    async def _contacts(self, request: web.Request) -> web.Response:
        self._allowed(request)
        return web.json_response({"contacts": self.contacts})

    async def _messages(self, request: web.Request) -> web.Response:
        self._allowed(request)
        body = await request.json()
        self.sending += 1
        await self.go.wait()
        status, answer = self.answers.pop(0) if self.answers else (200, {"result": "sent"})
        if status == 200:
            self.sent.append(body)
        return web.json_response(answer, status=status)

    async def hear(self, sender: str, text: str, **more: Any) -> None:
        """A direct message from a node, by its key."""
        assert self.ws is not None
        event = {"type": "message", "from": sender, "name": "x", "text": text, "time": 1, "snr": 5}
        await self.ws.send_json({**event, **more})


async def check(port: int, token: str) -> None:
    """One name saved by the bot that is running as a service."""
    banshee = FakeBanshee()
    banshee.port, banshee.token = port, token
    await banshee.start()
    async with asyncio.timeout(60):
        while banshee.ws is None:
            await asyncio.sleep(0.1)
        await banshee.hear("ab" * 32, "name Nathan")
        while not banshee.sent:
            await asyncio.sleep(0.1)
    print(banshee.sent)
    await banshee.stop()


if __name__ == "__main__":
    asyncio.run(check(int(sys.argv[1]), Path(sys.argv[2]).read_text("utf-8").strip()))
