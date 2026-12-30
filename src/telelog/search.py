import asyncio
import re
from dataclasses import replace
from typing import ClassVar

from rich.text import Text
from telethon.errors import RPCError
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from .colors import Scheme
from .diagnostics import record, timed


async def results(remote, chats, sources, query):
    """Merge newest-first search streams without downloading entire histories."""
    if not remote:
        matches = (
            replace(post, source=name)
            for name in sources
            for post in chats[name]
            if query.casefold() in post.body.casefold()
        )
        for post in sorted(matches, key=lambda m: m.time, reverse=True):
            yield post
        return

    limit = asyncio.Semaphore(4)
    streams = {name: remote.search(name, query) for name in sources}
    heads = {}

    async def advance(name):
        async with limit:
            with timed("chat.search_next"):
                item = await anext(streams[name], None)
        if item is None:
            heads.pop(name, None)
        else:
            heads[name] = replace(item, source=name)

    tasks = [asyncio.create_task(advance(name)) for name in streams]
    try:
        await asyncio.gather(*tasks)
        while heads:
            name = max(heads, key=lambda n: (heads[n].time, n))
            yield heads[name]
            await advance(name)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class SearchScreen(ModalScreen):
    BINDINGS: ClassVar = [
        Binding("escape", "dismiss", priority=True),
        Binding("f3", "step(1)", priority=True),
        Binding("shift+f3", "step(-1)", priority=True),
        Binding("pageup", "page(-1)", priority=True),
        Binding("pagedown", "page(1)", priority=True),
    ]
    DEFAULT_CSS = """
    SearchScreen { background: #10161e; }
    SearchScreen.quiet { background: black; color: #c1c1c1; }
    SearchScreen VerticalScroll { height: 1fr; padding: 0 1; }
    SearchScreen Static { height: auto; }
    SearchScreen Input { height: 1; border: none; }
    SearchScreen #search-title { padding: 0 1; color: #98aab9; }
    """

    def __init__(self, sources, initial=""):
        super().__init__()
        self.sources = sources
        self.initial = initial
        self.matches = None
        self.query_text = ""
        self.hits = []
        self.index = -1
        self.busy = False

    def compose(self) -> ComposeResult:
        yield Static(self.app.tr("find_hint"), id="search-title", markup=False)
        with VerticalScroll():
            yield Static("", id="search-body", markup=False)
        yield Input(value=self.initial, placeholder=self.app.tr("find_prompt"))

    def on_mount(self):
        self.set_class(self.app.scheme != Scheme.classic, "quiet")
        self.query_one(Input).focus()
        if self.initial:
            self.start(self.initial)

    def on_input_submitted(self, event: Input.Submitted):
        event.stop()
        term = event.value.strip()
        if term:
            self.start(term)

    def start(self, term):
        record("chat.search")
        self.query_text = term
        self.hits = []
        self.index = -1
        self.matches = results(self.app.remote, self.app.chats, self.sources, term)
        self.busy = False
        self.query_one("#search-body", Static).update("")
        self.action_step(1)

    def action_page(self, direction):
        view = self.query_one(VerticalScroll)
        if direction < 0:
            view.scroll_page_up()
        else:
            view.scroll_page_down()

    def status(self, text):
        self.query_one("#search-title", Static).update(
            text + "   " + self.app.tr("find_hint")
        )

    def action_step(self, step):
        if (
            self.busy
            or not self.query_text
            or self.query_one(Input).value.strip() != self.query_text
        ):
            return
        target = self.index + step
        if target < 0:
            self.status(self.app.tr("find_first"))
            return
        self.busy = True
        self.status(self.app.tr("loading"))
        self.run_worker(
            self.show_hit(target, self.matches), group="find", exclusive=True
        )

    async def show_hit(self, target, stream):
        try:
            if target == len(self.hits):
                hit = await anext(stream, None)
                if not hit:
                    self.status(self.app.tr("no_more" if self.hits else "no_results"))
                    return
                self.hits.append(hit)
            hit = self.hits[target]
            if self.app.remote:
                with timed("chat.context"):
                    rows = await self.app.remote.context(hit.source, hit.id)
                rows = [post for post in rows if post.id != hit.id] + [hit]
                rows.sort(key=lambda post: post.id)
            else:
                rows = self.app.chats[hit.source]
                pos = rows.index(replace(hit, source=None))
                rows = rows[max(0, pos - 10) : pos + 11]
            if self.matches is not stream:
                return
            self.index = target
            self.status(f"{target + 1} · {self.app.directory.label(hit.source)}")
            self.draw_context(rows, hit)
        except (OSError, ValueError, RuntimeError, RPCError) as exc:
            self.status(self.app.tr("find_error", type(exc).__name__))
        finally:
            if self.matches is stream:
                self.busy = False

    def draw_context(self, rows, hit):
        view = self.query_one(VerticalScroll)
        width = max(1, view.scrollable_content_region.width)
        text = Text()
        palette = self.app.palette
        pattern = re.compile(re.escape(self.query_text), re.IGNORECASE)
        y = 0
        for post in rows:
            selected = (
                post is hit if self.app.remote else post == replace(hit, source=None)
            )
            line = Text(f"{post.time:%Y-%m-%d %H:%M} ", style=palette.muted)
            line.append(post.sender + ": ", palette.sender)
            body = Text(post.display_body(), style="default")
            if selected:
                line.stylize(f"on {palette.post}")
                body.stylize(f"on {palette.post}")
                match = pattern.search(body.plain)
                body.highlight_regex(pattern, style="bold black on #ffd866")
                before = text + line + body[: match.start() if match else 0]
                y = max(0, len(before.wrap(self.app.console, width)) - 2)
            line.append(body)
            text.append(line)
            text.append("\n\n")
        self.query_one("#search-body", Static).update(text)
        self.call_after_refresh(view.scroll_to, y=y, animate=False)
