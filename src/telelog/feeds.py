from dataclasses import dataclass, replace

from .model import group_posts


@dataclass(frozen=True)
class Feed:
    folder: str
    title: str

    def __str__(self):
        return f"≡ {self.title}"


def validate_feeds(folders):
    if not isinstance(folders, dict):
        raise TypeError("Неверный список папок")
    for feeds in folders.values():
        if not isinstance(feeds, dict):
            raise TypeError("Неверный список лент")
        for title, members in feeds.items():
            if not (
                title
                and title == title.strip()
                and title.isprintable()
                and len(title) <= 80
            ):
                raise ValueError("Название ленты должно содержать от 1 до 80 символов")
            if (
                not isinstance(members, list)
                or not all(isinstance(key, str) and key for key in members)
                or len(set(members)) != len(members)
            ):
                raise ValueError("Неверный список источников")


def validate_receipts(feeds, receipts):
    if not isinstance(receipts, dict):
        raise TypeError("Неверные настройки прочтения")
    for folder, titles in receipts.items():
        if not isinstance(titles, list) or any(
            not isinstance(title, str) or title not in feeds.get(folder, {})
            for title in titles
        ):
            raise ValueError("Неизвестная лента в настройках прочтения")


def timeline(chats, sources):
    posts = (
        replace(post, source=name)
        for name in sources
        for post in group_posts(chats[name])
    )
    return sorted(posts, key=lambda post: post.time)
