from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from telethon.errors import RPCError
from textual.widgets import Input, Static

from ..diagnostics import record, timed
from ..feeds import Feed
from ..model import Message

if TYPE_CHECKING:
    from ..app import TeleLog


async def send(app: TeleLog, value: str, field: Input, hint: Static):
    if app.listing:
        field.value = value
        hint.update(app.tr("choose_chat"))
        return
    if isinstance(app.current, Feed):
        field.value = value
        hint.update(app.tr("read_only"))
        return
    body = value.removeprefix(":")
    target = app.replies.get(app.current)
    reply_id = target.id if target else None
    if app.remote:
        name = app.current
        hint.update(app.tr("sending"))
        try:
            with timed("chat.send"):
                sent = await app.remote.send(name, body, reply_to=reply_id)
            record("chat.sent", reply=bool(reply_id))
        except (OSError, ValueError, RuntimeError, RPCError) as exc:
            field.value = value
            hint.update(app.tr("send_error", type(exc).__name__))
            return
        app.merge(name, [sent])
    else:
        messages = app.chats[app.current]
        messages.append(
            Message(
                datetime.now(),
                "me",
                body,
                id=messages[-1].id + 1 if messages else 1,
                reply_to=reply_id,
            )
        )
    app.replies.pop(app.current, None)
    app.post = None
    app.expanded = False
    app.redraw_chat()
    return
