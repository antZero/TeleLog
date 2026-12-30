from __future__ import annotations

import logging
from dataclasses import replace
from typing import TYPE_CHECKING

from ..diagnostics import Diagnostics, journal, record
from ..feeds import Feed
from ..ui import chat_list

if TYPE_CHECKING:
    from ..app import TeleLog


def log_command(app: TeleLog, value):
    match value.split():
        case [":logs", "clear"]:
            try:
                journal.clear()
            except OSError:
                app.notify(app.tr("log_clear_error"), severity="error")
            else:
                app.notify(app.tr("log_cleared"))
        case [":logs"]:
            show_logs(app)
        case [":logs", level] if level.upper() in (
            "DEBUG",
            "INFO",
            "WARNING",
            "ERROR",
        ):
            show_logs(app, getattr(logging, level.upper()))
        case [":debug", state] if state in ("on", "off"):
            prefs = replace(
                app.prefs,
                log_level="DEBUG" if state == "on" else "INFO",
                log_enabled=True if state == "on" else app.prefs.log_enabled,
            )
            try:
                prefs.save()
            except OSError:
                app.notify(app.tr("settings_error"), severity="error")
                return
            app.prefs = prefs
            journal.configure(prefs, app.demo)
            record("config.logging", threshold=prefs.log_level)
            app.notify(app.tr("log_level", prefs.log_level))
        case _:
            app.notify(":logs [debug|info|warning|error|clear]   :debug on|off")


def show_logs(app: TeleLog, minimum=logging.DEBUG):
    def restore(_):
        app.sync_panes()
        chat_list.refresh_sidebar(app)
        if app.listing == "chats":
            chat_list.refresh_chats(app)
        elif app.listing == "folders":
            app.show_list(reset=False, overview=True)
        elif app.reading is None:
            app.redraw_chat(stay=True)

    app.push_screen(Diagnostics(minimum), restore)


def demo_incoming(app: TeleLog):
    if isinstance(app.current, Feed):
        names = app.directory.sources(app.current)
    elif app.listing:
        names = app.folders[app.selected_folder][1]
    else:
        names = [app.current]
    names = [name for name in names if name and name != "saved"]
    if names:
        name = names[app.remote.sequence % len(names)]
        app.receive(name, app.remote.incoming(name))
    else:
        app.notify(app.tr("demo_empty"))


def demo_command(app: TeleLog, args):
    if args == ["next"]:
        demo_incoming(app)
    elif args == ["auto"]:
        if app.demo_timer is None:
            app.demo_timer = app.set_interval(8, lambda: demo_incoming(app))
        app.notify(app.tr("demo_auto"))
    elif args == ["stop"]:
        if app.demo_timer:
            app.demo_timer.stop()
            app.demo_timer = None
        app.notify(app.tr("demo_stop"))
    elif args == ["sync"]:
        app.reconnect()
    else:
        app.notify(":demo next | auto | stop | sync")
