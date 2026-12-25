import json
from enum import Enum

from rich.text import Text

from .colors import PALETTES, Palette, Scheme
from .model import Message


class Mode(str, Enum):
    docker = "docker"
    minimal = "minimal"
    json = "json"
    spring = "spring"


def render(
    message: Message,
    chat: str,
    mode: Mode,
    palette: Palette = PALETTES[Scheme.terminal],
) -> Text:
    stamp = message.time.isoformat(timespec="seconds")
    sender = message.sender
    body = message.display_body()
    if mode == Mode.json:
        data = {"time": stamp, "chat": chat, "sender": sender, "message": body}
        if message.reply_to is not None:
            data["reply_to"] = message.reply_to
        return Text(json.dumps(data, ensure_ascii=False))
    line = Text()
    if mode == Mode.docker:
        line.append(f"{chat}-1".ljust(12), palette.accent)
        line.append(" | ", palette.muted)
    line.append((stamp if mode == Mode.spring else stamp[11:]) + " ", palette.muted)
    if mode != Mode.minimal:
        line.append("INFO  ", palette.info)
    if mode == Mode.spring:
        line.append(f"1724 --- [main] app.{chat}.", palette.muted)
    line.append(sender, f"bold {palette.accent}" if sender == "me" else palette.sender)
    if message.reply_to is not None:
        line.append(f" ↩ #{message.reply_to}", palette.accent)
    line.append(": " + body)
    return line


def preview(
    line: Text, width: int, palette: Palette = PALETTES[Scheme.terminal]
) -> Text:
    """Limit a post to three terminal rows, keeping its Rich styles."""
    from rich import get_console

    line = Text("\n").join(part for part in line.split("\n") if part.plain.strip())
    rows = line.wrap(get_console(), width)
    if len(rows) <= 3:
        return line
    last = rows[2].copy()
    last.truncate(width - 2)
    last.append(" …", f"bold {palette.sender}")
    return Text("\n").join([rows[0], rows[1], last])
