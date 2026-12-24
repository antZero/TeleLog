import json
from enum import Enum

from rich.text import Text

from .model import Message


class Mode(str, Enum):
    docker = "docker"
    minimal = "minimal"
    json = "json"
    spring = "spring"


def render(message: Message, chat: str, mode: Mode) -> Text:
    stamp = message.time.isoformat(timespec="seconds")
    sender = message.sender
    body = message.body
    if mode == Mode.json:
        return Text(
            json.dumps(
                {"time": stamp, "chat": chat, "sender": sender, "message": body},
                ensure_ascii=False,
            )
        )
    line = Text()
    if mode == Mode.docker:
        line.append(f"{chat}-1".ljust(12), "cyan")
        line.append(" | ", "dim")
    line.append((stamp if mode == Mode.spring else stamp[11:]) + " ", "dim")
    if mode != Mode.minimal:
        line.append("INFO  ", "green")
    if mode == Mode.spring:
        line.append(f"1724 --- [main] app.{chat}.", "dim")
    line.append(sender, "bold cyan" if sender == "me" else "yellow")
    line.append(": " + body)
    return line
