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
