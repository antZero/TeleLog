import re

from .i18n import Label

# Only these actions can be invoked from a user-supplied binding.
ACTIONS = {
    "browse": ("browse", "f1,left"),
    "back": ("close_list", "escape"),
    "up": ("move(-1)", "up"),
    "down": ("move(1)", "down"),
    "page_up": ("up_page", "pageup"),
    "page_down": ("down_page", "pagedown"),
    "prev_mode": ("previous", "f2"),
    "next_mode": ("next", "f3"),
    "next_chat": ("chat", "f4"),
    "prev_chat": ("previous_chat", "shift+f4"),
    "prev_folder": ("folder(-1)", "f5"),
    "next_folder": ("folder(1)", "f6"),
    "compact": ("compact", "f7"),
    "expand": ("expand", "f8"),
    "reader": ("reader", "f9"),
    "preview": ("preview", "f10"),
    "open": ("external", "ctrl+o"),
    "settings": ("settings", "f12"),
    "find": ("find", "ctrl+f"),
    "unread": ("unread", "f11"),
    "reply": ("reply", "ctrl+r"),
    "split": ("split", "ctrl+b"),
    "react": ("react", "ctrl+e"),
    "edit": ("edit", "ctrl+g"),
    "delete": ("delete", "ctrl+d"),
    "upload": ("upload", "ctrl+t"),
    "hide": ("hide", "ctrl+l"),
    "line_up": ("scroll_line(-1)", "ctrl+up"),
    "line_down": ("scroll_line(1)", "ctrl+down"),
    "bottom": ("bottom", "ctrl+end"),
}


def bindings(overrides):
    if not isinstance(overrides, dict) or overrides.keys() - ACTIONS.keys():
        raise ValueError(Label("unknown_action"))
    result = {}
    for name, (_, default) in ACTIONS.items():
        value = overrides.get(name, default)
        if not isinstance(value, str):
            raise TypeError(Label("keys_type"))
        if not value:
            continue
        for key in value.lower().split(","):
            key = key.strip()
            if (
                not re.fullmatch(
                    r"(?:(?:ctrl|shift|alt)\+)*(?:f(?:[1-9]|1[0-9]|2[0-4])|left|right|up|down|pageup|pagedown|home|end|escape|[a-z0-9])",
                    key,
                )
                or len(key) == 1
                or key in {"ctrl+c", "ctrl+q", "ctrl+p", "ctrl+i", "ctrl+m", "ctrl+j"}
            ):
                raise ValueError(Label("bad_key", key))
            parts = key.split("+")
            if len(set(parts)) != len(parts) or (
                len(parts[-1]) == 1 and parts[:-1] == ["shift"]
            ):
                raise ValueError(Label("bad_combo", key))
            key = "+".join([*sorted(parts[:-1]), parts[-1]])
            if (
                name
                in {
                    "preview",
                    "open",
                    "settings",
                    "find",
                    "unread",
                    "reply",
                    "split",
                    "react",
                    "edit",
                    "delete",
                    "upload",
                    "hide",
                    "line_up",
                    "line_down",
                    "bottom",
                }
                and name not in overrides
                and key in result
            ):
                continue  # Honor shortcuts configured before new actions existed.
            if key in result:
                raise ValueError(Label("conflict", key, result[key], name))
            result[key] = name
    return result


LABELS = {
    "left": "←",
    "right": "→",
    "up": "↑",
    "down": "↓",
    "escape": "Esc",
    "pageup": "PgUp",
    "pagedown": "PgDn",
}


def key_label(mapping, name):
    return (
        "/".join(LABELS.get(k, k.upper()) for k, v in mapping.items() if v == name)
        or "—"
    )
