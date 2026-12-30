from __future__ import annotations

from typing import TYPE_CHECKING

from ..feeds import Feed

if TYPE_CHECKING:
    from ..app import TeleLog


def handle(app: TeleLog, parts: list[str]) -> bool:
    match parts:
        case [":alias", first, *rest] if not app.listing and not isinstance(
            app.current, Feed
        ):
            app.prefs.aliases[app.directory.chat_key(app.current)] = " ".join(
                [first, *rest]
            )
            app.persist()
            app.redraw_chat()
        case [":unalias"] if not app.listing and not isinstance(app.current, Feed):
            app.prefs.aliases.pop(app.directory.chat_key(app.current), None)
            app.persist()
            app.redraw_chat()
        case [":archive"]:
            if getattr(app.remote, "archived", None):
                app.folder = len(app.folders) - 1
                app.show_list()
            else:
                app.notify(app.tr("archive_empty"))
        case [":folders"]:
            app.show_list(overview=True)
        case [":folder", number] if (
            number.isdecimal() and len(number) < 6 and int(number) < len(app.folders)
        ):
            app.folder = int(number)
            app.show_list()
        case [":ls"]:
            app.show_list()
        case [":back"]:
            app.action_close_list()
        case [":more"] if app.remote and not app.listing:
            app.load_history(older=True)
        case [":use", number] if (
            number.isascii()
            and number.isdigit()
            and len(number) < 9
            and int(number) < len(app.chats)
        ):
            app.switch(list(app.chats)[int(number)])
        case [":use", name] if name in app.chats:
            app.switch(name)
        case _:
            return False
    return True
