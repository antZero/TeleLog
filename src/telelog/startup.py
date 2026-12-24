from enum import StrEnum
from pathlib import Path


class Start(StrEnum):
    folders = "folders"
    chats = "chats"
    saved = "saved"


def location():
    return Path.home() / ".config/telelog/start"


def load_start():
    try:
        return Start(location().read_text().strip())
    except (OSError, ValueError):
        return Start.folders


def save_start(screen: Start):
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(screen.value + "\n")
