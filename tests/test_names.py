"""The names file, the count of replies and the command on the system (AC5, AC7, AC10)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from meshnamebot import cli
from meshnamebot.commands import HELP
from meshnamebot.names import Names, Replies

A, B = "a1b2" + "0" * 60, "a1c3" + "0" * 60


def test_ac7_names_survive_a_restart_and_nothing_else_is_kept(tmp_path: Path) -> None:
    Names(tmp_path).save(A, "Nathan")
    Names(tmp_path).save(A, "Nate")
    Names(tmp_path).save(B, "Zoë")
    assert Names(tmp_path).all() == {A: "Nate", B: "Zoë"}
    file = tmp_path / "names.json"
    assert json.loads(file.read_text("utf-8")) == {"names": {A: "Nate", B: "Zoë"}}
    if os.name == "posix":
        assert file.stat().st_mode & 0o777 == 0o600


def test_ac5_a_removed_name_leaves_the_file(tmp_path: Path) -> None:
    names = Names(tmp_path)
    names.save(A, "Nathan")
    assert names.remove(A)
    assert not names.remove(A)
    assert "Nathan" not in (tmp_path / "names.json").read_text("utf-8")
    assert [file.name for file in tmp_path.iterdir() if "json" in file.name] == ["names.json"]


@pytest.mark.parametrize(
    "damage", [b"{", b"[]", b'{"names": []}', b'{"names": {"a": 5}}', b"\xff\xfe", b""]
)
def test_a_damaged_file_is_kept_aside(
    tmp_path: Path, damage: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "names.json").write_bytes(damage)
    names = Names(tmp_path)
    assert names.all() == {}
    names.save(A, "Nathan")
    assert Names(tmp_path).all() == {A: "Nathan"}
    aside = list(tmp_path.glob("names.json.damaged-*"))
    assert [file.read_bytes() for file in aside] == [damage]
    assert "damaged" in caplog.text


def test_a_file_that_cannot_be_read_is_not_taken_for_damaged(tmp_path: Path) -> None:
    (tmp_path / "names.json").mkdir()
    with pytest.raises(OSError):
        Names(tmp_path).all()
    assert (tmp_path / "names.json").is_dir()


def test_the_bot_and_the_command_never_lose_each_others_change(tmp_path: Path) -> None:
    keys = [f"{n:064x}" for n in range(40)]

    def add(some: list[str]) -> None:
        names = Names(tmp_path)
        for key in some:
            names.save(key, "Nathan")

    threads = [threading.Thread(target=add, args=(keys[n::4],)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert set(Names(tmp_path).all()) == set(keys)


def test_replies_are_counted_for_an_hour(tmp_path: Path) -> None:
    now = [10_000.0]
    replies = Replies(tmp_path, wall=lambda: now[0])
    replies.start()
    replies.note()
    now[0] += 1800
    replies.note()
    assert Replies(tmp_path, wall=lambda: now[0]).last_hour() == 2
    now[0] += 1801
    assert replies.last_hour() == 1
    assert json.loads((tmp_path / "replies.json").read_text("utf-8")) == [10_000.0, 11_800.0]


def command(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *words: str) -> int:
    monkeypatch.setenv("MESHNAMEBOT_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("MESHNAMEBOT_RUN", str(tmp_path / "run"))
    monkeypatch.setattr(sys, "argv", ["meshnamebot", *words])
    return cli.main()


def test_ac10_the_command_lists_and_removes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("data", "run"):
        (tmp_path / name).mkdir()
    names, replies = Names(tmp_path / "data"), Replies(tmp_path / "run")
    names.save(A, "Nathan")
    names.save(B, "Zoe")
    assert command(monkeypatch, tmp_path, "list") == 0
    shown = capsys.readouterr().out
    assert "a1b200000000  Nathan" in shown and "2 names" in shown and "not running" in shown
    replies.start()
    replies.note()
    command(monkeypatch, tmp_path, "list")
    assert "1 reply sent in the last hour" in capsys.readouterr().out
    assert command(monkeypatch, tmp_path, "remove", "a1") == 1  # Both begin with it.
    assert command(monkeypatch, tmp_path, "remove", "ffff") == 1
    assert set(names.all()) == {A, B}
    assert command(monkeypatch, tmp_path, "remove", "A1B2") == 0
    assert names.all() == {B: "Zoe"}


def test_the_command_says_what_is_wrong(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command(monkeypatch, tmp_path, "list") == 1
    assert str(tmp_path / "data") in capsys.readouterr().err
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.delenv("MESHNAMEBOT_TOKEN_FILE", raising=False)
    (tmp_path / "data").mkdir()
    (tmp_path / "run").mkdir()
    assert command(monkeypatch, tmp_path, "run") == 1
    assert "token" in capsys.readouterr().err


def test_the_list_shows_any_alphabet_on_a_plain_terminal(tmp_path: Path) -> None:
    Names(tmp_path).save(A, "अमित")
    source = str(Path(cli.__file__).parent.parent)
    shown = subprocess.run(
        [sys.executable, "-c", "from meshnamebot.cli import main; main()", "list"],
        env={
            **os.environ,
            "PYTHONPATH": source,
            "PYTHONIOENCODING": "latin-1",
            "MESHNAMEBOT_DATA": str(tmp_path),
            "MESHNAMEBOT_RUN": str(tmp_path),
        },
        capture_output=True,
        timeout=30,
    )
    assert "अमित" in shown.stdout.decode("utf-8"), shown.stderr


def test_the_page_setting_reaches_the_instructions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MESHNAMEBOT_PAGE", raising=False)
    assert cli._help() == HELP
    monkeypatch.setenv("MESHNAMEBOT_PAGE", " https://example.com/bot ")
    assert cli._help().endswith("👉 https://example.com/bot")
    monkeypatch.setenv("MESHNAMEBOT_PAGE", "not a page")
    assert cli._help() == HELP
