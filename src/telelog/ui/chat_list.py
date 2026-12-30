"""Full-width and split-pane chat and folder views."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.text import Text
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from ..diagnostics import Diagnostics, record
from ..history import Messages
from ..reactions import ReactionPicker
from ..sidebar import Sidebar
from . import timeline
from .presentation import render_list
from .widgets import JumpToBottom

if TYPE_CHECKING:
    from ..app import TeleLog


def follow_selection(app: TeleLog):
    if app.listing and not app.split:
        view = app.query_one(VerticalScroll)
        y = app.selection + 1
        height = max(1, view.scrollable_content_region.height)
        if y < view.scroll_y or y >= view.scroll_y + height:
            view.scroll_to(y=max(0, y - height // 2), animate=False)


def refresh_chats(app: TeleLog):
    if isinstance(app.screen, (Diagnostics, ReactionPicker)):
        return
    active = app.matches[app.selection] if app.matches else None
    app.show_list(reset=False, active=active)
    app.call_after_refresh(follow_selection, app)


def show(app: TeleLog, reset=True, overview=False, active=None):
    app.position.reading = None
    field = app.query_one(Input)
    field.focus()
    if reset:
        if not app.listing and app.current is not None:
            app.drafts[app.current] = field.value
        field.value = ""
        field.placeholder = "" if app.prefs.prompt else app.tr("search")
    app.query_one(JumpToBottom).display = False
    app.listing = "folders" if overview else "chats"
    if reset:
        record("folder.open", view=app.listing, index=app.folder)
    app.query_one("#reply").display = False
    header, rows, empty = app.directory.list_rows(app.folder, overview)
    app.last_query = app.search_text()
    rows = [row for row in rows if app.last_query in row[1].casefold()]
    app.matches = [row[0] for row in rows]
    if app.last_query:
        empty = app.tr("no_results")
    if reset and active is None:
        active = app.folder if overview else app.current
    if reset or active is not None:
        app.selection = app.matches.index(active) if active in app.matches else 0
    app.query_one("#hint", Static).display = app.prefs.hints
    app.query_one("#hint", Static).update(
        app.hint(app.tr("list_hint") + ("" if overview else app.tr("filter_hint")))
    )
    prefix = (
        "TeleLog  /  DEMO  •  "
        if app.demo
        else "TeleLog  /  "
        if app.prefs.brand
        else ""
    )
    caption = f"{prefix}{header}   •   {len(rows)}"
    if app.split:
        app.query_one(Sidebar).show_rows(header, rows, app.selection, empty)
        if app.current is None:
            app.query_one("#bar", Static).update(caption)
            app.query_one(Messages).update(
                Text(
                    app.tr("split_folders" if overview else "split_empty"),
                    style="dim",
                )
            )
        elif not app.query_one(Messages).blocks:
            timeline.paint(app)
        return
    lines = render_list(
        rows,
        overview=overview,
        selection=app.selection,
        numbers=app.numbers,
        palette=app.palette,
        width=app.size.width,
        feed_count=lambda key: len(
            app.prefs.feeds.get(app.directory.folder_id(key), {})
        ),
        heading=app.tr("folder_header" if overview else "chat_header"),
        empty=empty,
    )
    app.query_one("#bar", Static).update(caption)
    app.query_one("#messages", Static).update(lines)
    if reset:
        app.query_one(VerticalScroll).scroll_home(animate=False)
        app.call_after_refresh(follow_selection, app)


def refresh_sidebar(app: TeleLog):
    if not app.split or app.listing or isinstance(app.screen, ModalScreen):
        return
    header, rows, empty = app.directory.list_rows(app.folder, False)
    selected = next((i for i, row in enumerate(rows) if row[0] == app.current), -1)
    app.query_one(Sidebar).show_rows(header, rows, selected, empty)
