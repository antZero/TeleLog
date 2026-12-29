from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Reaction:
    emoji: str
    count: int
    mine: bool = False


@dataclass(frozen=True)
class Message:
    time: datetime
    sender: str
    body: str
    id: int = 0
    sender_id: int | None = None
    album: int | None = None
    attachments: tuple[Attachment, ...] = ()
    source: str | None = None
    reply_to: int | None = None
    copies: tuple[Message, ...] = field(default=(), compare=False)

    outgoing: bool | None = None
    reactions: tuple[Reaction, ...] = field(default=(), compare=False)

    @property
    def mine(self):
        return self.outgoing if self.outgoing is not None else self.sender == "me"

    def reaction_summary(self):
        return "  ".join(
            f"{r.emoji} {r.count}" + (" ✓" if r.mine else "") for r in self.reactions
        )

    def with_reaction(self, emoji):
        counts = {r.emoji: r.count - int(r.mine) for r in self.reactions}
        if emoji:
            counts[emoji] = counts.get(emoji, 0) + 1
        return replace(
            self,
            reactions=tuple(
                Reaction(key, n, key == emoji) for key, n in counts.items() if n
            ),
        )

    def display_body(self):
        if not self.attachments:
            return self.body
        kinds = {a.kind for a in self.attachments}
        label = self.attachments[0].kind if len(kinds) == 1 else "ALBUM"
        count = f"×{len(self.attachments)}" if len(self.attachments) > 1 else ""
        return f"[{label}{count}] {self.body}".rstrip()


def demo_chats() -> dict[str, list[Message]]:
    now = datetime.now()
    scripts = {
        "backend": [
            ("ira", "Кто смотрит логи после релиза?"),
            ("me", "Я. На графике был всплеск в 14:00."),
            ("max", "Это я запускал нагрузочный тест."),
            ("ira", "А сейчас как?"),
            ("me", "p95 вернулся к 42 мс."),
            (
                "max",
                (
                    "Итоги нагрузочного теста\n"
                    "Пиковая нагрузка — 2 400 запросов в секунду.\n"
                    "Очередь обработана за 18 секунд.\n"
                    "Ошибок записи нет, время ответа вернулось к норме.\n"
                    "Можно закрывать задачу?"
                ),
            ),
        ],
        "alex": [
            ("alex", "После работы в кино?"),
            ("me", "Во сколько сеанс?"),
            ("alex", "В 19:30. Беру билеты?"),
        ],
        "coffee": [
            ("lena", "На кухне новая пачка из Эфиопии."),
            ("ira", "Ставлю чайник. Кто будет фильтр?"),
        ],
        "saved": [
            ("me", "Попробовать F2 и F3"),
            ("me", "Открыть список команд через :help"),
        ],
    }
    chats = {
        name: [
            Message(now - timedelta(minutes=len(rows) - i), sender, body, id=i + 1)
            for i, (sender, body) in enumerate(rows)
        ]
        for name, rows in scripts.items()
    }
    chats["coffee"].append(
        Message(
            now,
            "ira",
            "F10 · Демоальбом",
            id=3,
            attachments=tuple(Attachment(i, "IMG", ".png") for i in (1, 2)),
        )
    )
    return chats


@dataclass(frozen=True)
class Attachment:
    message_id: int
    kind: str
    suffix: str
    media_key: tuple[str, int] | None = None


def group_posts(messages):
    posts = []
    albums = {}
    for msg in messages:
        if not msg.album or not msg.attachments:
            posts.append(msg)
            continue
        if msg.album not in albums:
            albums[msg.album] = len(posts)
            posts.append(msg)
            continue
        index = albums[msg.album]
        first = posts[index]
        posts[index] = replace(
            first,
            body="\n".join(filter(None, [first.body, msg.body])),
            attachments=first.attachments + msg.attachments,
        )
    return posts
