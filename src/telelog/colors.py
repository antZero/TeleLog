import re
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple


class Scheme(StrEnum):
    terminal = "terminal"
    mono = "mono"
    classic = "classic"


class Palette(NamedTuple):
    accent: str
    sender: str
    info: str
    muted: str
    selection: str
    post: str


PALETTES = {
    Scheme.terminal: Palette(
        "#8598a7", "#b5aa95", "#889d87", "#818181", "#272727", "#171717"
    ),
    Scheme.mono: Palette(
        "#949494", "#ababab", "#949494", "#818181", "#272727", "#171717"
    ),
    Scheme.classic: Palette(
        "#56e5ee", "#ffd866", "#95e875", "#a3b7c9", "#21475d", "#2d506c"
    ),
}


def legacy_scheme():
    try:
        return Scheme((Path.home() / ".config/telelog/theme").read_text().strip())
    except (OSError, ValueError):
        return Scheme.terminal


def validate_colors(colors):
    if not isinstance(colors, dict) or colors.keys() - PALETTES.keys():
        raise ValueError("Неизвестная цветовая схема")
    for values in colors.values():
        if not isinstance(values, dict) or values.keys() - set(Palette._fields):
            raise ValueError("Неизвестный элемент палитры")
        if any(
            not isinstance(v, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", v)
            for v in values.values()
        ):
            raise ValueError("Укажите цвет в формате #RRGGBB")
