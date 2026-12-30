from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from rich.text import Text
from textual.widgets import Input, Static

from ..colors import Scheme, validate_colors
from ..i18n import error_text
from ..modes import DEFAULT_TEMPLATE, Mode, template_parts
from ..ui import timeline

if TYPE_CHECKING:
    from ..app import TeleLog


def handle(
    app: TeleLog, parts: list[str], value: str, field: Input, hint: Static
) -> bool:
    match parts:
        case [":color", *args]:
            colors = app.prefs.colors.copy()
            if args == ["reset"]:
                colors.pop(app.scheme, None)
            elif len(args) == 2:
                key, value = args
                colors[app.scheme] = colors.get(app.scheme, {}) | {key: value}
                try:
                    validate_colors(colors)
                except ValueError as exc:
                    hint.update(error_text(exc, app.tr))
                    return True
            else:
                hint.update(
                    ":color post|selection|accent|sender|info|muted #RRGGBB   :color reset"
                )
                return True
            app.prefs.colors = colors
            app.persist()
            if app.listing:
                app.show_list(reset=False, overview=app.listing == "folders")
            else:
                app.redraw_chat(stay=True)
        case [":theme", choice] if choice in Scheme:
            app.scheme = Scheme(choice)
            app.apply_scheme()
            if app.listing:
                app.show_list(reset=False, overview=app.listing == "folders")
            else:
                app.redraw_chat()
            app.prefs.theme = app.scheme
            app.persist()
        case [":theme", *_]:
            hint.update(app.tr("theme", app.scheme.value))
        case [":template", *args]:
            pattern = value[len(":template") :].strip()
            if not args:
                hint.update(Text(app.prefs.template))
                return True
            if pattern == "reset":
                pattern = DEFAULT_TEMPLATE
            try:
                template_parts(pattern)
                prefs = replace(app.prefs, template=pattern)
                if prefs.remember:
                    prefs.mode = Mode.template
                prefs.save()
            except ValueError as exc:
                field.value = value
                hint.update(error_text(exc, app.tr))
                return True
            except OSError:
                hint.update(app.tr("settings_error"))
                return True
            app.prefs = prefs
            app.style_mode = Mode.template
            timeline.reflow(app)
        case [":mode", name] if name in Mode:
            app.set_mode(Mode(name))
        case _:
            return False
    return True
