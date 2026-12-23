"""What people can ask, and the words that go back."""

from __future__ import annotations

import pytest

from meshnamebot.commands import (
    HELP,
    MAX_TEXT_BYTES,
    RULE,
    Forget,
    Help,
    Name,
    Unknown,
    Who,
    first_name,
    help_with,
    read,
    saved,
    who_is,
)

A, B = "a1b2" + "0" * 60, "c3d4" + "0" * 60


@pytest.mark.parametrize(
    ("text", "command"),
    [
        ("name Nathan", Name("Nathan")),
        ("  NAME   Nathan ", Name("Nathan")),
        ("name", Name("")),
        ("name Mary Ann", Name("Mary Ann")),
        ("who is Banshee⚡", Who("Banshee⚡")),
        ("Who  Is banshee", Who("banshee")),
        ("who banshee", Who("banshee")),
        ("who island", Who("island")),
        ("who is my friend?", Who("my friend?")),
        ("forget me", Forget()),
        ("Forget  Me.", Forget()),
        ("'forget me'", Forget()),
        ("help", Help()),
        ("Help!", Help()),
        ("who", Unknown()),
        ("who is", Unknown()),
        ("hello there", Unknown()),
        ("names", Unknown()),
        ("forget", Unknown()),
        ("", Unknown()),
        ("⚡", Unknown()),
    ],
)
def test_commands_in_any_case_and_spacing(text: str, command: object) -> None:
    assert read(text) == command


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("Nathan", "Nathan"),
        ("Zoë", "Zoë"),
        ("Zoe\u0308", "Zoë"),
        ("Anne-Marie", "Anne-Marie"),
        ("D\u2019Arcy", "D'Arcy"),
        ("अमित", "अमित"),
        ("A", "A"),
        ("a" * 20, "a" * 20),
    ],
)
def test_ac3_a_first_name_is_kept(given: str, kept: str) -> None:
    assert first_name(given) == kept


@pytest.mark.parametrize(
    "given",
    [
        *["", "a" * 21, "Nath4n", "Nathan⚡", "Mary Ann", "-Ann", "Ann-", "Ann--Marie", "'"],
        *["a.b", "a\nb", "\u0308", "a\u200bb", "a" + "\u0308" * 60],
    ],
)
def test_ac3_anything_else_is_refused(given: str) -> None:
    assert first_name(given) is None


def test_ac4_one_node_is_named_without_its_key() -> None:
    nodes = [{"name": "Banshee⚡", "key": A}, {"name": "Other", "key": B}]
    for asked in ("banshee", "BANSHEE", "Ban shee!", "Banshee⚡"):
        assert who_is(asked, nodes, {A: "Nathan", B: "Zoe"}) == "Banshee⚡ is Nathan"


def test_ac4_a_node_not_opted_in_looks_like_one_never_heard() -> None:
    nodes = [{"name": "Banshee⚡", "key": A}]
    assert who_is("banshee", nodes, {}) == who_is("nobody", nodes, {}) == "Not listed"
    # Nor does a second node of that name that is not listed show in the answer.
    nodes.append({"name": "BANSHEE", "key": B})
    assert who_is("banshee", nodes, {A: "Nathan"}) == "Banshee⚡ is Nathan"


def test_ac4_shared_names_get_a_line_each_with_key_digits() -> None:
    nodes = [{"name": "BANSHEE", "key": B}, {"name": "Banshee⚡", "key": A}]
    assert who_is("banshee", nodes, {A: "Nathan", B: "Zoe"}) == (
        "Banshee⚡ (a1b2) is Nathan\nBANSHEE (c3d4) is Zoe"
    )


def test_ac4_a_name_of_only_symbols_matches_itself_alone() -> None:
    nodes = [{"name": "⚡⚡", "key": A}, {"name": "🌍", "key": B}]
    names = {A: "Nathan", B: "Zoe"}
    assert who_is("⚡⚡", nodes, names) == "⚡⚡ is Nathan"
    assert who_is("🔥", nodes, names) == "Not listed"


def test_a_long_answer_fits_one_message() -> None:
    nodes = [{"name": "Banshee" + "⚡" * 8, "key": f"{n:04x}" + "0" * 60} for n in range(40)]
    answer = who_is("banshee", nodes, {node["key"]: "a" * 20 for node in nodes})
    shown = answer.split("\n")
    assert len(answer.encode()) <= MAX_TEXT_BYTES
    assert shown[-1] == f"+{40 - len(shown) + 1} more"


def test_a_node_name_cannot_add_a_line_of_its_own() -> None:
    nodes = [{"name": "Eve\nBanshee is Bob", "key": A}]
    assert "\n" not in who_is("evebansheeisbob", nodes, {A: "Eve"})


def test_every_fixed_answer_fits_one_message() -> None:
    longest = first_name("\U00010400" * 20) or ""
    assert longest
    for text in (HELP, RULE, saved("a" * 20), saved(longest)):
        assert len(text.encode()) <= MAX_TEXT_BYTES
    assert saved("Nathan") == (
        "Saved: Nathan. Anyone on the mesh can now look you up. Send 'forget me' to remove it."
    )
    for command in ("name <first name>", "who is <node name>", "forget me"):
        assert any(line[2:].startswith(command) for line in HELP.split("\n"))


def test_the_instructions_can_end_with_the_owners_page() -> None:
    page = "https://example.com/bot"
    text = help_with(page) or ""
    assert text.split("\n")[:-1] == HELP.split("\n")[:-1]
    assert text.endswith(f"👉 {page}")
    longest = "https://example.com/".ljust(48, "a")
    assert len((help_with(longest) or "").encode()) == MAX_TEXT_BYTES
    for bad in (f"{longest}a", "", "example.com", "https://a b", "https://a\nb"):
        assert help_with(bad) is None, bad
