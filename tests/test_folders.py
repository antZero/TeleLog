import asyncio
from types import SimpleNamespace

from telethon import types
from textual.widgets import Input, Static

from telelog.cli import TeleLog
from telelog.folders import build_folders


def test_rules():
    names = {i: str(i) for i in range(1, 7)}
    dialogs = [
        SimpleNamespace(
            id=i,
            is_group=False,
            is_channel=True,
            archived=i == 5,
            unread_count=int(i != 6),
            dialog=SimpleNamespace(
                unread_mark=False, notify_settings=types.PeerNotifySettings()
            ),
        )
        for i in names
    ]
    rule = types.DialogFilter(
        2,
        types.TextWithEntities("Новости", []),
        [types.InputPeerUser(4, 0)],
        [types.InputPeerUser(5, 0)],
        [types.InputPeerUser(2, 0)],
        broadcasts=True,
        exclude_read=True,
        exclude_archived=True,
    )
    shared = types.DialogFilterChatlist(
        3, types.TextWithEntities("Общие", []), [], [types.InputPeerUser(2, 0)]
    )
    assert build_folders(
        [types.DialogFilterDefault(), rule, shared], dialogs, names, 1
    ) == [
        ("Все", ["1", "2", "3", "4", "6"]),
        ("Новости", ["4", "1", "3"]),
        ("Общие", ["2"]),
        ("Архив", ["5"]),
    ]


def test_navigation():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)
            field.value = ":folders"
            await pilot.press("enter")
            assert "Работа" in app.query_one("#messages", Static).content.plain
            field.value = ":folder 1"
            await pilot.press("enter")
            text = app.query_one("#messages", Static).content.plain
            assert "coffee" in text and "alex" not in text
            await pilot.press("f4")
            assert app.current == "coffee"
            await pilot.press("f6", "f4")
            assert app.current == "alex"
            await pilot.press("f5")
            assert app.folder == 1

    asyncio.run(session())


def test_keyboard_search():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)
            field.value = "черновик"
            await pilot.press("f1", "down", "enter")
            assert app.current == "alex" and not field.value
            await pilot.press("f1", "f1")
            field.value = "раБ"
            await pilot.press("enter")
            assert app.folder == 1 and app.listing == "chats"
            await pilot.press("z", "enter")
            assert app.listing and not app.matches
            field.value = "ACK"
            await pilot.press("enter")
            assert app.current == "backend" and field.value == "черновик"
            await pilot.press("f1", "c", "escape")
            assert not app.listing and field.value == "черновик"
            assert len(app.chats["backend"]) == 6

    asyncio.run(session())


def test_long_list():
    from textual.containers import VerticalScroll

    async def session():
        app = TeleLog()
        app.folders.extend((f"Папка {i}", []) for i in range(50))
        async with app.run_test(size=(55, 12)) as pilot:
            await pilot.press("f1", "f1", "up")
            await pilot.pause()
            view = app.query_one(VerticalScroll)
            assert view.scroll_y > 0
            assert (
                view.scroll_y
                <= app.selection + 1
                < view.scroll_y + view.scrollable_content_region.height
            )
            await pilot.press("pageup")
            assert app.selection < len(app.folders) - 1

    asyncio.run(session())


def test_input_survives_clicks_and_folder_exit():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)
            await pilot.press("f6")
            await pilot.click("#messages")
            await pilot.press("c")
            assert field.value == "c" and app.matches == ["backend", "coffee"]
            await pilot.press("escape")
            assert not app.listing and not field.value
            await pilot.click("#history", offset=(1, 12))
            await pilot.press("f1", "f1", "enter", "tab", "a")
            assert app.focused is field and field.value == "a"
            field.value = ":folder 0"
            await pilot.press("enter", "escape", "x")
            assert app.folder == 0 and not app.listing and field.value == "x"

    asyncio.run(session())


def test_left_arrow_with_empty_input():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)
            await pilot.press("a", "b", "left")
            assert field.cursor_position == 1 and not app.listing
            field.value = ""
            await pilot.press("left")
            assert app.listing == "chats"
            await pilot.press("left")
            assert app.listing == "folders"
            await pilot.press("a", "left")
            assert field.cursor_position == 0 and app.listing == "folders"

    asyncio.run(session())
