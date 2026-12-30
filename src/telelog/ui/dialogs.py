from __future__ import annotations

from typing import TYPE_CHECKING

from telethon.errors import RPCError

from ..diagnostics import record, timed
from ..editing import MessageDialog
from ..feeds import Feed
from ..media import Gallery
from ..reactions import ReactionPicker
from ..search import SearchScreen
from ..telegram import UnsupportedReactions
from ..ui import chat_list
from ..upload import UploadDialog
from .widgets import History

if TYPE_CHECKING:
    from ..app import TeleLog


def find(app: TeleLog, initial=""):
    if app.listing or app.current is None:
        app.notify(app.tr("find_chat"))
        return
    sources = (
        app.directory.sources(app.current)
        if isinstance(app.current, Feed)
        else [app.current]
    )
    y = app.query_one(History).scroll_y

    def restore(_):
        app.sync_panes()
        chat_list.refresh_sidebar(app)
        if app.reading is None:
            app.redraw_chat(stay=True)
        app.call_after_refresh(app.query_one(History).scroll_to, y=y, animate=False)

    app.push_screen(SearchScreen(sources, initial), restore)


def react(app: TeleLog, emoji=None):
    rows = app.posts() if not app.listing else []
    if not rows:
        app.notify(app.tr("no_reaction_post"))
        return
    selected = app.reading or app.post
    target = rows[rows.index(selected)] if selected in rows else rows[-1]
    name = target.source or app.current
    key = (name, target.id)

    async def send(choice):
        try:
            with timed("chat.react"):
                if app.remote:
                    counts = await app.remote.react(*key, choice)
                else:
                    counts = target.with_reaction(choice).reactions
            app.reaction_update(*key, counts)
            app.notify(
                app.tr("reaction_done") if choice else app.tr("reaction_removed")
            )
        except UnsupportedReactions:
            app.notify(app.tr("reaction_protected"), severity="warning")
        except (OSError, RuntimeError, ValueError, RPCError) as exc:
            app.notify(app.tr("reaction_error", type(exc).__name__), severity="error")
        finally:
            app.reacting.discard(key)

    def submit(choice):
        if key in app.reacting:
            app.notify(app.tr("reaction_busy"))
            return
        app.reacting.add(key)
        app.run_worker(send(choice))

    def restore(choice):
        app.sync_panes()
        app.refresh_messages()
        if choice is not None:
            submit(choice)

    if emoji is None:
        app.push_screen(ReactionPicker(app.directory.label(name), target), restore)
    else:
        submit(emoji)


def upload(app: TeleLog, path="", photo=False):
    if app.listing or app.current is None or app.remote is None:
        app.notify(app.tr("choose_chat"))
        return
    if isinstance(app.current, Feed):
        app.notify(app.tr("change_source"))
        return
    name = app.current

    def restore(sent):
        app.sync_panes()
        if sent is None:
            app.refresh_messages()
            return
        app.merge(name, [sent])
        app.replies.pop(name, None)
        app.position.reset()
        app.redraw_chat()
        app.notify(app.tr("upload_sent"))

    app.push_screen(UploadDialog(name, app.replies.get(name), path, photo), restore)


def edit(app: TeleLog, *, delete):
    if app.listing or app.current is None:
        app.notify(app.tr("change_choose"))
        return
    if isinstance(app.current, Feed):
        app.notify(app.tr("change_source"))
        return
    target = app.selected_post()
    if not target or not target.mine or target.album:
        app.notify(app.tr("change_choose"))
        return
    name = app.current

    def restore(result):
        app.sync_panes()
        if result is not None:
            message_id, body = result
            change = app.store.edit(name, message_id, body)
            if change is not None and app.current == name:
                index, updated = change
                app.position.edited(message_id, updated, app.chats[name], index)
            app.notify(app.tr("deleted" if delete else "edited"))
        app.refresh_messages()

    app.push_screen(MessageDialog(name, target, delete), restore)


def preview(app: TeleLog, post, *, zoom=False):
    record("attachment.preview")
    items = post.attachments if post else ()
    if not items:
        app.notify(app.tr("no_media"))
        return
    name = post.source or app.current

    async def download(item, preview):
        return await app.transfers.download_item(name, item, preview)

    def restore(_):
        app.sync_panes()
        chat_list.refresh_sidebar(app)
        if app.reading is None:
            app.redraw_chat(incoming=True, stay=True)

    app.push_screen(Gallery(items, download, name, zoom=zoom), restore)
