import asyncio

from textual.widgets import Input

from telelog.cli import TeleLog
from telelog.demo import Demo, DemoPreferences
from telelog.history import Messages
from telelog.preferences import Preferences
from telelog.sidebar import Sidebar
from telelog.startup import Start


def test_sidebar_navigation():
    async def run():
        app = TeleLog()
        async with app.run_test(size=(120, 20)) as pilot:
            field = app.query_one(Input)
            side = app.query_one(Sidebar)
            history = app.query_one(Messages)
            assert not side.display
            field.value = "draft"
            await pilot.press("ctrl+b")
            assert side.display and Preferences.load().split
            assert "backend" in side.content.plain
            original = history.content.plain
            await pilot.press("f1", "down")
            assert app.listing == "chats" and app.matches[app.selection] == "alex"
            assert history.content.plain == original
            await pilot.press("escape")
            assert field.value == "draft"
            await pilot.press("f1", "a", "l", "e", "x", "enter")
            assert app.current == "alex" and not app.listing
            assert not field.value
            await pilot.click(Sidebar, offset=(3, 1))
            assert app.current == "backend" and field.value == "draft"
            await pilot.press("ctrl+b")
            assert not side.display and not Preferences.load().split
            assert field.value == "draft"

    asyncio.run(run())


def test_sidebar_resize():
    async def run():
        app = TeleLog(
            remote=Demo(), prefs=DemoPreferences(split=True), start=Start.folders
        )
        async with app.run_test(size=(120, 18)) as pilot:
            side = app.query_one(Sidebar)
            assert side.display and app.listing == "folders"
            await pilot.press("enter", "enter")
            await app.workers.wait_for_complete()
            assert app.current.title == "Morning Brief"
            await pilot.press("left", "down")
            active = app.matches[app.selection]
            await pilot.resize_terminal(75, 16)
            await pilot.pause()
            assert not side.display and app.prefs.split
            assert app.matches[app.selection] == active
            await pilot.resize_terminal(120, 18)
            await pilot.pause()
            assert side.display and app.matches[app.selection] == active
            assert app.query_one(Messages).blocks
            await pilot.press("enter")
            assert app.current == active

    asyncio.run(run())


def test_sidebar_unread_and_filter():
    async def run():
        remote = Demo()
        app = TeleLog(
            remote=remote, prefs=DemoPreferences(split=True), start=Start.saved
        )
        async with app.run_test(size=(108, 14)) as pilot:
            await app.workers.wait_for_complete()
            side = app.query_one(Sidebar)

            def count():
                return next(n for key, _, n in side.rows if key == "alex")

            before = count()
            app.receive("alex", remote.incoming("alex"))
            assert count() == before + 1
            side.scroll_rows(-3)
            await pilot.press("f11")
            assert app.listing == "chats" and all(row[2] for row in side.rows)
            app.read_update("alex", remote.records["alex"][-1].id, 0)
            assert "alex" not in app.matches
            await pilot.press("escape")
            assert app.current == "saved"
            field = app.query_one(Input)
            field.value = ":set split off"
            await pilot.press("enter")
            assert not side.display and not DemoPreferences.load().split

    asyncio.run(run())
