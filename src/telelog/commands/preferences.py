from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from textual.widgets import Static

from ..i18n import LANGUAGES
from ..privacy import MAX_DELAY, MODES
from ..shortcuts import ACTIONS, bindings
from ..startup import Start
from ..ui import chat_list

if TYPE_CHECKING:
    from ..app import TeleLog


def handle(app: TeleLog, parts: list[str], hint: Static) -> bool:
    match parts:
        case [":set", key, arg] if key in ("hide", "hide_delay"):
            if key == "hide" and arg in MODES:
                app.prefs.hide_mode = arg
            elif (
                key == "hide_delay"
                and arg.isascii()
                and arg.isdecimal()
                and len(arg) <= 2
                and int(arg) <= MAX_DELAY
            ):
                app.prefs.hide_delay = int(arg)
            else:
                app.notify(app.tr("hide_usage"))
                return True
            app.persist()
            app.privacy.configure()
            app.notify(app.tr("hide_saved", app.prefs.hide_mode, app.prefs.hide_delay))
        case [":lang", code] if code in LANGUAGES:
            prefs = replace(app.prefs, language=code)
            try:
                prefs.save()
            except OSError:
                app.notify(app.tr("save_error"), severity="error")
            else:
                app.apply_settings(prefs, app.scheme, app.style_mode, app.compact)
                app.notify(LANGUAGES[code])
        case [":lang", *_]:
            hint.update(":lang " + "|".join(LANGUAGES))
        case [":keys"]:
            hint.update(
                "   ".join(f"{name} {app.key(name)}" for name in ACTIONS)
                + "   •   :bind ACTION KEY   :unbind ACTION   :resetkeys"
            )
        case [":bind", name, keys]:
            app.bind_shortcut(name, keys)
        case [":unbind", name]:
            app.bind_shortcut(name, "")
        case [":resetkeys"]:
            app.prefs.shortcuts = {}
            app.shortcuts = bindings({})
            app.persist()
            app.refresh_view()
        case [":set", "split", state] if state in ("on", "off"):
            if app.prefs.split != (state == "on"):
                app.action_split()
        case [":set", key, state] if key in (
            "brand",
            "prompt",
            "hints",
            "remember",
            "unread_first",
            "unread_only",
            "show_reactions",
        ) and state in ("on", "off"):
            setattr(app.prefs, key, state == "on")
            if key == "remember" and app.prefs.remember:
                app.prefs.mode = app.style_mode
                app.prefs.compact = app.compact
            app.persist()
            if key in ("unread_first", "unread_only") and app.listing == "chats":
                chat_list.refresh_chats(app)
            else:
                app.refresh_view()
        case [":start", screen] if screen in Start:
            try:
                app.prefs.start = Start(screen)
                app.prefs.save()
            except OSError:
                hint.update(app.tr("save_error"))
            else:
                hint.update(app.tr("start_saved", screen))
        case _:
            return False
    return True
