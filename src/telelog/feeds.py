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


def collapse_duplicates(posts, dedup=True, media_dedup=False):
    """Keep the earliest post and at most one copy from each other source."""
    output = []
    groups = {}
    for post in posts:
        media = tuple((item.kind, item.media_key) for item in post.attachments)
        if media:
            eligible = media_dedup and all(
                kind in ("IMG", "VIDEO") and key for kind, key in media
            )
        else:
            eligible = dedup and not post.album
        if not eligible or post.reply_to is not None:
            output.append(post)
            continue
        text = " ".join(post.body.split())
        if len(text) < 80:
            output.append(post)
            continue
        key = (text, media)
        index = groups.get(key)
        if index is not None:
            first = output[index]
            if post.time - first.time <= timedelta(days=1) and all(
                item.source != post.source for item in (first, *first.copies)
            ):
                output[index] = replace(first, copies=(*first.copies, post))
                continue
        groups[key] = len(output)
        output.append(post)
    return output


def timeline(chats, sources, dedup=False, media_dedup=False):
    posts = (
        replace(post, source=name)
        for name in sources
        for post in group_posts(chats[name])
    )
    ordered = sorted(posts, key=lambda post: post.time)
    return (
        collapse_duplicates(ordered, dedup, media_dedup)
        if dedup or media_dedup
        else ordered
    )
