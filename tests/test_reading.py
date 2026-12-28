import asyncio
from datetime import datetime

from textual.widgets import Input

from telelog.cli import History, JumpToBottom, TeleLog
from telelog.demo import Demo
from telelog.history import Messages
from telelog.model import Message, Reaction
from telelog.startup import Start


def test_line_scroll():
    async def run():
        app = TeleLog()
        app.chats["backend"].append(
            Message(datetime.now(), "max", "long text\n" * 60, id=15)
        )
        async with app.run_test(size=(85, 15)) as pilot:
            await pilot.press("f7", "enter")
            view = app.query_one(History)
            y = view.scroll_y
            post = app.post
            await pilot.press("ctrl+down", "ctrl+down", "ctrl+up")
            assert view.scroll_y == y + 1 and app.post == post and app.expanded

    asyncio.run(run())


def test_jump():
    async def run():
        demo = Demo()
        app = TeleLog(remote=demo, start=Start.chats)
        async with app.run_test(size=(100, 16)) as pilot:
            app.switch("backend")
            await app.workers.wait_for_complete()
            await pilot.pause()
            view = app.query_one(History)
            jump = app.query_one(JumpToBottom)
            for click in (True, False):
                view.scroll_to(y=10, animate=False)
                await pilot.pause()
                app.receive("backend", demo.incoming("backend"))
                await pilot.pause()
                assert jump.display and view.scroll_y == 10
                if click:
                    await pilot.click(JumpToBottom)
                else:
                    await pilot.press("ctrl+end")
                await pilot.pause()
                assert not jump.display and view.scroll_y == view.max_scroll_y

    asyncio.run(run())


def test_selection_and_reaction_visibility():
    async def run():
        app = TeleLog()
        app.chats["backend"] = [
            Message(
                datetime.now(), "max", "hello", id=1, reactions=(Reaction("👍", 3),)
            )
        ]
        async with app.run_test(size=(100, 16)) as pilot:
            messages = app.query_one(Messages)
            assert "👍" in messages.content.plain
            await pilot.mouse_down(Messages, offset=(0, 0))
            await pilot.hover(Messages, offset=(6, 0))
            await pilot.mouse_up(Messages, offset=(6, 0))
            await pilot.press("ctrl+c")
            assert app.clipboard == "backend"
            app.query_one(Input).value = ":set show_reactions off"
            await pilot.press("enter")
            assert "👍" not in messages.content.plain
            assert app.posts()[0].reactions

    asyncio.run(run())
