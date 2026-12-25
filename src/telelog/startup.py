from enum import StrEnum
from pathlib import Path


class Start(StrEnum):
    folders = "folders"
    chats = "chats"
    saved = "saved"


def location():
    return Path.home() / ".config/telelog/start"


def legacy_start():
    try:
        return Start(location().read_text().strip())
    except (OSError, ValueError):
        return Start.folders
