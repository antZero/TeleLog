import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from textual.widgets import Input, Static

from telelog.cli import TeleLog
from telelog.model import Message
from telelog.telegram import Telegram


def test_reply_draft_reader_cancel_and_send():
    async def run():
        app = TeleLog()
        async with app.run_test(size=(100, 15)) as pilot:
            field = app.query_one(Input)
            bar = app.query_one("#reply", Static)
            field.value = "draft"
            await pilot.press("f9", "up", "ctrl+r")
            target = app.chats["backend"][-2]
            assert app.reading is None and target.body in bar.content.plain
            assert bar.display and field.value == "draft"
            await pilot.press("f1")
            assert not bar.display
            await pilot.press("escape", "f4")
            assert not bar.display and not field.value
            await pilot.press("shift+f4")
            assert bar.display and field.value == "draft"
            await pilot.press("escape")
            assert not bar.display and field.value == "draft"
            field.value = ":reply"
            await pilot.press("enter")
            assert bar.display
            field.value = ":cancel"
            await pilot.press("enter")
            assert not bar.display
            await pilot.press("f7", "up", "ctrl+r", "down", "x", "enter")
            assert app.chats["backend"][-1].reply_to == target.id
            assert not bar.display
            assert f"↩ #{target.id}" in app.query_one("#messages", Static).content.plain

    asyncio.run(run())


def test_reply_failure_and_retry():
    async def run():
        client = Mock(send_message=AsyncMock(side_effect=OSError()))
        remote = Telegram(client)
        remote.folders = [("Все", ["saved"])]
        now = datetime.now(UTC)
        remote.history = AsyncMock(
            return_value=[Message(now, "alex", "[red] original", 17)]
        )
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            field = app.query_one(Input)
            await pilot.press("ctrl+r")
            app.receive("saved", Message(now, "me", "new", 18))
            field.value = "hello"
            await pilot.press("enter")
            assert field.value == "hello" and app.replies["saved"].id == 17
            client.send_message.side_effect = None
            client.send_message.return_value = SimpleNamespace(
                date=now, id=19, raw_text="hello", out=True, reply_to_msg_id=17
            )
            await pilot.press("enter")
            client.send_message.assert_awaited_with(
                "me", "hello", parse_mode=None, link_preview=False, reply_to=17
            )
            assert app.chats["saved"][-1].reply_to == 17
            assert not field.value and not app.replies

    asyncio.run(run())
