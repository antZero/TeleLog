from __future__ import annotations

from typing import TYPE_CHECKING

from ..feeds import Feed
from ..i18n import error_text

if TYPE_CHECKING:
    from ..app import TeleLog


def feed_command(app: TeleLog, args: list[str]):
    if (
        len(args) == 2
        and args[0] in ("read", "dedup", "media")
        and args[1] in ("on", "off")
    ):
        if app.listing or not isinstance(app.current, Feed):
            app.notify(app.tr("open_feed"))
            return
        folder, title = app.current.folder, app.current.title
        option, settings = {
            "read": ("receipts", app.prefs.feed_receipts),
            "dedup": ("dedup", app.prefs.feed_dedup),
            "media": ("media_dedup", app.prefs.feed_media_dedup),
        }[args[0]]
        enabled = set(settings.get(folder, []))
        if args[1] == "on":
            enabled.add(title)
        else:
            enabled.discard(title)
        try:
            app.save_feeds(folder, app.prefs.feeds[folder], **{option: sorted(enabled)})
        except OSError:
            app.notify(app.tr("save_error"), severity="error")
            return
        app.notify(app.tr(f"{option}_{args[1]}"))
        return
    folder = app.selected_folder
    key_folder = app.folder_id(folder)
    feeds = app.prefs.feeds.get(key_folder, {}).copy()
    if args == ["list"]:
        app.folder = folder
        app.show_list(active=Feed(key_folder, next(iter(feeds))) if feeds else None)
        return
    if len(args) < 2:
        app.notify(app.tr("feed_usage"))
        return
    action, title = args[0], " ".join(args[1:])
    if action == "new" and title not in feeds:
        feeds[title] = []
    elif title not in feeds:
        app.notify(app.tr("missing_feed"))
        return
    elif action == "open":
        app.folder = folder
        app.switch(Feed(key_folder, title))
        return
    elif action == "delete":
        del feeds[title]
    elif action in ("add", "remove"):
        if app.listing or app.current not in app.folders[app.folder][1]:
            app.notify(app.tr("open_source"))
            return
        key = app.chat_key(app.current)
        ids = [item for item in feeds[title] if item != key]
        feeds[title] = ids + [key] if action == "add" else ids
    else:
        app.notify(app.tr("invalid_feed"))
        return
    try:
        app.save_feeds(key_folder, feeds)
    except (ValueError, OSError) as exc:
        app.notify(error_text(exc, app.tr), severity="error")
        return
    app.notify(app.tr("feeds_updated", title))
