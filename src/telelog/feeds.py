from dataclasses import dataclass, replace
from datetime import timedelta

from .i18n import Label
from .model import group_posts


@dataclass(frozen=True)
class Feed:
    folder: str
    title: str

    def __str__(self):
        return f"≡ {self.title}"


def validate_feeds(folders):
    if not isinstance(folders, dict):
        raise TypeError(Label("bad_folders"))
    for feeds in folders.values():
        if not isinstance(feeds, dict):
            raise TypeError(Label("bad_feeds"))
        for title, members in feeds.items():
            if not (
                title
                and title == title.strip()
                and title.isprintable()
                and len(title) <= 80
            ):
                raise ValueError(Label("bad_title"))
            if (
                not isinstance(members, list)
                or not all(isinstance(key, str) and key for key in members)
                or len(set(members)) != len(members)
            ):
                raise ValueError(Label("bad_sources"))


def validate_feed_options(feeds, options):
    if not isinstance(options, dict):
        raise TypeError(Label("bad_receipts"))
    for folder, titles in options.items():
        if not isinstance(titles, list) or any(
            not isinstance(title, str) or title not in feeds.get(folder, {})
            for title in titles
        ):
            raise ValueError(Label("unknown_feed"))


def update_options(feeds, folder, previous, titles):
    if titles is None:
        titles = [name for name in previous.get(folder, []) if name in feeds[folder]]
    options = previous.copy()
    if titles == []:
        options.pop(folder, None)
    else:
        options[folder] = titles
    validate_feed_options(feeds, options)
    return options


def collapse_duplicates(posts):
    """Keep the earliest post and at most one copy from each other source."""
    output = []
    groups = {}
    for post in posts:
        if post.attachments or post.reply_to is not None or post.album:
            output.append(post)
            continue
        text = " ".join(post.body.split())
        if len(text) < 80:
            output.append(post)
            continue
        index = groups.get(text)
        if index is not None:
            first = output[index]
            if post.time - first.time <= timedelta(days=1) and all(
                item.source != post.source for item in (first, *first.copies)
            ):
                output[index] = replace(first, copies=(*first.copies, post))
                continue
        groups[text] = len(output)
        output.append(post)
    return output


def timeline(chats, sources, dedup=False):
    posts = (
        replace(post, source=name)
        for name in sources
        for post in group_posts(chats[name])
    )
    ordered = sorted(posts, key=lambda post: post.time)
    return collapse_duplicates(ordered) if dedup else ordered
