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
    from telelog.colors import Scheme
    from telelog.preferences import Preferences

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
            assert app.compact and Preferences.load().theme == Scheme.classic
            await pilot.press("f1", "f1")
            field.value = ":theme mono"
            await pilot.press("enter")
            assert app.listing == "folders" and Preferences.load().theme == Scheme.mono
            assert bar.styles.background.hex == "#000000"
            assert app.palette.accent == app.palette.info

    asyncio.run(session())


def test_arrow_navigation_full_posts():
    from datetime import datetime

    from telelog.cli import History
    from telelog.model import Message

    async def session():
        app = TeleLog(Mode.minimal)
        rows = [
            Message(datetime.now(), "ira", "\n".join([f"post {i}"] * 20))
            for i in range(3)
        ]
        app.chats["backend"] = rows
        async with app.run_test(size=(100, 17)) as pilot:
            field = app.query_one(Input)
            field.value = "Черновик"
            view = app.query_one(History)
            await pilot.press("up")
            assert app.post == rows[1] and view.scroll_y == 20
            await pilot.press("pagedown")
            await pilot.pause(0.3)
            assert view.scroll_y > 20
            await pilot.press("up")
            assert app.post == rows[0] and view.scroll_y == 0
            await pilot.press("down", "down")
            assert app.post == rows[2] and view.scroll_y == 40
            await pilot.press("down")
            assert view.scroll_y == view.max_scroll_y
            assert field.value == "Черновик"

    asyncio.run(session())


def test_reader():
    from datetime import datetime

    from telelog.cli import History
    from telelog.model import Message

    async def session():
        app = TeleLog()
        rows = app.chats["backend"]
        body = "[red]Заголовок\n\n" + "Абзац\n" * 25 + "Финал"
        rows.append(Message(datetime.now(), "ira", body))
        async with app.run_test(size=(76, 12)) as pilot:
            await pilot.press("f7")
            view = app.query_one(History)
            y = view.scroll_y
            content = app.query_one("#messages", Static)
            await pilot.press("enter")
            assert (
                app.expanded and app.reading is None and body in content.content.plain
            )
            await pilot.press("enter")
            assert not app.expanded and app.reading is None
            await pilot.press("f9")
            assert content.content.plain == body and view.scroll_y == 0
            await pilot.press("pagedown")
            await pilot.pause(0.3)
            assert view.scroll_y > 0
            await pilot.press("up")
            assert content.content.plain == rows[-2].body and view.scroll_y == 0
            await pilot.press("down")
            assert content.content.plain == body
            selected = rows[-1]
            rows.append(Message(datetime.now(), "me", "new"))
            await pilot.press("escape")
            assert app.post == selected and app.compact and view.scroll_y == y
            await pilot.press("x", "enter")
            assert rows[-1].body == "x" and app.reading is None

    asyncio.run(session())


def test_left_from_reader_returns_to_feed():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            await pilot.press("up", "f9", "a", "left")
            assert app.reading is not None
            assert app.query_one(Input).cursor_position == 0
            await pilot.press("delete", "left")
            assert app.reading is None and not app.listing
            assert app.current == "backend" and app.post == app.chats["backend"][-2]
            await pilot.press("left")
            assert app.listing == "chats"

    asyncio.run(session())
