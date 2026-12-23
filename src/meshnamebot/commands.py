"""What people can ask by direct message, and the words that go back."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

MAX_TEXT_BYTES = 160  # MeshCore's limit on a message.
MAX_LETTERS = 20

_SEND = (
    "👋 I match MeshCore devices to names. Send:\n"
    "📝 name <first name>\n"
    "🔍 who is <node name>\n"
    "❌ forget me\n"
)
HELP = f"{_SEND}🤷 Say you're Batman and I'll believe you"
RULE = (
    f"Not saved. A first name is 1 to {MAX_LETTERS} letters, "
    "with hyphens and apostrophes allowed inside it."
)
REMOVED = "Removed"
NOT_LISTED = "Not listed"
TROUBLE = "That did not work. Please try again later."


def help_with(page: str) -> str | None:
    """The instructions ending in a link to a page about the bot; None if it would not fit."""
    text = f"{_SEND}👉 {page}"
    good = page.startswith(("https://", "http://")) and page.isprintable() and " " not in page
    return text if good and len(text.encode()) <= MAX_TEXT_BYTES else None


@dataclass(frozen=True)
class Name:
    given: str


@dataclass(frozen=True)
class Who:
    node: str


@dataclass(frozen=True)
class Forget:
    pass


@dataclass(frozen=True)
class Help:
    pass


@dataclass(frozen=True)
class Unknown:
    pass


Command = Name | Who | Forget | Help | Unknown


def read(text: str) -> Command:
    """The command in a message, in any letter case and spacing."""
    words = " ".join(text.split())
    plain = " ".join(re.sub(r"\W", " ", words.casefold()).split())
    if plain == "forget me":
        return Forget()
    if plain == "help":
        return Help()
    first, _, rest = words.partition(" ")
    if first.casefold() == "name":
        return Name(rest)
    if first.casefold() == "who":
        second, _, after = rest.partition(" ")
        node = after if second.casefold() == "is" else rest
        if node:
            return Who(node)
    return Unknown()


def saved(name: str) -> str:
    return f"Saved: {name}. Anyone on the mesh can now look you up. Send 'forget me' to remove it."


MAX_NAME_BYTES = MAX_TEXT_BYTES - len(saved("").encode())  # So that the reply to it fits.


def first_name(given: str) -> str | None:
    """The name as it is kept, or None if the rule refuses it."""
    name = re.sub("[\u2018\u2019\u02bc]", "'", unicodedata.normalize("NFC", given))
    letters = 0
    for part in re.split("[-']", name):
        # Marks are the vowel signs of scripts such as Hindi's, and only follow a letter.
        kinds = [unicodedata.category(character)[0] for character in part]
        if not kinds or kinds[0] != "L" or set(kinds) - {"L", "M"}:
            return None
        letters += kinds.count("L")
    return name if letters <= MAX_LETTERS and len(name.encode()) <= MAX_NAME_BYTES else None


def _alike(node: str) -> str:
    """A node name without letter case, emoji, symbols and spaces, unless it is only those."""
    folded = unicodedata.normalize("NFKC", node).casefold()
    return "".join(c for c in folded if unicodedata.category(c)[0] in "LMN") or folded.strip()


def _shown(node: str) -> str:
    """Anyone can name a node anything: no line breaks or hidden characters from it."""
    return "".join(c for c in node if c.isprintable())


def who_is(node: str, nodes: Iterable[Mapping[str, str]], names: Mapping[str, str]) -> str:
    """The answer to who is: opted-in nodes advertising that name, and nothing of any other."""
    asked = _alike(node)
    found = sorted(
        (other["key"], _shown(other["name"]))
        for other in nodes
        if other["key"] in names and _alike(other["name"]) == asked
    )
    if not found:
        return NOT_LISTED
    if len(found) == 1:
        key, name = found[0]
        return f"{name} is {names[key]}"
    lines = [f"{name} ({key[:4]}) is {names[key]}" for key, name in found]
    shown = len(lines)
    while True:
        more = [f"+{len(lines) - shown} more"] if shown < len(lines) else []
        answer = "\n".join([*lines[:shown], *more])
        if len(answer.encode()) <= MAX_TEXT_BYTES:
            return answer
        shown -= 1
