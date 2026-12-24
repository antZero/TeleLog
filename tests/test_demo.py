import asyncio
import json

from textual.widgets import Input, Static

from telelog.cli import Mode, TeleLog


def test_session():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)
            field.value = "Черновик"
            await pilot.press("f3")
            assert app.style_mode == Mode.minimal
            assert field.value == "Черновик"
            await pilot.press("f4")
            assert field.value == ""
            field.value = "[red]Привет!"
            await pilot.press("enter")
            assert app.chats["alex"][-1].body == "[red]Привет!"
            field.value = ":mode json"
            await pilot.press("enter")
            output = app.query_one("#messages", Static).content.plain
            assert json.loads(output.splitlines()[-1])["message"] == "[red]Привет!"
            field.value = ":use backend"
            await pilot.press("enter")
            assert field.value == "Черновик"
            assert len(app.chats["backend"]) == 6
            field.value = ":mode wrong"
            await pilot.press("enter")
            assert app.style_mode == Mode.json
            await pilot.press("f2", "f3", "f3", "pageup", "pagedown")
            assert app.style_mode == Mode.spring
            field.value = ":q"
            await pilot.press("enter")

    asyncio.run(session())


def test_compact_posts():
    from datetime import datetime

    from telelog.model import Message

    async def session():
        app = TeleLog(Mode.minimal)
        body = "Заголовок\n  \n\n" + "Кириллица и 🐍 " * 40 + "\nКонец поста"
        app.chats["backend"].extend(
            [
                Message(datetime.now(), "ira", body),
                Message(datetime.now(), "max", "Финал"),
            ]
        )
        async with app.run_test(size=(48, 16)) as pilot:
            field = app.query_one(Input)
            field.value = "Черновик"
            messages = app.query_one("#messages", Static)
            await pilot.press("f7", "up")
            assert (
                "…" in messages.content.plain
                and "Конец поста" not in messages.content.plain
            )
            assert "Заголовок\nКириллица" in messages.content.plain
            assert "…\n\n" in messages.content.plain
            await pilot.press("f8")
            assert body in messages.content.plain
            await pilot.resize_terminal(36, 14)
            await pilot.press("f8")
            assert "Конец поста" not in messages.content.plain
            await pilot.press("down", "f7")
            assert body in messages.content.plain
            assert field.value == "Черновик"

    asyncio.run(session())


def test_theme_switch(tmp_path, monkeypatch):
    from telelog.colors import Scheme, load_scheme

    monkeypatch.setenv("HOME", str(tmp_path))

    async def session():
        app = TeleLog()
        async with app.run_test(size=(205, 17)) as pilot:
            field = app.query_one(Input)
            bar = app.query_one("#bar")
            assert bar.styles.background.hex == "#000000"
            await pilot.press("f7")
            field.value = ":theme classic"
            await pilot.press("enter")
            assert bar.styles.background.hex == "#193347"
            assert app.compact and load_scheme() == Scheme.classic
            await pilot.press("f1", "f1")
            field.value = ":theme mono"
            await pilot.press("enter")
            assert app.listing == "folders" and load_scheme() == Scheme.mono
            assert bar.styles.background.hex == "#000000"
            assert app.palette.accent == app.palette.info

    asyncio.run(session())
