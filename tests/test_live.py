import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from textual.widgets import Input

from telelog.cli import TeleLog
from telelog.telegram import Telegram


def raw(number):
    return SimpleNamespace(
        id=number, out=True, raw_text=f"msg {number}", date=datetime.now(UTC)
    )


async def dialogs(limit):
    yield SimpleNamespace(id=12, input_entity="peer", name="Тест", unread_count=2)


async def messages(peer, limit, offset_id):
    yield raw(1 if offset_id else 2)


def test_live_offline():
    async def session():
        client = Mock(
            get_me=AsyncMock(return_value=SimpleNamespace(id=11)),
            iter_dialogs=dialogs,
            iter_messages=messages,
            send_message=AsyncMock(return_value=raw(3)),
        )
        client.side_effect = AsyncMock(return_value=SimpleNamespace(filters=[]))
        remote = Telegram(client)
        await remote.dialogs()
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot:
            field = app.query_one(Input)

            async def submit(value):
                field.value = value
                await pilot.press("enter")
                await pilot.pause()

            await submit(":ls")
            await submit(":use 1")
            assert app.current == "1 · Тест"
            await submit(":more")
            await submit("msg 3")
            client.send_message.assert_awaited_once_with(
                "peer", "msg 3", parse_mode=None, link_preview=False
            )
            handle = client.add_event_handler.call_args.args[0]
            for i in (3, 4):
                await handle(SimpleNamespace(chat_id=12, message=raw(i)))
            assert [m.id for m in app.chats[app.current]] == [1, 2, 3, 4]
            client.send_message.side_effect = OSError()
            await submit("draft")
            assert field.value == "draft"
        client.remove_event_handler.assert_called_once()

    asyncio.run(session())


def test_start_screens(tmp_path, monkeypatch):
    from telelog.startup import Start, load_start

    monkeypatch.setenv("HOME", str(tmp_path))
    assert load_start() == Start.folders

    async def session():
        remote = Telegram(Mock())
        remote.folders = [("Все", ["saved"])]
        remote.history = AsyncMock(return_value=[])
        app = TeleLog(remote=remote, start=load_start())
        async with app.run_test() as pilot:
            assert app.listing == "folders" and app.current is None
            await pilot.press("enter", "escape", "f2")
            assert app.listing == "folders"
            field = app.query_one(Input)
            field.value = ":start chats"
            await pilot.press("enter")
            assert load_start() == Start.chats
            remote.history.assert_not_awaited()
            await pilot.press("enter", "enter")
            assert app.current == "saved"
            remote.history.assert_awaited_once_with("saved", 0)
        for screen in (Start.chats, Start.saved):
            app = TeleLog(remote=remote, start=screen)
            async with app.run_test():
                assert app.listing == ("chats" if screen == Start.chats else False)

    asyncio.run(session())


def test_preferences_and_aliases():
    from textual.widgets import Static

    from telelog.modes import Mode
    from telelog.preferences import Preferences

    async def session():
        remote = Telegram(Mock())
        name = "1 · Новости"
        remote.names = {-1000000000123: name}
        remote.peers[name] = "peer"
        remote.folders = [("Все", ["saved", name])]
        remote.history = AsyncMock(return_value=[])
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot:
            field = app.query_one(Input)

            async def command(value):
                field.value = value
                await pilot.press("enter")

            await command(":use 1")
            await command(":alias queue")
            await command(":set hints off")
            await pilot.press("f3", "f7")
            assert field.placeholder == "❯"
            assert not app.query_one("#hint").display
            assert app.query_one("#bar", Static).content.startswith("queue")
            assert Preferences.load().aliases == {"-1000000000123": "queue"}
        restored = TeleLog(remote=remote, prefs=Preferences.load())
        async with restored.run_test() as pilot:
            assert restored.compact and restored.style_mode == Mode.minimal
            await pilot.press("f4")
            assert restored.alias(name) == "queue"
            field = restored.query_one(Input)
            for cmd in (
                ":unalias",
                ":set brand on",
                ":set prompt off",
                ":set hints on",
            ):
                field.value = cmd
                await pilot.press("enter")
            assert restored.query_one("#hint").display
            assert "TeleLog" in restored.query_one("#bar", Static).content
            assert field.placeholder != "❯" and not Preferences.load().aliases

    asyncio.run(session())
