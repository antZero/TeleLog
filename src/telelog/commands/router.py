from __future__ import annotations

import logging
from dataclasses import replace
from typing import TYPE_CHECKING

from textual.widgets import Input, Static

from ..diagnostics import record
from ..feeds import Feed
from ..reactions import EMOJI
from . import appearance, navigation, preferences
from .messages import send

if TYPE_CHECKING:
    from ..app import TeleLog


async def submit(app: TeleLog, event: Input.Submitted):
    field = event.input
    value = event.value.strip()
    if value.startswith(":") and not value.startswith("::"):
        # Only known commands, never arbitrary input or command arguments.
        command = value.split(maxsplit=1)[0]
        if command in app.tr("help").split() or command in (
            ":demo",
            ":compact",
            ":back",
        ):
            record("ui.command", level=logging.DEBUG, command=command)
    if app.listing and not value.startswith(":"):
        if app.matches:
            app.open_entry(app.matches[app.selection])
        return
    if not value and not app.listing:
        if app.compact_view and app.reading is None:
            app.action_expand()
        else:
            app.action_reader()
        return
    if value.startswith(":") and contextual(app, value, field):
        return
    if app.reading is not None and value not in (":preview", ":open", ":download"):
        app.close_reader()
    field.value = ""
    if not value:
        return
    hint = app.query_one("#hint", Static)
    hint.display = True
    if not value.startswith(":") or value.startswith("::"):
        await send(app, value, field, hint)
        return
    parts = value.split()
    if appearance.handle(app, parts, value, field, hint):
        return
    if preferences.handle(app, parts, hint):
        return
    if navigation.handle(app, parts):
        return
    match parts:
        case [":demo", *args] if app.demo:
            app.demo_command(args)
        case [":feed", *args]:
            app.feed_command(args)
        case [":settings"]:
            await app.action_settings()
        case [":preview"]:
            app.action_preview()
        case [":download"]:
            app.action_external(stream=False)
        case [":open"]:
            app.action_external()
        case [":compact"]:
            app.action_compact()
        case [":q"]:
            app.exit()
        case [":help"]:
            hint.update(
                (":demo next|auto|stop|sync  " if app.demo else "") + app.tr("help")
            )
        case _:
            hint.update(app.tr("invalid_command") + app.tr("help"))


def contextual(app: TeleLog, value: str, field: Input) -> bool:
    """Commands handled before closing the reader or clearing a draft."""
    command = value.split(maxsplit=1)[0]
    if command in (":logs", ":debug"):
        field.value = ""
        app.log_command(value)
        return True
    if command == ":react":
        field.value = ""
        arg = value[len(":react") :].strip().removesuffix("\ufe0f")
        if not arg:
            app.action_react()
        elif arg == "clear" or arg in EMOJI:
            app.action_react("" if arg == "clear" else arg)
        else:
            app.notify(app.tr("reaction_invalid"))
        return True
    if command in (":file", ":photo"):
        field.value = ""
        name, *args = value.split(maxsplit=1)
        app.action_upload(args[0] if args else "", photo=name == ":photo")
        return True
    if value in (":edit", ":delete"):
        field.value = ""
        app.change_message(delete=value == ":delete")
        return True
    if value == ":hide":
        field.value = ""
        app.privacy.toggle()
        return True
    if value == ":reply":
        field.value = ""
        app.action_reply()
        return True
    if value == ":download cancel":
        field.value = ""
        if app.opening is not None:
            app.workers.cancel_group(app, "external")
            app.notify(app.tr("download_cancelled"))
        else:
            app.notify(app.tr("download_idle"))
        return True
    if value == ":cancel" and not app.listing:
        field.value = ""
        app.cancel_reply()
        return True
    if command == ":source" and isinstance(app.current, Feed) and not app.listing:
        field.value = ""
        rows = app.posts()
        if rows:
            post = app.reading or app.post or rows[-1]
            sources = (post, *post.copies)
            arg = value.removeprefix(":source").strip() or "1"
            if not arg.isdecimal() or len(arg) > 6 or not 1 <= int(arg) <= len(sources):
                app.notify(app.tr("source_range", len(sources)))
                return True
            original = sources[int(arg) - 1]
            app.switch(original.source)
            app.post = replace(original, source=None, copies=())
            app.redraw_chat()
        return True
    if command == ":find":
        field.value = ""
        app.action_find(value[5:].strip())
        return True
    return False
