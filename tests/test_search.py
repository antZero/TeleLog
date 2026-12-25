import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from textual.widgets import Input, Static

from telelog.cli import History, TeleLog
from telelog.model import Message
from telelog.preferences import Preferences
from telelog.search import SearchScreen
from telelog.telegram import Telegram


def test_find_and_restore():
    async def run():
        app = TeleLog()
        async with app.run_test(size=(70, 12)) as pilot:
            await pilot.press("up")
            selected = app.post
            mode = app.style_mode
            field = app.query_one(Input)
            field.value = "draft"
            pos = app.query_one(History).scroll_y
            await pilot.press("ctrl+f")
            assert isinstance(app.screen, SearchScreen)
            app.screen.query_one(Input).value = "тест"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert app.screen.index == 0
            body = app.screen.query_one("#search-body", Static).content
            assert "Итоги" in body.plain and any(
                "#ffd866" in str(span.style) for span in body.spans
            )
            await pilot.press("f3")
            assert app.screen.index == 1
            await pilot.press("shift+f3")
            assert app.screen.index == 0
            app.screen.query_one(Input).value = ":q"
            await pilot.press("enter", "escape")
            await pilot.pause()
            assert (
                field.value == "draft"
                and app.post == selected
                and app.style_mode == mode
            )
            assert app.query_one(History).scroll_y == pos
            assert len(app.chats["backend"]) == 6

    asyncio.run(run())


def test_live_feed_search():
    async def run():
        a, b = "1 · A", "2 · B"
        remote = Telegram(Mock())
        remote.names = {1: a, 2: b}
        remote.peers.update({a: 1, b: 2})
        remote.folders = [("Все", [a, b])]
        remote.history = AsyncMock(return_value=[])
        now = datetime.now(UTC)

        async def search(name, query):
            assert query == "needle"
            for i in [5, 1] if name == a else [4, 2]:
                yield Message(now + timedelta(seconds=i), name, "needle", i)

        remote.search = search
        remote.context = AsyncMock(return_value=[Message(now, "user", "neighbor", 0)])
        remote.send = AsyncMock()
        remote.acknowledge = AsyncMock()
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot:
            app.save_feeds(app.folder_key, {"News": ["1", "2"]})
            app.feed_command(["open", "News"])
            await app.workers.wait_for_complete()
            app.query_one(Input).value = ":find needle"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert (
                "neighbor" in app.screen.query_one("#search-body", Static).content.plain
            )
            await pilot.press("f3", "f3", "f3")
            assert [m.id for m in app.screen.hits] == [5, 4, 2, 1]
            await pilot.press("escape")
            assert app.posts() == []
            remote.send.assert_not_called()
            remote.acknowledge.assert_not_called()

    asyncio.run(run())


def test_filter_unread():
    async def run():
        remote = Telegram(Mock())
        a, b = "1 · A", "2 · B"
        remote.names = {1: a, 2: b}
        remote.peers.update({a: 1, b: 2})
        remote.folders = [("Все", [a, b])]
        remote.unread.update({a: 1, b: 0})
        remote.history = AsyncMock(return_value=[])
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot:
            await pilot.press("f1", "f11")
            assert app.matches == [a] and Preferences.load().unread_only
            app.read_update(a, 1, 0)
            assert app.matches == []
            app.receive(b, Message(datetime.now(UTC), "B", "new", 2))
            assert app.matches == [b]
            await pilot.press("f11")
            assert app.matches == [a, b] and app.matches[app.selection] == b

    asyncio.run(run())


def test_cancel_search():
    async def run():
        remote = Telegram(Mock())
        remote.folders = [("Все", ["saved"])]
        remote.history = AsyncMock(return_value=[])
        cancelled = asyncio.Event()

        async def search(name, query):
            try:
                await asyncio.sleep(30)
                yield Message(datetime.now(UTC), "me", "late")
            finally:
                cancelled.set()

        remote.search = search
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot:
            await pilot.press("ctrl+f", "x", "enter")
            await pilot.press("escape")
            await asyncio.wait_for(cancelled.wait(), timeout=1)
            assert not isinstance(app.screen, SearchScreen)
            assert app.query_one(Input).value == ""

    asyncio.run(run())
