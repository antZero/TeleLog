import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from telethon import types
from textual.widgets import Input

from telelog.cli import TeleLog
from telelog.telegram import Telegram, convert


def raw(number):
    return SimpleNamespace(
        id=number, out=True, raw_text=f"msg {number}", date=datetime.now(UTC)
    )


async def dialogs(limit):
    yield SimpleNamespace(
        id=12,
        input_entity="peer",
        name="Тест",
        unread_count=2,
        dialog=SimpleNamespace(read_inbox_max_id=0),
    )


async def messages(peer, limit, offset_id):
    yield raw(1 if offset_id else 2)


def test_live_offline():
    async def session():
        client = Mock(
            get_me=AsyncMock(return_value=SimpleNamespace(id=11)),
            iter_dialogs=dialogs,
            iter_messages=messages,
            send_message=AsyncMock(return_value=raw(3)),
            send_read_acknowledge=AsyncMock(),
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
            changed = client.add_event_handler.call_args_list[1].args[0]
            await changed(
                types.UpdateMessageReactions(
                    types.PeerUser(12),
                    4,
                    types.MessageReactions(
                        [types.ReactionCount(types.ReactionEmoji("🔥"), 2)]
                    ),
                )
            )
            assert app.chats[app.current][-1].reaction_summary() == "🔥 2"
            client.send_message.side_effect = OSError()
            await submit("draft")
            assert field.value == "draft"
        assert client.remove_event_handler.call_count == 3
        for call in client.add_event_handler.call_args_list:
            client.remove_event_handler.assert_any_call(call.args[0])

    asyncio.run(session())


def test_start_screens(tmp_path, monkeypatch):
    from telelog.preferences import Preferences
    from telelog.startup import Start

    monkeypatch.setenv("HOME", str(tmp_path))
    assert Preferences.load().start == Start.folders

    async def session():
        remote = Telegram(Mock())
        remote.folders = [("Все", ["saved"])]
        remote.history = AsyncMock(return_value=[])
        app = TeleLog(remote=remote, start=Preferences.load().start)
        async with app.run_test() as pilot:
            assert app.listing == "folders" and app.current is None
            await pilot.press("enter", "escape", "f2")
            assert app.listing == "folders"
            field = app.query_one(Input)
            field.value = ":start chats"
            await pilot.press("enter")
            assert Preferences.load().start == Start.chats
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
            prompt = app.query_one("#prompt")
            assert prompt.display and not field.placeholder
            assert field.content_region.x > prompt.content_region.right
            assert not app.query_one("#hint").display
            assert app.query_one("#bar", Static).content.startswith("queue")
            assert Preferences.load().aliases == {"-1000000000123": "queue"}
        restored = TeleLog(remote=remote, prefs=Preferences.load())
        async with restored.run_test() as pilot:
            assert restored.compact and restored.style_mode == Mode.minimal
            await pilot.press("f4")
            assert restored.directory.alias(name) == "queue"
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
            assert not restored.query_one("#prompt").display
            assert field.placeholder and not Preferences.load().aliases

    asyncio.run(session())


def test_read_sync_and_automatic_paging():
    from textual.widgets import Static

    from telelog.cli import History
    from telelog.model import Message

    async def session():
        client = Mock(send_read_acknowledge=AsyncMock())
        remote = Telegram(client)
        remote.names = {12: "news"}
        remote.peers["news"] = "peer"
        remote.unread["news"] = 56
        remote.read_max["news"] = 44
        remote.folders = [("Все", ["saved", "news"])]

        def post(i):
            return Message(datetime.now(UTC), "news", f"post {i}", i)

        async def history(name, offset):
            end = offset or 101
            return [post(i) for i in range(max(1, end - 50), end)]

        remote.history = AsyncMock(side_effect=history)
        app = TeleLog(remote=remote, start="folders")
        async with app.run_test(size=(100, 16)) as pilot:
            await pilot.press("enter", "down", "enter")
            await pilot.pause()
            view = app.query_one(History)
            assert remote.unread["news"] == 0
            client.send_read_acknowledge.assert_awaited_once_with("peer", max_id=100)
            assert (
                "Непрочитанные · 56" in app.query_one("#messages", Static).content.plain
            )
            assert view.scroll_y > 0
            view.scroll_to(y=0, animate=False)
            await pilot.pause()
            await pilot.pause()
            assert len(app.chats["news"]) == 100
            assert view.scroll_y == 50
            app.receive("news", post(101))
            await pilot.pause()
            assert view.scroll_y == 50 and remote.unread["news"] == 1
            view.scroll_end(animate=False)
            await pilot.pause()
            assert remote.unread["news"] == 0
            app.receive("news", post(102))
            await pilot.pause()
            client.send_read_acknowledge.assert_awaited_with("peer", max_id=102)
            await pilot.press("f1")
            app.receive("news", post(103))
            app.receive("news", post(104))
            assert remote.unread["news"] == 2
            read = client.add_event_handler.call_args_list[0].args[0]
            await read(
                SimpleNamespace(
                    chat_id=12,
                    contents=False,
                    max_id=103,
                    original_update=SimpleNamespace(still_unread_count=1),
                )
            )
            assert remote.unread["news"] == 1
            await pilot.press("escape")
            await pilot.pause()
            assert remote.unread["news"] == 0

            client.send_read_acknowledge.side_effect = OSError()
            app.receive("news", post(105))
            await pilot.pause()
            assert remote.unread["news"] == 1
            await pilot.press("f1")

            async def refresh(update):
                update("news", 105, 0)

            remote.refresh_counts = refresh
            client.on_reconnected()
            await pilot.pause()
            assert remote.unread["news"] == 0

    asyncio.run(session())


def test_no_duplicate_requests_after_history_end():
    async def session():
        remote = Telegram(Mock())
        remote.folders = [("Все", ["saved"])]
        remote.history = AsyncMock(side_effect=[[convert(raw(1))], []])
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot:
            await pilot.press("pageup", "pageup", "pageup")
            assert remote.history.await_count == 2
            remote.history.assert_awaited_with("saved", 1)

    asyncio.run(session())


def test_unread_first():
    from telelog.preferences import Preferences
    from telelog.startup import Start

    async def session():
        remote = Telegram(Mock())
        a, b, c = "1 · Alpha", "2 · Beta", "3 · Gamma"
        remote.names = {1: a, 2: b, 3: c}
        remote.peers.update(dict.fromkeys(remote.names.values()))
        remote.unread.update({a: 0, b: 1, c: 5})
        remote.folders = [("Все", list(remote.peers))]
        app = TeleLog(remote=remote, start=Start.chats)
        async with app.run_test() as pilot:
            assert app.matches == ["saved", a, b, c]
            await pilot.press("down", "down")
            field = app.query_one(Input)
            field.value = ":set unread_first on"
            await pilot.press("enter")
            assert Preferences.load().unread_first
            assert app.matches == [b, c, "saved", a]
            assert app.matches[app.selection] == b
            app.read_update(b, 10, 0)
            assert app.matches == [c, "saved", a, b]
            assert app.matches[app.selection] == b
            field.value = ":set unread_first off"
            await pilot.press("enter")
            assert app.matches == ["saved", a, b, c]
            assert app.matches[app.selection] == b

    asyncio.run(session())
