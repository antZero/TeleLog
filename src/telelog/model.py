from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Message:
    time: datetime
    sender: str
    body: str
    id: int = 0
    sender_id: int | None = None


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
    return {
        name: [
            Message(now - timedelta(minutes=len(rows) - i), sender, body)
            for i, (sender, body) in enumerate(rows)
        ]
        for name, rows in scripts.items()
    }
