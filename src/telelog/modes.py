import json
import re
from enum import Enum
from functools import lru_cache

from rich.text import Text

from .colors import PALETTES, Palette, Scheme
from .i18n import Label
from .model import Message


class Mode(str, Enum):
    docker = "docker"
    minimal = "minimal"
    json = "json"
    spring = "spring"
    k8s = "k8s"
    nginx = "nginx"
    sql = "sql"
    yaml = "yaml"
    template = "template"

    @property
    def structured(self):
        return self in (Mode.json, Mode.yaml)


DEFAULT_TEMPLATE = "[{clock}] {chat} / {sender}{reply}: {message}"
TOKEN = re.compile(r"{{|}}|{(time|clock|chat|sender|id|reply|reply_to|message)}|[^{}]+")


@lru_cache(maxsize=32)
def template_parts(pattern):
    """Only literal text, escaped braces and named fields are allowed."""
    if len(pattern) > 512 or any(ord(c) < 32 and c != "\n" for c in pattern):
        raise ValueError(Label("web_bad_template"))
    parts = []
    pos = 0
    while pos < len(pattern):
        match = TOKEN.match(pattern, pos)
        if not match:
            raise ValueError(Label("web_bad_template"))
        token = match[0]
        parts.append((match[1], token[0] if token in ("{{", "}}") else token))
        pos = match.end()
    if sum(name == "message" for name, _ in parts) != 1:
        raise ValueError(Label("web_bad_template"))
    return tuple(parts)


def yaml_value(value):
    # JSON double-quoted strings are YAML scalars. Escape YAML line breaks too.
    text = json.dumps(value, ensure_ascii=False)
    return re.sub(
        r"[\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]",
        lambda m: f"\\u{ord(m[0]):04x}",
        text,
    )


def render(
    message: Message,
    chat: str,
    mode: Mode,
    palette: Palette = PALETTES[Scheme.terminal],
    template: str = DEFAULT_TEMPLATE,
) -> Text:
    stamp = message.time.isoformat(timespec="seconds")
    sender = message.sender
    body = message.display_body()
    if mode.structured:
        data = {"time": stamp, "chat": chat, "sender": sender, "message": body}
        if message.reply_to is not None:
            data["reply_to"] = message.reply_to
        if message.reactions:
            data["reactions"] = [
                {"emoji": r.emoji, "count": r.count, "mine": r.mine}
                for r in message.reactions
            ]
        if mode == Mode.json:
            return Text(json.dumps(data, ensure_ascii=False))
        line = Text()
        for key, value in data.items():
            line.append(("- " if not line else "\n  ") + key + ": ", palette.accent)
            line.append(yaml_value(value), palette.sender if key == "sender" else "")
        return line
    line = Text()
    if mode == Mode.template:
        reply = message.reply_to
        values = {
            "time": stamp,
            "clock": stamp[11:19],
            "id": str(message.id),
            "chat": chat,
            "sender": sender,
            "message": body,
            "reply": f" ↩ #{reply}" if reply is not None else "",
            "reply_to": str(reply) if reply is not None else "",
        }
        styles = {
            "time": palette.muted,
            "clock": palette.muted,
            "chat": palette.accent,
            "sender": palette.sender,
            "id": palette.info,
            "reply": palette.accent,
            "reply_to": palette.accent,
        }
        for name, literal in template_parts(template):
            line.append(values.get(name, literal), styles.get(name))
        return line
    if mode == Mode.sql:
        line.append("INSERT INTO logs ", palette.info)
        line.append("(ts, chat, sender, reply_to, body) ", palette.muted)
        line.append("VALUES ", palette.info)
        line.append(f"('{stamp}', ", palette.muted)
        line.append("'" + chat.replace("'", "''") + "', ", palette.accent)
        line.append("'" + sender.replace("'", "''") + "', ", palette.sender)
        reply = "NULL" if message.reply_to is None else str(message.reply_to)
        line.append(reply + ", ", palette.muted)
        line.append("'" + body.replace("'", "''") + "');")
        return line
    if mode == Mode.k8s:
        line.append(f"[pod/{chat}-0/app] ", palette.accent)
        line.append(stamp + " ", palette.muted)
        line.append("INFO ", palette.info)
    elif mode == Mode.nginx:
        line.append(message.time.strftime("%Y/%m/%d %H:%M:%S "), palette.muted)
        line.append("[info] ", palette.info)
        line.append(f"1#1: *{message.id} ", palette.muted)
        line.append(f"{chat} ", palette.accent)
    else:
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
