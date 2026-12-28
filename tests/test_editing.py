import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from textual.widgets import Input, TextArea

from telelog.cli import TeleLog
from telelog.demo import Demo
from telelog.editing import MessageDialog
from telelog.startup import Start
from telelog.telegram import Telegram


def test_edit_delete():
    async def run():
        remote = Demo()
        app = TeleLog(remote=remote, start=Start.saved)
        async with app.run_test(size=(110, 18)) as pilot:
            await app.workers.wait_for_complete()
            field = app.query_one(Input)
            field.value = "draft"
            await pilot.press("ctrl+r", "ctrl+g")
            assert isinstance(app.screen, MessageDialog)
            editor = app.screen.query_one(TextArea)
            editor.text = "updated\n[red]text"
            await pilot.press("ctrl+s")
            await app.workers.wait_for_complete()
            assert remote.records["saved"][-1].body == editor.text
            assert app.replies["saved"].body == editor.text and field.value == "draft"
            await pilot.press("ctrl+d", "enter", "escape")
            assert len(app.posts()) == 2
            await pilot.press("ctrl+d", "ctrl+y")
            await app.workers.wait_for_complete()
            assert len(app.posts()) == len(remote.records["saved"]) == 1
            assert field.value == "draft" and not app.replies
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert app.posts()[-1].id == 3

    asyncio.run(run())


def test_failed_edit_preserves_text_and_target():
    async def run():
        remote = Demo()
        app = TeleLog(remote=remote, start=Start.saved)
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            await pilot.press("up", "f9")
            original = app.reading
            remote.change_message = AsyncMock(side_effect=OSError)
            app.query_one(Input).value = ":edit"
            await pilot.press("enter")
            editor = app.screen.query_one(TextArea)
            editor.text = "retry"
            await pilot.press("ctrl+s")
            await app.workers.wait_for_complete()
            assert not editor.read_only and editor.text == "retry"
            assert app.reading == original
            await pilot.press("escape")
            assert app.reading == original

    asyncio.run(run())


def test_telegram_verifies_owner_dialog_and_text():
    async def run():
        client = Mock()
        client.get_messages = AsyncMock()
        client.edit_message = AsyncMock()
        client.delete_messages = AsyncMock()
        backend = Telegram(client)
        backend.names[42] = "saved"
        target = Demo().records["saved"][-1]
        raw = SimpleNamespace(
            id=target.id, chat_id=42, out=True, raw_text=target.body, web_preview=None
        )
        client.get_messages.return_value = raw
        for key, bad in (("out", False), ("chat_id", 43), ("raw_text", "changed")):
            old = getattr(raw, key)
            setattr(raw, key, bad)
            with pytest.raises(ValueError):
                await backend.change_message("saved", target, None)
            setattr(raw, key, old)
        client.delete_messages.assert_not_called()
        await backend.change_message("saved", target, "new")
        client.edit_message.assert_awaited_once_with(
            "me", target.id, "new", parse_mode=None, link_preview=False
        )
        await backend.change_message("saved", target, None)
        client.delete_messages.assert_awaited_once_with("me", [target.id], revoke=True)

    asyncio.run(run())


def test_delete_from_reader_and_empty_chat():
    async def run():
        app = TeleLog(remote=Demo(), start=Start.saved)
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            for count in (1, 0):
                await pilot.press("f9")
                field = app.query_one(Input)
                field.value = ":delete"
                await pilot.press("enter", "ctrl+y")
                await app.workers.wait_for_complete()
                assert app.reading is None and len(app.posts()) == count
            await pilot.press("ctrl+g", "ctrl+d")
            assert not isinstance(app.screen, MessageDialog)

    asyncio.run(run())


def test_new_message_during_edit():
    async def run():
        remote = Demo()
        app = TeleLog(remote=remote, start=Start.saved)
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            await pilot.press("ctrl+g")
            app.screen.query_one(TextArea).text = "changed"
            app.receive("saved", remote.incoming("saved"))
            await pilot.press("ctrl+s")
            await app.workers.wait_for_complete()
            assert app.posts()[-2].body == "changed"
            assert app.posts()[-1].sender == "mina"
            await pilot.press("ctrl+d")
            assert not isinstance(app.screen, MessageDialog)

    asyncio.run(run())
