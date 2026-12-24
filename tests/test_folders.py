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
    )[1:] == [("Новости", ["4", "1", "3", "5"]), ("Общие", ["2"])]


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
