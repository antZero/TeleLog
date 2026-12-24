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
    Scheme.classic: Palette("cyan", "yellow", "green", "dim", "#21475d", "#203447"),
}


def load_scheme():
    try:
        return Scheme((Path.home() / ".config/telelog/theme").read_text().strip())
    except (OSError, ValueError):
        return Scheme.terminal


def save_scheme(scheme: Scheme):
    path = Path.home() / ".config/telelog/theme"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(scheme.value + "\n")
