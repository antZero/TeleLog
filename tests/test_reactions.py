import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telethon import types
from textual.widgets import Input

from telelog.cli import TeleLog
from telelog.demo import Demo
from telelog.history import Messages
from telelog.model import Reaction
from telelog.reactions import ReactionPicker
from telelog.startup import Start
from telelog.telegram import Telegram


def test_picker_in_feed():
    async def run():
        demo = Demo()
        app = TeleLog(remote=demo, start=Start.folders)
        async with app.run_test(size=(110, 18)) as pilot:
            await pilot.press("enter", "enter")
            await app.workers.wait_for_complete()
            await pilot.press("up", "f9")
            target = app.reading
            field = app.query_one(Input)
            field.value = "draft"
            await pilot.press("ctrl+e")
            assert isinstance(app.screen, ReactionPicker)
            assert app.screen.post == target
            await pilot.press("right", "escape")
            assert not app.reading.reactions
            await pilot.press("ctrl+e", "right", "enter")
            await app.workers.wait_for_complete()
            assert app.reading.reactions == (Reaction("👎", 1, True),)
            assert field.value == "draft"
            saved = next(m for m in demo.records[target.source] if m.id == target.id)
            assert saved.reactions == app.reading.reactions
            assert "👎 1 ✓" in app.query_one(Messages).content.plain
            await pilot.press("ctrl+e", "delete")
            await app.workers.wait_for_complete()
            assert not app.reading.reactions

    asyncio.run(run())


def test_reaction_commands():
    async def run():
        app = TeleLog()
        async with app.run_test() as pilot:

            async def command(value):
                app.query_one(Input).value = value
                await pilot.press("enter")
                await app.workers.wait_for_complete()

            await pilot.press("f7", "up")
            target = app.post
            app.reaction_update("backend", target.id, (Reaction("👍", 7),))
            await command(":react 👍")
            assert "👍 8 ✓" in app.query_one(Messages).content.plain
            app.reaction_update("backend", target.id, (Reaction("👍", 9),), True)
            assert "👍 9 ✓" in app.query_one(Messages).content.plain
            await command(":react 🔥")
            assert "👍 8  🔥 1 ✓" in app.query_one(Messages).content.plain
            await command(":react clear")
            assert app.post == target
            assert app.posts()[-2].reactions == (Reaction("👍", 8),)

    asyncio.run(run())


def test_telegram_reaction_requests():
    async def run():
        client = AsyncMock()
        remote = Telegram(client)
        peer = types.InputPeerUser(2, 3)
        remote.peers["test"] = peer
        current = SimpleNamespace(reactions=None)
        client.get_messages.return_value = current
        counts = types.MessageReactions(
            [types.ReactionCount(types.ReactionEmoji("👍"), 5, chosen_order=0)]
        )
        update = types.UpdateMessageReactions(types.PeerUser(2), 17, counts)
        client.return_value = SimpleNamespace(updates=[update])
        assert await remote.react("test", 17, "👍") == (Reaction("👍", 5, True),)
        req = client.await_args.args[0]
        assert (
            req.msg_id == 17 and req.peer == peer and req.reaction[0].emoticon == "👍"
        )
        current.reactions = counts
        update.reactions = types.MessageReactions([])
        assert await remote.react("test", 17, "") == ()
        assert client.await_args.args[0].reaction == []
        counts.results.append(
            types.ReactionCount(types.ReactionEmoji("🔥"), 1, chosen_order=1)
        )
        with pytest.raises(ValueError):
            await remote.react("test", 17, "")
        assert client.await_count == 2

    asyncio.run(run())
