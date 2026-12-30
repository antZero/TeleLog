"""Paint the timeline and reader, retaining the top visible line on reflow."""

from __future__ import annotations

from bisect import bisect_right
from typing import TYPE_CHECKING

from textual.containers import VerticalScroll
from textual.widgets import Static

from ..feeds import Feed
from ..history import Messages
from .presentation import display_posts, render_reader
from .widgets import History

if TYPE_CHECKING:
    from ..app import TeleLog


def reader(app: TeleLog, *, stay=False):
    rows = app.posts()
    post = app.reading
    title = (
        app.directory.label(post.source)
        if post.source
        else app.directory.alias(app.current) or app.current
    )
    index = rows.index(post) + 1
    app.position.reading = post = rows[index - 1]
    app.query_one("#bar", Static).update(
        app.tr("reader_title", title, post.time, index, len(rows))
    )
    body = render_reader(post, app.directory.label, app.palette)
    app.query_one("#messages", Static).update(body)
    app.query_one("#hint", Static).update(app.hint(app.tr("reader_hint")))
    if not stay:
        app.query_one(History).scroll_home(animate=False)


def paint(app: TeleLog, *, incoming=False, stay=False):
    status = "LIVE" if app.remote and not app.demo else "DEMO"
    rows = app.posts()
    if app.compact_view:
        status += " · " + app.key("compact")
    prefix = (
        f"TeleLog  /  {status}   •   "
        if app.prefs.brand or not app.remote or app.demo
        else ""
    )
    alias = app.directory.alias(app.current)
    title = alias or str(app.current)
    app.query_one("#bar", Static).update(
        f"{prefix}{title}   /   {app.style_mode.value}   •   {len(rows)}"
    )
    view = app.query_one(VerticalScroll)
    if app.remote and app.boundary is None and app.remote.unread.get(app.current):
        app.boundary = (
            app.remote.read_max.get(app.current, 0),
            app.remote.unread[app.current],
        )
    posts = display_posts(
        rows,
        title,
        app.directory.label,
        alias=alias,
        peer=app.directory.chat_key(app.current) if alias else None,
        chat=app.current,
        show_reactions=app.prefs.show_reactions,
    )
    width = max(4, view.scrollable_content_region.width or app.size.width - 4)
    selected = rows.index(app.post) if app.post in rows else len(rows) - 1
    divider = {}
    if app.boundary and not app.style_mode.structured:
        last, count = app.boundary
        for i, message in enumerate(rows):
            if message.id > last and not message.mine:
                divider[i] = app.tr("unread", count)
                break
    messages = app.query_one(Messages)
    messages.show_posts(
        rows,
        posts,
        width,
        app.style_mode,
        app.palette,
        app.compact_view,
        selected if app.compact_view or app.post is not None else None,
        app.expanded,
        divider,
        app.prefs.template,
    )
    if rows and app.post is not None and not incoming and not stay:
        app.call_after_refresh(
            view.scroll_to, y=messages.offsets[selected], animate=False
        )
    if not stay and app.post is None:
        view.scroll_end(animate=False)
    if not app.listing:
        update_chat_hint(app, rows, selected)


def update_chat_hint(app: TeleLog, rows, selected):
    hint = app.chat_hint()
    if app.compact_view and rows:
        hint = (
            app.hint(app.tr("compact_hint"))
            + (app.tr("collapse") if app.expanded else app.tr("expand"))
            + app.hint(app.tr("compact_end"))
        )
    if isinstance(app.current, Feed):
        hint = (
            app.tr("sources_hint" if rows and rows[selected].copies else "source_hint")
            + hint
        )
        if not rows:
            hint = app.tr("empty_feed")
    if rows and rows[selected].attachments:
        hint = app.hint(app.tr("media_hint")) + hint
    widget = app.query_one("#hint", Static)
    widget.display = app.prefs.hints
    if widget.content != hint:
        widget.update(hint)


def reflow(app: TeleLog):
    """Keep the visible post anchored when wrapping or spacing changes."""
    if app.listing or app.reading is not None:
        return
    view = app.query_one(History)
    messages = app.query_one(Messages)
    if not messages.rows:
        app.redraw_chat()
        return
    top = int(view.scroll_y)
    bottom = top >= view.max_scroll_y and app.post is None
    index = max(0, bisect_right(messages.offsets, top) - 1)
    offset = top - messages.offsets[index]
    app.redraw_chat(stay=True)
    if bottom:
        app.call_after_refresh(view.scroll_end, animate=False)
    elif index < len(messages.blocks):
        y = messages.offsets[index] + min(offset, len(messages.blocks[index].lines) - 1)
        app.call_after_refresh(view.scroll_to, y=y, animate=False)
