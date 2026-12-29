import asyncio
import logging
import os
import shutil
import subprocess
import sys
from bisect import bisect_right
from dataclasses import replace
from datetime import datetime
from getpass import getpass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Annotated

import typer
from rich.text import Text
from telethon.errors import RPCError
from textual import events
from textual.app import App, ComposeResult
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static
from textual.worker import WorkerFailed

from .colors import PALETTES, Scheme, validate_colors
from .demo import Demo, DemoPreferences
from .diagnostics import Diagnostics, failure, journal, record, timed
from .editing import MessageDialog
from .feeds import Feed, timeline, update_options, validate_feeds
from .history import Messages
from .i18n import LANGUAGES, error_text, startup_text
from .media import Gallery, demo_photo, open_file
from .model import Message, demo_chats, group_posts
from .modes import DEFAULT_TEMPLATE, Mode, template_parts
from .preferences import Preferences
from .privacy import MAX_DELAY, MODES, Privacy
from .reactions import EMOJI, ReactionPicker
from .search import SearchScreen
from .settings import SettingsServer
from .shortcuts import ACTIONS, bindings, key_label
from .sidebar import Sidebar
from .startup import Start
from .telegram import Telegram, UnsupportedReactions, client_for_user
from .upload import UploadDialog

try:
    VERSION = version("telelog")
except PackageNotFoundError:
    VERSION = "unknown"


DOWNLOAD_IDLE_SECONDS = 60


class CommandInput(Input):
    async def on_key(self, event):
        name = self.app.shortcuts.get(event.key)
        if not name or (self.value and event.key in ("left", "right")):
            return
        event.stop()
        event.prevent_default()
        if event.key == "left" and name == "browse" and self.app.reading is not None:
            self.app.close_reader()
            return
        with timed("ui.action", action=name):
            await self.app.run_action(ACTIONS[name][0])


class JumpToBottom(Static):
    DEFAULT_CSS = """
    JumpToBottom { display: none; height: 1; text-align:center; color:#a4e9ef; background:#193347; }
    Screen.quiet JumpToBottom {color:#b5aa95; background:#171717;}
    """

    def on_click(self):
        self.app.action_bottom()


class History(VerticalScroll, can_focus=False):
    """Keep keyboard input in the command field while scrolling."""

    def on_mouse_scroll_up(self):
        if self.scroll_y <= 1 and not self.app.listing:
            self.app.load_history(older=True)


MIN_SPLIT_WIDTH = 90


class Panes(Horizontal):
    def on_resize(self, event):
        if self.app.split != (
            self.app.prefs.split and event.size.width >= MIN_SPLIT_WIDTH
        ):
            self.app.call_after_refresh(self.app.apply_panes)


class TeleLog(App):
    CSS = """
    Screen { background: #10161e; }
    #bar { background: #193347; color: #a4e9ef; padding: 0 1; }
    #panes {height: 1fr;}
    #history { width: 1fr; height: 1fr; padding: 1; scrollbar-gutter: stable; }
    #hint { color: #99aebf; padding: 0 1; }
    #command { height: 1; }
    #reply { height: 1; padding: 0 1; text-wrap: nowrap; text-overflow: ellipsis; }
    #prompt { width: 2; padding-left: 1; color: #929292; }
    Input { width: 1fr; border: none; height: 1; background: #192633; }
    Input:focus { border: none; }
    Screen.quiet { background: #000000; color: #c1c1c1; background-tint: transparent; }
    Screen.quiet #bar, Screen.quiet #hint { background: #000000; color: #929292; }
    Screen.quiet Input, Screen.quiet Input:focus {
        background: #000000; color: #c1c1c1; background-tint: transparent;
    }
    Screen.quiet Input > .input--placeholder { color: #818181; }
    Screen.quiet #history {
        scrollbar-background: #000000; scrollbar-color: #333333;
        scrollbar-background-hover: #000000; scrollbar-color-hover: #555555;
    }
    """

    def __init__(
        self,
        mode: Mode | None = None,
        remote: Telegram | Demo | None = None,
        start: Start | None = None,
        scheme: Scheme | None = None,
        prefs: Preferences | None = None,
    ):
        super().__init__()
        self.privacy = Privacy(self)
        self.demo = isinstance(remote, Demo)
        self.demo_timer = None
        self.prefs = prefs or (DemoPreferences() if self.demo else Preferences())
        self.shortcuts = bindings(self.prefs.shortcuts)
        self.keys = (
            {name: str(peer) for peer, name in remote.names.items()} if remote else {}
        )
        self.scheme = scheme or self.prefs.theme
        self.settings_server = SettingsServer(self)
        self.media_temp = None
        self.transfer = ""
        self.opening = None
        self.remote = remote
        if remote:
            remote.translate = self.tr
        self.chats = {name: [] for name in remote.peers} if remote else demo_chats()
        self.folders = (
            remote.folders
            if remote
            else [
                ("Все", list(self.chats)),
                ("Работа", ["backend", "coffee"]),
                ("Личные", ["alex", "saved"]),
            ]
        )
        self.folder = 0
        self.feed_limit = asyncio.Semaphore(4)
        self.chat_by_key = {self.chat_key(name): name for name in self.chats}
        self.numbers = {name: str(i) for i, name in enumerate(self.chats)}
        self.loaded = set()
        self.stale = set()
        self.loading = set()
        self.exhausted = set()
        self.acknowledging = {}
        self.reading = None
        self.boundary = None
        self.split = False
        self.listing = False
        self.start_screen = start
        self.current = (
            next(iter(self.chats))
            if start is None
            else ("saved" if start == Start.saved else None)
        )
        self.style_mode = mode or (
            self.prefs.mode if self.prefs.remember else Mode.docker
        )
        self.drafts = {}
        self.replies = {}
        self.reacting = set()
        self.compact = self.prefs.compact and self.prefs.remember
        self.post = None
        self.expanded = False

    def tr(self, key, *args):
        return self.prefs.tr(key, *args)

    def folder_title(self, index):
        if getattr(self.remote, "archived", None) and index == len(self.folders) - 1:
            return self.tr("archive")
        if index == 0:
            return self.tr("all")
        if not self.remote and index in (1, 2):
            return self.tr("work" if index == 1 else "personal")
        return self.folders[index][0]

    @property
    def placeholder(self):
        return "" if self.prefs.prompt else self.tr("prompt")

    def chat_key(self, name):
        if self.remote and name == "saved":
            return "saved"
        return self.keys[name] if self.remote else f"demo:{name}"

    def folder_id(self, index):
        if not self.remote or self.demo:
            return f"demo:{index}"
        folder_ids = getattr(self.remote, "folder_ids", range(len(self.folders)))
        return f"live:{self.keys.get('saved', 'saved')}:{folder_ids[index]}"

    @property
    def folder_key(self):
        return self.folder_id(self.folder)

    @property
    def selected_folder(self):
        if self.listing == "folders" and self.matches:
            return self.matches[self.selection]
        return self.folder

    def sources(self, feed):
        ids = self.prefs.feeds.get(feed.folder, {}).get(feed.title, [])
        archived = getattr(self.remote, "archived", set())
        return [
            self.chat_by_key[key]
            for key in ids
            if key in self.chat_by_key
            and (self.chat_by_key[key] in archived) == feed.folder.endswith(":archive")
        ]

    def showing(self, name):
        return self.current == name or (
            isinstance(self.current, Feed) and name in self.sources(self.current)
        )

    def label(self, name):
        return self.alias(name) or (
            name.partition(" · ")[2]
            if self.remote and not self.demo and name != "saved"
            else name
        )

    def dedup_enabled(self):
        return isinstance(
            self.current, Feed
        ) and self.current.title in self.prefs.feed_dedup.get(self.current.folder, [])

    def media_dedup_enabled(self):
        return isinstance(
            self.current, Feed
        ) and self.current.title in self.prefs.feed_media_dedup.get(
            self.current.folder, []
        )

    def save_feeds(self, folder, feeds, receipts=None, dedup=None, media_dedup=None):
        created = [
            title for title in feeds if title not in self.prefs.feeds.get(folder, {})
        ]
        updated = self.prefs.feeds | {folder: feeds}
        validate_feeds(updated)
        was_grouped = self.dedup_enabled(), self.media_dedup_enabled()
        prefs = replace(
            self.prefs,
            feeds=updated,
            feed_receipts=update_options(
                updated, folder, self.prefs.feed_receipts, receipts
            ),
            feed_media_dedup=update_options(
                updated, folder, self.prefs.feed_media_dedup, media_dedup
            ),
            feed_dedup=update_options(updated, folder, self.prefs.feed_dedup, dedup),
        )
        prefs.save()
        record("feed.saved", count=len(feeds))
        members_changed = isinstance(self.current, Feed) and (
            self.prefs.feeds.get(folder, {}).get(self.current.title)
            != feeds.get(self.current.title)
        )
        self.prefs = prefs
        if (
            isinstance(self.current, Feed)
            and self.current.folder == folder
            and self.current.title not in feeds
        ):
            self.current = None
            self.show_list()
            return
        if (
            isinstance(self.current, Feed)
            and self.current.folder == folder
            and (
                members_changed
                or was_grouped != (self.dedup_enabled(), self.media_dedup_enabled())
            )
        ):
            if members_changed:
                self.post = self.reading = None
                self.expanded = False
            else:
                self.refresh_group_selection()
            if not self.listing:
                if self.reading:
                    self.draw_reader()
                else:
                    self.redraw_chat()
                if members_changed:
                    self.load_history()
        self.refresh_sidebar()
        if self.listing == "folders":
            self.show_list(reset=False, overview=True)
        elif self.listing == "chats":
            if created and folder == self.folder_key and not self.search_text():
                self.show_list(reset=False, active=Feed(folder, created[0]))
                self.call_after_refresh(self.follow_selection)
            else:
                self.refresh_chats()

    def feed_command(self, args):
        if (
            len(args) == 2
            and args[0] in ("read", "dedup", "media")
            and args[1] in ("on", "off")
        ):
            if self.listing or not isinstance(self.current, Feed):
                self.notify(self.tr("open_feed"))
                return
            folder, title = self.current.folder, self.current.title
            option, settings = {
                "read": ("receipts", self.prefs.feed_receipts),
                "dedup": ("dedup", self.prefs.feed_dedup),
                "media": ("media_dedup", self.prefs.feed_media_dedup),
            }[args[0]]
            enabled = set(settings.get(folder, []))
            if args[1] == "on":
                enabled.add(title)
            else:
                enabled.discard(title)
            try:
                self.save_feeds(
                    folder, self.prefs.feeds[folder], **{option: sorted(enabled)}
                )
            except OSError:
                self.notify(self.tr("save_error"), severity="error")
                return
            self.notify(self.tr(f"{option}_{args[1]}"))
            return
        folder = self.selected_folder
        key_folder = self.folder_id(folder)
        feeds = self.prefs.feeds.get(key_folder, {}).copy()
        if args == ["list"]:
            self.folder = folder
            self.show_list(
                active=Feed(key_folder, next(iter(feeds))) if feeds else None
            )
            return
        if len(args) < 2:
            self.notify(self.tr("feed_usage"))
            return
        action, title = args[0], " ".join(args[1:])
        if action == "new" and title not in feeds:
            feeds[title] = []
        elif title not in feeds:
            self.notify(self.tr("missing_feed"))
            return
        elif action == "open":
            self.folder = folder
            self.switch(Feed(key_folder, title))
            return
        elif action == "delete":
            del feeds[title]
        elif action in ("add", "remove"):
            if self.listing or self.current not in self.folders[self.folder][1]:
                self.notify(self.tr("open_source"))
                return
            key = self.chat_key(self.current)
            ids = [item for item in feeds[title] if item != key]
            feeds[title] = ids + [key] if action == "add" else ids
        else:
            self.notify(self.tr("invalid_feed"))
            return
        try:
            self.save_feeds(key_folder, feeds)
        except (ValueError, OSError) as exc:
            self.notify(error_text(exc, self.tr), severity="error")
            return
        self.notify(self.tr("feeds_updated", title))

    def alias(self, name):
        if isinstance(name, Feed):
            return None
        return self.prefs.aliases.get(self.chat_key(name))

    def persist(self):
        try:
            self.prefs.save()
        except OSError as exc:
            failure("config.save_failed", exc)
            self.notify(self.tr("settings_error"), severity="error")

    def refresh_view(self):
        self.query_one("#prompt").display = self.prefs.prompt
        if self.listing:
            self.show_list(overview=self.listing == "folders")
        else:
            self.query_one(Input).placeholder = self.placeholder
            self.redraw_chat()

    def _handle_exception(self, error):
        failure(
            "app.unhandled", error.error if isinstance(error, WorkerFailed) else error
        )
        super()._handle_exception(error)

    def log_command(self, value):
        match value.split():
            case [":logs", "clear"]:
                try:
                    journal.clear()
                except OSError:
                    self.notify(self.tr("log_clear_error"), severity="error")
                else:
                    self.notify(self.tr("log_cleared"))
            case [":logs"]:
                self.show_logs()
            case [":logs", level] if level.upper() in (
                "DEBUG",
                "INFO",
                "WARNING",
                "ERROR",
            ):
                self.show_logs(getattr(logging, level.upper()))
            case [":debug", state] if state in ("on", "off"):
                prefs = replace(
                    self.prefs,
                    log_level="DEBUG" if state == "on" else "INFO",
                    log_enabled=True if state == "on" else self.prefs.log_enabled,
                )
                try:
                    prefs.save()
                except OSError:
                    self.notify(self.tr("settings_error"), severity="error")
                    return
                self.prefs = prefs
                journal.configure(prefs, self.demo)
                record("config.logging", threshold=prefs.log_level)
                self.notify(self.tr("log_level", prefs.log_level))
            case _:
                self.notify(":logs [debug|info|warning|error|clear]   :debug on|off")

    def show_logs(self, minimum=logging.DEBUG):
        def restore(_):
            self.sync_panes()
            self.refresh_sidebar()
            if self.listing == "chats":
                self.refresh_chats()
            elif self.listing == "folders":
                self.show_list(reset=False, overview=True)
            elif self.reading is None:
                self.redraw_chat(stay=True)

        self.push_screen(Diagnostics(minimum), restore)

    def action_find(self, initial=""):
        if self.listing or self.current is None:
            self.notify(self.tr("find_chat"))
            return
        sources = (
            self.sources(self.current)
            if isinstance(self.current, Feed)
            else [self.current]
        )
        y = self.query_one(History).scroll_y

        def restore(_):
            self.sync_panes()
            self.refresh_sidebar()
            if self.reading is None:
                self.redraw_chat(stay=True)
            self.call_after_refresh(
                self.query_one(History).scroll_to, y=y, animate=False
            )

        self.push_screen(SearchScreen(sources, initial), restore)

    def action_unread(self):
        if self.listing != "chats":
            return
        self.prefs.unread_only = not self.prefs.unread_only
        self.persist()
        self.refresh_chats()

    async def action_settings(self):
        try:
            url = await self.settings_server.start()
        except OSError:
            self.notify(self.tr("server_error"), severity="error")
            return
        self.run_worker(self.settings_server.open_browser(url))

    def apply_settings(self, prefs, scheme, mode, compact):
        old = self.prefs
        self.prefs = prefs
        if (old.hide_mode, old.hide_delay) != (prefs.hide_mode, prefs.hide_delay):
            self.privacy.configure()
        self.sync_panes()
        journal.configure(prefs, self.demo)
        record("config.applied", theme=scheme.value, mode=mode.value)
        self.scheme = scheme
        self.shortcuts = bindings(prefs.shortcuts)
        if (mode, compact) != (self.style_mode, self.compact):
            self.expanded = False
        self.style_mode, self.compact = mode, compact
        self.apply_scheme()
        self.update_reply()
        self.query_one("#prompt").display = prefs.prompt
        self.query_one("#hint").display = prefs.hints
        field = self.query_one(Input)
        if self.listing:
            field.placeholder = "" if prefs.prompt else self.tr("search")
            if self.listing == "chats":
                self.refresh_chats()
            else:
                self.show_list(reset=False, overview=True)
        else:
            field.placeholder = self.placeholder
            if self.reading is not None:
                self.refresh_sidebar()
                self.draw_reader(stay=True)
            else:
                self.reformat_history()

    def key(self, name):
        return key_label(self.shortcuts, name)

    def hint(self, template):
        return template.format_map({name: self.key(name) for name in ACTIONS})

    def bind_shortcut(self, name, keys):
        overrides = self.prefs.shortcuts | {name: keys.lower()}
        try:
            self.shortcuts = bindings(overrides)
        except ValueError as exc:
            self.query_one("#hint", Static).update(error_text(exc, self.tr))
            return
        self.prefs.shortcuts = overrides
        self.persist()
        self.refresh_view()

    def chat_hint(self):
        return self.hint(self.tr("chat_hint"))

    def compose(self) -> ComposeResult:
        yield Static(id="bar", markup=False)
        with Panes(id="panes"):
            yield Sidebar()
            with History(id="history"):
                yield Messages()
        yield JumpToBottom(markup=False)
        yield Static(id="transfer", markup=False)
        yield Static(self.chat_hint(), id="hint", markup=False)
        yield Static(id="reply", markup=False)
        with Horizontal(id="command"):
            yield Static("❯", id="prompt")
            yield CommandInput(placeholder=self.placeholder)

    @property
    def palette(self):
        return PALETTES[self.scheme]._replace(**self.prefs.colors.get(self.scheme, {}))

    def apply_scheme(self):
        self.screen.set_class(self.scheme != Scheme.classic, "quiet")

    def sync_panes(self):
        self.split = self.prefs.split and self.size.width >= MIN_SPLIT_WIDTH
        self.query_one(Sidebar).display = self.split

    def action_split(self):
        self.prefs.split = not self.prefs.split
        self.persist()
        self.apply_panes()
        if self.prefs.split and not self.split:
            self.notify(self.tr("split_narrow"))

    def apply_panes(self):
        if isinstance(self.screen, ModalScreen):
            return
        self.sync_panes()
        if self.listing:
            self.show_list(reset=False, overview=self.listing == "folders")
        elif self.reading is not None:
            self.refresh_sidebar()
        else:
            self.reformat_history()

    def copy_to_clipboard(self, text):
        # VTE terminals may ignore OSC 52. Use the local desktop clipboard when available.
        if not self.is_headless and not os.environ.get("SSH_CONNECTION"):
            for display, command in (
                ("WAYLAND_DISPLAY", ["wl-copy"]),
                ("DISPLAY", ["xclip", "-selection", "clipboard"]),
            ):
                if os.environ.get(display) and shutil.which(command[0]):
                    try:
                        subprocess.run(
                            command,
                            input=text.encode(),
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=1,
                            check=True,
                        )
                    except (OSError, subprocess.SubprocessError):
                        continue
                    self._clipboard = text
                    return
        super().copy_to_clipboard(text)

    def _display(self, screen, renderable):
        # Cover the final terminal output, including modals, toasts and partial redraws.
        if self.privacy.mode:
            renderable = self.privacy.frame()
        super()._display(screen, renderable)

    async def on_event(self, event):
        if (
            isinstance(event, (events.InputEvent, events.Paste))
            and not event.is_forwarded
        ):
            if isinstance(event, events.Key) and (
                self.shortcuts.get(event.key) == "hide"
                or (
                    self.privacy.mode
                    and event.key == "escape"
                    and "hide" not in self.shortcuts.values()
                )
            ):
                self.privacy.toggle()
                return
            if self.privacy.mode:
                return
        await super().on_event(event)

    def on_mount(self):
        self.watch(self, "app_focus", self.privacy.configure)
        self.sync_panes()
        journal.configure(self.prefs, self.demo)
        record(
            "session.start",
            version=VERSION,
            platform=sys.platform,
            folders=len(self.folders),
            chats=len(self.chats),
            mode="live" if self.remote and not self.demo else "demo",
        )
        self.query_one("#transfer").display = False
        self.query_one("#reply").display = False
        self.query_one("#prompt").display = self.prefs.prompt
        self.apply_scheme()
        self.query_one(Input).focus()
        if self.remote and not self.demo:
            self.listener = self.remote.listen(
                self.receive, self.read_update, self.reconnect, self.reaction_update
            )
        if self.remote:
            self.watch(self.query_one(History), "scroll_y", self.scrolled, init=False)
        if self.current is None:
            self.show_list(overview=self.start_screen == Start.folders)
        else:
            self.redraw_chat()
            self.load_history()

    def demo_incoming(self):
        if isinstance(self.current, Feed):
            names = self.sources(self.current)
        elif self.listing:
            names = self.folders[self.selected_folder][1]
        else:
            names = [self.current]
        names = [name for name in names if name and name != "saved"]
        if names:
            name = names[self.remote.sequence % len(names)]
            self.receive(name, self.remote.incoming(name))
        else:
            self.notify(self.tr("demo_empty"))

    def demo_command(self, args):
        if args == ["next"]:
            self.demo_incoming()
        elif args == ["auto"]:
            if self.demo_timer is None:
                self.demo_timer = self.set_interval(8, self.demo_incoming)
            self.notify(self.tr("demo_auto"))
        elif args == ["stop"]:
            if self.demo_timer:
                self.demo_timer.stop()
                self.demo_timer = None
            self.notify(self.tr("demo_stop"))
        elif args == ["sync"]:
            self.reconnect()
        else:
            self.notify(":demo next | auto | stop | sync")

    async def on_unmount(self):
        record("session.stop")
        await self.settings_server.close()
        if self.demo:
            await self.remote.stop_video()
            if self.remote.upload_dir:
                self.remote.upload_dir.cleanup()
        if self.media_temp:
            self.media_temp.cleanup()
        if self.remote and hasattr(self, "listener"):
            self.remote.client.on_reconnected = None
            for handler in self.listener:
                self.remote.client.remove_event_handler(handler)

    def refresh_group_selection(self):
        rows = self.posts()
        for attr in ("post", "reading", "feed_post"):
            old = getattr(self, attr, None)
            if old and old.source:
                match = next(
                    (row for row in rows if old == row or old in row.copies), None
                )
                if match:
                    setattr(self, attr, match)

    def merge(self, name, messages):
        indexed = {m.id: m for m in self.chats[name]}
        indexed.update({m.id: m for m in messages})
        self.chats[name] = sorted(indexed.values(), key=lambda m: m.id)
        if (
            self.showing(name)
            and (self.dedup_enabled() or self.media_dedup_enabled())
            and (self.post or self.reading)
        ):
            previous = self.reading
            self.refresh_group_selection()
            if (
                previous
                and (previous != self.reading or previous.copies != self.reading.copies)
                and not isinstance(self.screen, ModalScreen)
            ):
                self.draw_reader(stay=True)
        if self.showing(name) and any(m.album for m in messages):
            albums = {
                m.album: m for m in self.posts() if m.album and m.source in (None, name)
            }
            for attr in ("post", "reading", "feed_post"):
                previous = getattr(self, attr, None)
                if (
                    previous
                    and previous.source in (None, name)
                    and previous.album in albums
                ):
                    setattr(self, attr, albums[previous.album])

    def reconnect(self):
        record("auth.reconnected")

        async def sync():
            try:
                with timed("folder.refresh"):
                    await self.remote.refresh_counts(self.read_update)
                self.stale.update(self.loaded)
                self.exhausted.clear()
                if not self.listing and self.at_end():
                    self.load_history()
            except (OSError, ValueError, RuntimeError, RPCError):
                self.notify(self.tr("counts_error"), severity="warning")

        self.run_worker(sync(), group="reconnect", exclusive=True)

    def read_update(self, name, max_id, count):
        record("chat.read_update", level=logging.DEBUG, remaining=count)
        if max_id < self.remote.read_max.get(name, 0):
            return
        self.remote.read_max[name] = max_id
        self.remote.unread[name] = count
        self.refresh_sidebar()
        if self.listing == "chats" and name in self.folders[self.folder][1]:
            self.refresh_chats()

    def acknowledge_feed_post(self, post):
        feed = self.current
        if not isinstance(feed, Feed) or feed.title not in self.prefs.feed_receipts.get(
            feed.folder, []
        ):
            return
        limit = max([post.id, *(item.message_id for item in post.attachments)])
        self.acknowledge(post.source, limit)

    def acknowledge(self, name=None, limit=None):
        if self.privacy.mode:
            return
        if name is None:
            name = self.current
        if (
            not self.remote
            or self.listing
            or name == "saved"
            or name not in self.loaded
            or not self.chats[name]
            or not self.remote.unread.get(name)
        ):
            return
        if name in self.stale:
            self.load_history()
            return
        if limit is None:
            limit = self.chats[name][-1].id
        if limit <= self.remote.read_max.get(name, 0):
            return
        # Serialize read receipts per source while the reader moves between posts.
        if name in self.acknowledging:
            self.acknowledging[name] = max(limit, self.acknowledging[name])
            return
        self.acknowledging[name] = limit

        async def send():
            try:
                while self.acknowledging[name] > self.remote.read_max.get(name, 0):
                    target = self.acknowledging[name]
                    with timed("chat.acknowledge"):
                        await self.remote.acknowledge(name, target)
                    if self.remote.read_max.get(name, 0) < target:
                        remaining = sum(
                            m.id > target and not m.mine for m in self.chats[name]
                        )
                        self.read_update(name, target, remaining)
            except (OSError, ValueError, RuntimeError, RPCError):
                self.notify(self.tr("read_error"), severity="warning")
                return
            finally:
                self.acknowledging.pop(name, None)
            if name == self.current and self.at_end():
                self.acknowledge()

        self.run_worker(send())

    def at_end(self):
        if (
            self.privacy.mode
            or self.reading is not None
            or isinstance(self.screen, ModalScreen)
        ):
            return False
        view = self.query_one(History)
        return view.scroll_y >= view.max_scroll_y and not (
            self.compact_view and self.post is not None
        )

    def scrolled(self, old, new):
        if (
            isinstance(self.screen, (SearchScreen, Diagnostics, ReactionPicker))
            or self.reading is not None
            or self.listing
            or not self.current
        ):
            return
        if new < old and new <= 1:
            self.load_history(older=True)
        elif new > old and self.at_end():
            self.query_one(JumpToBottom).display = False
            self.acknowledge()

    def receive(self, name, message):
        record("chat.received", level=logging.DEBUG, index=self.numbers.get(name))
        if any(m.id == message.id for m in self.chats[name]):
            return
        self.merge(name, [message])
        if (
            name != "saved"
            and not message.mine
            and message.id > self.remote.read_max.get(name, 0)
        ):
            self.remote.unread[name] += 1
        if self.listing == "chats" and name in self.folders[self.folder][1]:
            self.refresh_chats()
        if (
            self.split
            and self.listing
            and self.current is not None
            and self.showing(name)
            and not isinstance(self.screen, (Diagnostics, ReactionPicker))
        ):
            self.paint_chat(incoming=True, stay=True)
        elif not self.listing and self.showing(name):
            if self.reading is not None or isinstance(self.screen, ModalScreen):
                return
            follow = self.at_end()
            if follow:
                self.post = None
            elif not message.mine:
                jump = self.query_one(JumpToBottom)
                jump.update(self.tr("jump_new", self.key("bottom")))
                jump.display = True
            self.redraw_chat(incoming=True, stay=not follow)
            if follow:
                self.acknowledge()
        else:
            self.refresh_sidebar()

    def restore_position(self, name, height, y):
        if self.current == name and not self.listing:
            view = self.query_one(History)
            view.scroll_to(y=y + view.virtual_size.height - height, animate=False)

    def load_history(self, older=False):
        if isinstance(self.current, Feed):
            if not self.remote:
                return
            sources = self.sources(self.current)
            if older:
                pending = [n for n in sources if n not in self.exhausted]
                if not pending:
                    self.notify(self.tr("no_more"))
                    return
                if all(self.chats[n] for n in pending):
                    latest = max(self.chats[n][0].time for n in pending)
                    pending = [n for n in pending if self.chats[n][0].time == latest]
                sources = pending
            for name in sources:
                self.load_source(name, older)
        else:
            self.load_source(self.current, older)

    def load_source(self, name, older):
        if (
            self.reading is not None
            or not self.remote
            or self.listing
            or not name
            or name in self.loading
        ):
            return
        if not older and name in self.loaded and name not in self.stale:
            self.acknowledge()
            return
        if older and name in self.exhausted:
            return
        offset = (
            self.chats[name][0].id
            if older and name in self.loaded and self.chats[name]
            else 0
        )
        self.loading.add(name)

        async def fetch():
            try:
                async with self.feed_limit:
                    with timed(
                        "chat.history", older=older, index=self.numbers.get(name)
                    ):
                        rows = await self.remote.history(name, offset)
                    record("chat.loaded", level=logging.DEBUG, count=len(rows))
            except (OSError, ValueError, RuntimeError, RPCError) as exc:
                self.notify(
                    self.tr("history_error", type(exc).__name__),
                    severity="warning",
                )
                return
            finally:
                self.loading.discard(name)
            if not rows:
                self.exhausted.add(name)
            if offset and not any(m.id < offset for m in rows):
                self.exhausted.add(name)
                if name == self.current and not self.listing:
                    self.notify(self.tr("no_more"))
                return
            if (
                not offset
                and rows
                and self.chats[name]
                and self.chats[name][-1].id < min(m.id for m in rows)
            ):
                self.chats[name].clear()
            self.merge(name, rows)
            self.loaded.add(name)
            if not offset:
                self.stale.discard(name)
            if (
                self.split
                and self.listing
                and self.showing(name)
                and not isinstance(self.screen, (Diagnostics, ReactionPicker))
            ):
                self.paint_chat(stay=bool(offset))
            if (
                not self.showing(name)
                or self.listing
                or self.reading is not None
                or isinstance(self.screen, ModalScreen)
            ):
                return
            view = self.query_one(History)
            height, y = view.virtual_size.height, view.scroll_y
            self.redraw_chat(stay=bool(offset))
            if offset:
                self.call_after_refresh(self.restore_position, self.current, height, y)
            else:
                self.acknowledge()

        if not offset:
            self.query_one("#hint", Static).update(self.tr("loading_history"))
        self.run_worker(fetch())

    def action_folder(self, step):
        self.folder = (self.folder + step) % len(self.folders)
        self.show_list()

    def action_browse(self):
        self.show_list(overview=self.listing == "chats")

    def posts(self):
        if isinstance(self.current, Feed):
            with timed("feed.timeline"):
                return timeline(
                    self.chats,
                    self.sources(self.current),
                    self.dedup_enabled(),
                    self.media_dedup_enabled(),
                )
        return group_posts(self.chats.get(self.current, []))

    def selected_items(self):
        rows = self.posts()
        if self.listing or not rows:
            return ()
        selected = self.reading or self.post or rows[-1]
        return selected.attachments

    def update_transfer(self, text):
        self.transfer = text
        for screen in self.screen_stack:
            for widget in screen.query("#transfer"):
                widget.update(text)
                widget.display = bool(text)

    def download_progress(self, done, total):
        progress = self.tr("size", done / 1000000.0)
        if total:
            progress = self.tr(
                "progress", done * 100 // total, done / 1000000.0, total / 1000000.0
            )
        self.update_transfer(self.tr("download", progress))

    async def download_item(self, name, item, preview, progress=None):
        if self.media_temp is None:
            self.media_temp = TemporaryDirectory(prefix="telelog-")
        path = (
            Path(self.media_temp.name)
            / f"{self.numbers[name]}-{item.message_id}-{int(preview)}{item.suffix}"
        )
        if not path.exists():
            with NamedTemporaryFile(
                dir=path.parent, suffix=".part", delete=False
            ) as tmp:
                partial = Path(tmp.name)
            received = 0
            try:
                if self.remote:
                    loop = asyncio.get_running_loop()
                    async with asyncio.timeout(DOWNLOAD_IDLE_SECONDS) as timer:

                        def advance(done, total):
                            nonlocal received
                            if done > received:
                                if not received:
                                    record(
                                        "attachment.first_bytes",
                                        kind=item.kind,
                                        preview=preview,
                                    )
                                received = done
                                timer.reschedule(loop.time() + DOWNLOAD_IDLE_SECONDS)
                            if progress:
                                progress(done, total)

                        with timed("attachment.fetch", kind=item.kind, preview=preview):
                            await self.remote.download(
                                name, item, partial, preview, advance
                            )
                else:
                    demo_photo(partial, item.message_id)
                partial.replace(path)
            except TimeoutError:
                record(
                    "attachment.timeout",
                    level=logging.WARNING,
                    kind=item.kind,
                    received=received,
                )
                raise
            finally:
                partial.unlink(missing_ok=True)
        return path

    def action_preview(self, *, zoom=False):
        record("attachment.preview")
        items = self.selected_items()
        if not items:
            self.notify(self.tr("no_media"))
            return
        name = (self.reading or self.post or self.posts()[-1]).source or self.current

        async def download(item, preview):
            return await self.download_item(name, item, preview)

        def restore(_):
            self.sync_panes()
            self.refresh_sidebar()
            if self.reading is None:
                self.redraw_chat(incoming=True, stay=True)

        self.push_screen(Gallery(items, download, name, zoom=zoom), restore)

    def open_item(self, item, *, stream=True, source=None):
        record("attachment.open", kind=item.kind, stream=stream)
        if not item.suffix:
            record("attachment.unsupported", level=logging.WARNING)
            self.notify(self.tr("unsupported"), severity="warning")
            return
        name = source or self.current
        if isinstance(name, Feed):
            name = (self.reading or self.post or self.posts()[-1]).source

        if self.opening is not None:
            record("attachment.busy", level=logging.WARNING)
            self.notify(
                self.tr("downloading")
                if self.opening == (name, item)
                else self.tr("busy")
            )
            return
        self.opening = (name, item)
        self.update_transfer(self.tr("download_start"))

        async def launch():
            failed = False
            try:
                if stream and item.kind == "VIDEO" and self.remote:
                    self.update_transfer(self.tr("stream_start"))

                    def report_error():
                        nonlocal failed
                        failed = True
                        record("stream.failed", level=logging.ERROR)
                        self.notify(
                            self.tr("stream_error"),
                            severity="warning",
                            timeout=12,
                        )

                    if await self.remote.stream_video(name, item, report_error):
                        if not failed:
                            record("stream.handoff")
                            self.notify(self.tr("stream_handoff"), timeout=4)
                        return
                    record("stream.fallback", level=logging.WARNING)
                    self.notify(self.tr("no_player"))
                record("attachment.download")
                self.update_transfer(self.tr("download_start"))
                path = await self.download_item(
                    name, item, False, self.download_progress
                )
                record("attachment.ready")
                self.update_transfer(self.tr("launch"))
                await open_file(path)
                record("attachment.handoff")
            except asyncio.CancelledError:
                record("attachment.cancelled")
                raise
            except TimeoutError:
                self.notify(self.tr("download_timeout"), severity="warning", timeout=10)
            except (OSError, ValueError, RuntimeError, RPCError) as exc:
                record(
                    "attachment.error",
                    level=logging.ERROR,
                    error=type(exc).__name__,
                    errno=getattr(exc, "errno", None),
                )
                self.notify(
                    self.tr("transfer_error", self.transfer, type(exc).__name__)
                    + " · :logs",
                    severity="error",
                    timeout=12,
                )
            finally:
                self.opening = None
                self.update_transfer("")

        self.run_worker(launch, group="external")

    def action_external(self, *, stream=True):
        items = self.selected_items()
        if not items:
            record("attachment.none", level=logging.WARNING)
        if stream and len(items) > 1 and all(item.kind == "IMG" for item in items):
            self.action_preview(zoom=True)
        elif items:
            self.open_item(items[0], stream=stream)
        else:
            self.notify(self.tr("no_media"))

    def update_reply(self):
        bar = self.query_one("#reply", Static)
        target = None if self.listing else self.replies.get(self.current)
        bar.display = target is not None
        if target is not None:
            cancel = (
                self.key("back") if "back" in self.shortcuts.values() else ":cancel"
            )
            snippet = " ".join(target.display_body().split())
            bar.update(
                Text(
                    self.tr("reply_hint", cancel, target.sender, snippet),
                    self.palette.sender,
                )
            )
        else:
            bar.update("")

    def reaction_update(self, name, message_id, reactions, partial=False):
        rows = self.chats.get(name, [])
        for i, msg in enumerate(rows):
            if msg.id != message_id:
                continue
            if partial:
                mine = {r.emoji for r in msg.reactions if r.mine}
                reactions = tuple(replace(r, mine=r.emoji in mine) for r in reactions)
            if msg.reactions == reactions:
                return
            rows[i] = replace(msg, reactions=reactions)
            if self.showing(name):
                self.refresh_messages()
            return

    def refresh_messages(self):
        if isinstance(self.screen, ModalScreen):
            return
        if self.reading is not None:
            self.draw_reader(stay=True)
        elif self.listing:
            if self.split and self.current is not None:
                self.paint_chat(stay=True)
        else:
            self.reformat_history()

    def action_react(self, emoji=None):
        rows = self.posts() if not self.listing else []
        if not rows:
            self.notify(self.tr("no_reaction_post"))
            return
        selected = self.reading or self.post
        target = rows[rows.index(selected)] if selected in rows else rows[-1]
        name = target.source or self.current
        key = (name, target.id)

        async def send(choice):
            try:
                with timed("chat.react"):
                    if self.remote:
                        counts = await self.remote.react(*key, choice)
                    else:
                        counts = target.with_reaction(choice).reactions
                self.reaction_update(*key, counts)
                self.notify(
                    self.tr("reaction_done") if choice else self.tr("reaction_removed")
                )
            except UnsupportedReactions:
                self.notify(self.tr("reaction_protected"), severity="warning")
            except (OSError, RuntimeError, ValueError, RPCError) as exc:
                self.notify(
                    self.tr("reaction_error", type(exc).__name__), severity="error"
                )
            finally:
                self.reacting.discard(key)

        def submit(choice):
            if key in self.reacting:
                self.notify(self.tr("reaction_busy"))
                return
            self.reacting.add(key)
            self.run_worker(send(choice))

        def restore(choice):
            self.sync_panes()
            self.refresh_messages()
            if choice is not None:
                submit(choice)

        if emoji is None:
            self.push_screen(ReactionPicker(self.label(name), target), restore)
        else:
            submit(emoji)

    def action_upload(self, path="", photo=False):
        if self.listing or self.current is None or self.remote is None:
            self.notify(self.tr("choose_chat"))
            return
        if isinstance(self.current, Feed):
            self.notify(self.tr("change_source"))
            return
        name = self.current

        def restore(sent):
            self.sync_panes()
            if sent is None:
                self.refresh_messages()
                return
            self.merge(name, [sent])
            self.replies.pop(name, None)
            self.reading = self.post = None
            self.expanded = False
            self.redraw_chat()
            self.notify(self.tr("upload_sent"))

        self.push_screen(
            UploadDialog(name, self.replies.get(name), path, photo), restore
        )

    def action_edit(self):
        self.change_message(delete=False)

    def action_delete(self):
        self.change_message(delete=True)

    def change_message(self, *, delete):
        if self.listing or self.current is None:
            self.notify(self.tr("change_choose"))
            return
        if isinstance(self.current, Feed):
            self.notify(self.tr("change_source"))
            return
        rows = self.posts()
        target = self.reading or self.post or (rows[-1] if rows else None)
        if not target or not target.mine or target.album:
            self.notify(self.tr("change_choose"))
            return
        name = self.current

        def restore(result):
            self.sync_panes()
            if result is not None:
                message_id, body = result
                self.apply_message_change(name, message_id, body)
                self.notify(self.tr("deleted" if delete else "edited"))
            self.refresh_messages()

        self.push_screen(MessageDialog(name, target, delete), restore)

    def apply_message_change(self, name, message_id, body):
        messages = self.chats[name]
        for index, msg in enumerate(messages):
            if msg.id != message_id:
                continue
            if body is None:
                messages.pop(index)
                updated = None
            else:
                updated = messages[index] = replace(msg, body=body)
            reply = self.replies.get(name)
            if reply and reply.id == message_id:
                if updated is None:
                    self.replies.pop(name)
                else:
                    self.replies[name] = updated
            if self.current == name:
                for attr in ("post", "reading", "feed_post"):
                    selected = getattr(self, attr, None)
                    if selected and selected.id == message_id:
                        setattr(self, attr, updated)
                if updated is None:
                    self.expanded = False
                    if self.post is None and index < len(messages):
                        self.post = messages[index]
            return

    def action_reply(self):
        if self.listing or self.current is None:
            self.notify(self.tr("open_chat_reply"))
            return
        if isinstance(self.current, Feed):
            self.notify(self.tr("feed_reply"))
            return
        rows = self.posts()
        if not rows:
            self.notify(self.tr("no_reply"))
            return
        target = self.reading or self.post or rows[-1]
        if self.reading is not None:
            self.close_reader()
        self.replies[self.current] = target
        self.update_reply()
        self.query_one(Input).focus()

    def cancel_reply(self):
        self.replies.pop(self.current, None)
        self.update_reply()

    def action_reader(self):
        if self.listing:
            return
        if self.reading is not None:
            self.close_reader()
            return
        rows = self.posts()
        if not rows or self.current in self.loading:
            return
        self.feed_y = self.query_one(History).scroll_y
        self.reading = self.post if self.post in rows else rows[-1]
        self.feed_post = self.reading
        self.draw_reader()
        self.acknowledge_feed_post(self.reading)

    def draw_reader(self, *, stay=False):
        rows = self.posts()
        post = self.reading
        title = (
            self.label(post.source)
            if post.source
            else self.alias(self.current) or self.current
        )
        index = rows.index(post) + 1
        self.reading = post = rows[index - 1]
        self.query_one("#bar", Static).update(
            self.tr("reader_title", title, post.time, index, len(rows))
        )
        body = Text(post.display_body())
        if post.reactions:
            body.append("\n" + post.reaction_summary(), self.palette.accent)
        if post.copies:
            sources = "   ".join(
                f"{i} · {self.label(item.source)}"
                for i, item in enumerate((post, *post.copies), 1)
            )
            body = Text(f":source N   {sources}\n\n", self.palette.accent) + body
        self.query_one("#messages", Static).update(body)
        self.query_one("#hint", Static).update(self.hint(self.tr("reader_hint")))
        if not stay:
            self.query_one(History).scroll_home(animate=False)

    def close_reader(self):
        self.reading = None
        if self.post is None and self.posts()[-1] != self.feed_post:
            self.post = self.feed_post
        self.redraw_chat(stay=True)
        self.call_after_refresh(
            self.query_one(History).scroll_to, y=self.feed_y, animate=False
        )

    def action_close_list(self):
        self.query_one(Input).focus()
        if self.reading is not None:
            self.close_reader()
            return
        if not self.listing and self.current in self.replies:
            self.cancel_reply()
            return
        if self.current is None:
            self.show_list(overview=True)
        elif self.listing:
            self.redraw_chat(stay=self.split)
            self.load_history()

    @property
    def compact_view(self):
        return (
            self.compact
            and not self.style_mode.structured
            and (not self.listing or self.split)
        )

    def action_compact(self):
        if self.reading is not None:
            self.close_reader()
        if self.listing:
            return
        if self.style_mode.structured:
            self.query_one("#hint", Static).update(
                self.hint(self.tr("structured_full", self.style_mode.value.upper()))
            )
            return
        self.compact = not self.compact
        if self.prefs.remember:
            self.prefs.compact = self.compact
            self.persist()
        self.expanded = False
        if self.post is None:
            self.redraw_chat()
        else:
            self.reformat_history()

    def action_expand(self):
        if self.reading is not None:
            return
        rows = self.posts()
        if self.compact_view and rows:
            self.expanded = not self.expanded
            if self.post is None:
                self.post = rows[-1]
            if self.expanded:
                self.acknowledge_feed_post(self.post)
            if not self.expanded and self.post == rows[-1]:
                self.post = None
            self.redraw_chat()

    def resize_history(self):
        if isinstance(self.screen, ModalScreen) or self.reading is not None:
            return
        if self.listing:
            if self.split and self.current is not None:
                self.paint_chat(stay=True)
        else:
            self.reformat_history()

    def action_move(self, step):
        messages = self.query_one(Messages)
        rows = messages.rows
        if self.reading is not None:
            rows = self.posts()
            target = rows.index(self.reading) + step
            if 0 <= target < len(rows):
                self.reading = rows[target]
                self.draw_reader()
                self.acknowledge_feed_post(self.reading)
            return
        if not self.listing and rows:
            index = (
                messages.selected if messages.selected is not None else len(rows) - 1
            )
            if index == 0 and step < 0:
                self.load_history(older=True)
                return
            target = max(0, min(len(rows) - 1, index + step))
            if target == index and step > 0:
                self.post = None
            elif not self.compact_view or target < len(rows) - 1:
                self.post = rows[target]
            else:
                self.post = None
            if self.expanded:
                self.expanded = False
                self.redraw_chat()
            else:
                messages.selected = (
                    target if self.compact_view or self.post is not None else None
                )
                messages.refresh()
                view = self.query_one(History)
                if self.post is None:
                    view.scroll_end(animate=False)
                else:
                    view.scroll_to(y=messages.offsets[target], animate=False)
                self.update_chat_hint(rows, target)
            self.acknowledge_feed_post(rows[target])
            if self.post is None:
                self.query_one(JumpToBottom).display = False
                self.acknowledge()
            return
        if self.listing and self.matches:
            self.selection = (self.selection + step) % len(self.matches)
            self.show_list(reset=False, overview=self.listing == "folders")
            self.call_after_refresh(self.follow_selection)

    def follow_selection(self):
        if self.listing and not self.split:
            view = self.query_one(VerticalScroll)
            y = self.selection + 1
            height = max(1, view.scrollable_content_region.height)
            if y < view.scroll_y or y >= view.scroll_y + height:
                view.scroll_to(y=max(0, y - height // 2), animate=False)

    def on_input_changed(self, event: Input.Changed):
        if self.listing and event.value == event.input.value:
            query = self.search_text()
            if query != self.last_query:
                self.selection = 0
                self.show_list(reset=False, overview=self.listing == "folders")
                self.call_after_refresh(self.follow_selection)

    def search_text(self):
        value = self.query_one(Input).value.strip()
        return "" if value.startswith(":") else value.casefold()

    def refresh_chats(self):
        if isinstance(self.screen, (Diagnostics, ReactionPicker)):
            return
        active = self.matches[self.selection] if self.matches else None
        self.show_list(reset=False, active=active)
        self.call_after_refresh(self.follow_selection)

    def show_list(self, reset=True, overview=False, active=None):
        self.reading = None
        self.query_one(Input).focus()
        field = self.query_one(Input)
        if reset:
            if not self.listing and self.current is not None:
                self.drafts[self.current] = field.value
            field.value = ""
            field.placeholder = "" if self.prefs.prompt else self.tr("search")
        self.query_one(JumpToBottom).display = False
        self.listing = "folders" if overview else "chats"
        if reset:
            record("folder.open", view=self.listing, index=self.folder)
        self.query_one("#reply").display = False
        header, rows, empty = self.list_rows(overview)
        self.last_query = self.search_text()
        rows = [row for row in rows if self.last_query in row[1].casefold()]
        self.matches = [row[0] for row in rows]
        if reset and active is None:
            active = self.folder if overview else self.current
        if reset or active is not None:
            self.selection = self.matches.index(active) if active in self.matches else 0
        self.query_one("#hint", Static).display = self.prefs.hints
        self.query_one("#hint", Static).update(
            self.hint(
                self.tr("list_hint") + ("" if overview else self.tr("filter_hint"))
            )
        )
        prefix = (
            "TeleLog  /  DEMO  •  "
            if self.demo
            else "TeleLog  /  "
            if self.prefs.brand
            else ""
        )
        if self.split:
            self.query_one(Sidebar).show_rows(
                header,
                rows,
                self.selection,
                self.tr("no_results") if self.last_query else empty,
            )
            if self.current is None:
                self.query_one("#bar", Static).update(
                    f"{prefix}{header}   •   {len(rows)}"
                )
                self.query_one(Messages).update(
                    Text(
                        self.tr("split_folders" if overview else "split_empty"),
                        style="dim",
                    )
                )
            elif not self.query_one(Messages).blocks:
                self.paint_chat()
            return
        lines = Text(
            self.tr("folder_header") if overview else self.tr("chat_header"),
            style="dim",
        )
        lines = Text.assemble(lines)
        for index, (key, label, count) in enumerate(rows):
            selected = index == self.selection
            number = (
                "≡" if isinstance(key, Feed) else key if overview else self.numbers[key]
            )
            line = Text(
                f"{'›' if selected else ' '} {number:>3}  ", self.palette.accent
            )
            line.append(f"{count:>7}   ", self.palette.sender)
            line.append(label, "bold" if count else "default")
            if overview:
                count_feeds = len(self.prefs.feeds.get(self.folder_id(key), {}))
                if count_feeds:
                    line.append(f"   ≡ {count_feeds}", self.palette.accent)
            line.truncate(max(1, self.size.width - 5), overflow="ellipsis")
            if selected:
                line.stylize(f"bold on {self.palette.selection}")
            lines.append(line)
            lines.append("\n")
        if not rows:
            lines.append(self.tr("no_results") if self.last_query else empty, "dim")
        self.query_one("#bar", Static).update(f"{prefix}{header}   •   {len(rows)}")
        self.query_one("#messages", Static).update(lines)
        if reset:
            self.query_one(VerticalScroll).scroll_home(animate=False)
            self.call_after_refresh(self.follow_selection)

    def list_rows(self, overview):
        _, names = self.folders[self.folder]
        unread = self.remote.unread if self.remote else {}
        rows = []
        if overview:
            header = self.tr("folders")
            for i, (label, items) in enumerate(self.folders):
                rows.append((i, self.folder_title(i), len(items)))
        else:
            header = f"{self.folder} · {self.folder_title(self.folder)}"
            for name in names:
                label = self.label(name)
                rows.append((name, label, unread.get(name) or ""))
            if self.prefs.unread_first:
                rows.sort(key=lambda row: not row[2])
            feeds = [
                Feed(self.folder_key, key)
                for key in self.prefs.feeds.get(self.folder_key, {})
            ]
            rows[:0] = [
                (
                    feed,
                    feed.title,
                    sum(unread.get(n, 0) for n in self.sources(feed)) or "",
                )
                for feed in feeds
            ]
        if not overview and self.prefs.unread_only:
            header += " · " + self.tr("web_unread_only")
            rows = [row for row in rows if row[2]]
        empty = (
            self.tr("no_unread")
            if not overview and self.prefs.unread_only
            else self.tr("empty_folder")
        )
        return header, rows, empty

    def refresh_sidebar(self):
        if not self.split or self.listing or isinstance(self.screen, ModalScreen):
            return
        header, rows, empty = self.list_rows(False)
        selected = next((i for i, row in enumerate(rows) if row[0] == self.current), -1)
        self.query_one(Sidebar).show_rows(header, rows, selected, empty)

    def redraw_chat(self, *, incoming=False, stay=False):
        if self.reading is not None:
            return
        if self.current is None:
            return
        if self.listing:
            self.boundary = None
            field = self.query_one(Input)
            field.placeholder = self.placeholder
            field.value = self.drafts.get(self.current, "")
            field.cursor_position = len(field.value)
        self.listing = False
        self.refresh_sidebar()
        self.update_reply()
        self.paint_chat(incoming=incoming, stay=stay)

    def paint_chat(self, *, incoming=False, stay=False):
        status = "LIVE" if self.remote and not self.demo else "DEMO"
        rows = self.posts()
        if self.compact_view:
            status += " · " + self.key("compact")
        prefix = (
            f"TeleLog  /  {status}   •   "
            if self.prefs.brand or not self.remote or self.demo
            else ""
        )
        alias = self.alias(self.current)
        title = alias or str(self.current)
        self.query_one("#bar", Static).update(
            f"{prefix}{title}   /   {self.style_mode.value}   •   {len(rows)}"
        )
        view = self.query_one(VerticalScroll)
        if (
            self.remote
            and self.boundary is None
            and self.remote.unread.get(self.current)
        ):
            self.boundary = (
                self.remote.read_max.get(self.current, 0),
                self.remote.unread[self.current],
            )
        posts = []
        for message in rows:
            if (
                alias
                and not message.mine
                and (
                    str(message.sender_id) == self.chat_key(self.current)
                    or message.sender == self.current.partition(" · ")[2]
                )
            ):
                message = replace(message, sender=alias)
            source = title
            if message.source:
                label = self.label(message.source)
                source = label + (
                    f" (+{len(message.copies)})" if message.copies else ""
                )
                sender = (
                    source
                    if message.sender == label
                    else f"{source} · {message.sender}"
                )
                message = replace(message, sender=sender)
            if message.reactions and not self.prefs.show_reactions:
                message = replace(message, reactions=())
            posts.append((message, source))
        width = max(4, view.scrollable_content_region.width or self.size.width - 4)
        selected = rows.index(self.post) if self.post in rows else len(rows) - 1
        divider = {}
        if self.boundary and not self.style_mode.structured:
            last, count = self.boundary
            for i, message in enumerate(rows):
                if message.id > last and not message.mine:
                    divider[i] = self.tr("unread", count)
                    break
        messages = self.query_one(Messages)
        messages.show_posts(
            rows,
            posts,
            width,
            self.style_mode,
            self.palette,
            self.compact_view,
            selected if self.compact_view or self.post is not None else None,
            self.expanded,
            divider,
            self.prefs.template,
        )
        if rows and self.post is not None and not incoming and not stay:
            self.call_after_refresh(
                view.scroll_to, y=messages.offsets[selected], animate=False
            )
        if not stay and self.post is None:
            view.scroll_end(animate=False)
        if not self.listing:
            self.update_chat_hint(rows, selected)

    def update_chat_hint(self, rows, selected):
        hint = self.chat_hint()
        if self.compact_view and rows:
            hint = (
                self.hint(self.tr("compact_hint"))
                + (self.tr("collapse") if self.expanded else self.tr("expand"))
                + self.hint(self.tr("compact_end"))
            )
        if isinstance(self.current, Feed):
            hint = (
                self.tr(
                    "sources_hint" if rows and rows[selected].copies else "source_hint"
                )
                + hint
            )
            if not rows:
                hint = self.tr("empty_feed")
        if rows and rows[selected].attachments:
            hint = self.hint(self.tr("media_hint")) + hint
        widget = self.query_one("#hint", Static)
        widget.display = self.prefs.hints
        if widget.content != hint:
            widget.update(hint)

    def reformat_history(self):
        """Keep the visible post anchored when wrapping or spacing changes."""
        if self.listing or self.reading is not None:
            return
        view = self.query_one(History)
        messages = self.query_one(Messages)
        if not messages.rows:
            self.redraw_chat()
            return
        top = int(view.scroll_y)
        bottom = top >= view.max_scroll_y and self.post is None
        index = max(0, bisect_right(messages.offsets, top) - 1)
        offset = top - messages.offsets[index]
        self.redraw_chat(stay=True)
        if bottom:
            self.call_after_refresh(view.scroll_end, animate=False)
        elif index < len(messages.blocks):
            y = messages.offsets[index] + min(
                offset, len(messages.blocks[index].lines) - 1
            )
            self.call_after_refresh(view.scroll_to, y=y, animate=False)

    def cycle(self, step):
        modes = list(Mode)
        self.set_mode(modes[(modes.index(self.style_mode) + step) % len(modes)])

    def set_mode(self, mode):
        record("ui.mode", mode=mode.value)
        self.style_mode = mode
        if self.prefs.remember:
            self.prefs.mode = mode
            self.persist()
        self.reformat_history()

    def action_previous(self):
        self.cycle(-1)

    def action_next(self):
        self.cycle(1)

    def action_scroll_line(self, step):
        if not self.listing:
            view = self.query_one(History)
            view.scroll_relative(y=step, animate=False)

    def action_bottom(self):
        if self.listing or self.current is None:
            return
        self.query_one(JumpToBottom).display = False
        self.reading = self.post = None
        self.expanded = False
        self.redraw_chat()
        if isinstance(self.current, Feed):
            rows = self.posts()
            if rows:
                self.acknowledge_feed_post(rows[-1])
        else:
            self.acknowledge()
        self.query_one(Input).focus()

    def action_up_page(self):
        if self.listing:
            self.move_page(-1)
        else:
            view = self.query_one(History)
            if view.scroll_y <= 1:
                self.load_history(older=True)
            else:
                view.scroll_page_up(animate=False)

    def action_down_page(self):
        if self.listing:
            self.move_page(1)
        else:
            self.query_one(VerticalScroll).scroll_page_down()

    def move_page(self, direction):
        height = max(
            1, self.query_one(VerticalScroll).scrollable_content_region.height - 1
        )
        target = max(0, min(len(self.matches) - 1, self.selection + direction * height))
        self.action_move(target - self.selection)

    def open_entry(self, key):
        if self.listing == "folders":
            self.folder = key
            self.show_list()
        elif self.split and self.listing and key == self.current:
            self.action_close_list()
        else:
            self.switch(key)
        self.query_one(Input).focus()

    def switch(self, name):
        self.query_one(JumpToBottom).display = False
        if isinstance(name, Feed):
            record("feed.open", folder=self.folder, sources=len(self.sources(name)))
        else:
            record("chat.open", folder=self.folder, index=self.numbers.get(name))
        self.reading = None
        field = self.query_one(Input)
        if not self.listing:
            self.drafts[self.current] = field.value
        self.post = None
        self.expanded = False
        self.boundary = None
        self.current = name
        field.value = self.drafts.get(name, "")
        field.cursor_position = len(field.value)
        self.redraw_chat()

        self.load_history()

    def action_previous_chat(self):
        names = self.folders[self.folder][1]
        if names:
            self.switch(
                names[names.index(self.current) - 1]
                if self.current in names
                else names[-1]
            )

    def action_chat(self):
        names = self.folders[self.folder][1]
        if names:
            self.switch(
                names[(names.index(self.current) + 1) % len(names)]
                if self.current in names
                else names[0]
            )

    async def on_input_submitted(self, event: Input.Submitted):
        value = event.value.strip()
        if value.startswith(":") and not value.startswith("::"):
            # Only known commands, never arbitrary input or command arguments.
            command = value.split(maxsplit=1)[0]
            if command in self.tr("help").split() or command in (
                ":demo",
                ":compact",
                ":back",
            ):
                record("ui.command", level=logging.DEBUG, command=command)
        if self.listing and not value.startswith(":"):
            if self.matches:
                self.open_entry(self.matches[self.selection])
            return
        if not value and not self.listing:
            if self.compact_view and self.reading is None:
                self.action_expand()
            else:
                self.action_reader()
            return
        if value.split(maxsplit=1)[:1] in ([":logs"], [":debug"]):
            event.input.value = ""
            self.log_command(value)
            return
        if value.split(maxsplit=1)[:1] == [":react"]:
            event.input.value = ""
            arg = value[len(":react") :].strip().removesuffix("\ufe0f")
            if not arg:
                self.action_react()
            elif arg == "clear" or arg in EMOJI:
                self.action_react("" if arg == "clear" else arg)
            else:
                self.notify(self.tr("reaction_invalid"))
            return
        if value.split(maxsplit=1)[:1] in ([":file"], [":photo"]):
            event.input.value = ""
            command, *args = value.split(maxsplit=1)
            self.action_upload(args[0] if args else "", photo=command == ":photo")
            return
        if value in (":edit", ":delete"):
            event.input.value = ""
            self.change_message(delete=value == ":delete")
            return
        if value == ":hide":
            event.input.value = ""
            self.privacy.toggle()
            return
        if value == ":reply":
            event.input.value = ""
            self.action_reply()
            return
        if value == ":download cancel":
            event.input.value = ""
            if self.opening is not None:
                self.workers.cancel_group(self, "external")
                self.notify(self.tr("download_cancelled"))
            else:
                self.notify(self.tr("download_idle"))
            return
        if value == ":cancel" and not self.listing:
            event.input.value = ""
            self.cancel_reply()
            return
        if (
            value.split()[:1] == [":source"]
            and isinstance(self.current, Feed)
            and not self.listing
        ):
            event.input.value = ""
            rows = self.posts()
            if rows:
                post = self.reading or self.post or rows[-1]
                sources = (post, *post.copies)
                arg = value.removeprefix(":source").strip() or "1"
                if (
                    not arg.isdecimal()
                    or len(arg) > 6
                    or not 1 <= int(arg) <= len(sources)
                ):
                    self.notify(self.tr("source_range", len(sources)))
                    return
                original = sources[int(arg) - 1]
                self.switch(original.source)
                self.post = replace(original, source=None, copies=())
                self.redraw_chat()
            return
        if value.split(maxsplit=1)[:1] == [":find"]:
            event.input.value = ""
            self.action_find(value[5:].strip())
            return
        if self.reading is not None and value not in (":preview", ":open", ":download"):
            self.close_reader()
        event.input.value = ""
        if not value:
            return
        hint = self.query_one("#hint", Static)
        hint.display = True
        if not value.startswith(":") or value.startswith("::"):
            if self.listing:
                event.input.value = value
                hint.update(self.tr("choose_chat"))
                return
            if isinstance(self.current, Feed):
                event.input.value = value
                hint.update(self.tr("read_only"))
                return
            body = value.removeprefix(":")
            target = self.replies.get(self.current)
            reply_id = target.id if target else None
            if self.remote:
                name = self.current
                hint.update(self.tr("sending"))
                try:
                    with timed("chat.send"):
                        sent = await self.remote.send(name, body, reply_to=reply_id)
                    record("chat.sent", reply=bool(reply_id))
                except (OSError, ValueError, RuntimeError, RPCError) as exc:
                    event.input.value = value
                    hint.update(self.tr("send_error", type(exc).__name__))
                    return
                self.merge(name, [sent])
            else:
                messages = self.chats[self.current]
                messages.append(
                    Message(
                        datetime.now(),
                        "me",
                        body,
                        id=messages[-1].id + 1 if messages else 1,
                        reply_to=reply_id,
                    )
                )
            self.replies.pop(self.current, None)
            self.post = None
            self.expanded = False
            self.redraw_chat()
            return
        match value.split():
            case [":set", key, arg] if key in ("hide", "hide_delay"):
                if key == "hide" and arg in MODES:
                    self.prefs.hide_mode = arg
                elif (
                    key == "hide_delay"
                    and arg.isascii()
                    and arg.isdecimal()
                    and len(arg) <= 2
                    and int(arg) <= MAX_DELAY
                ):
                    self.prefs.hide_delay = int(arg)
                else:
                    self.notify(self.tr("hide_usage"))
                    return
                self.persist()
                self.privacy.configure()
                self.notify(
                    self.tr("hide_saved", self.prefs.hide_mode, self.prefs.hide_delay)
                )
            case [":demo", *args] if self.demo:
                self.demo_command(args)
            case [":feed", *args]:
                self.feed_command(args)
            case [":lang", code] if code in LANGUAGES:
                prefs = replace(self.prefs, language=code)
                try:
                    prefs.save()
                except OSError:
                    self.notify(self.tr("save_error"), severity="error")
                else:
                    self.apply_settings(
                        prefs, self.scheme, self.style_mode, self.compact
                    )
                    self.notify(LANGUAGES[code])
            case [":lang", *_]:
                hint.update(":lang " + "|".join(LANGUAGES))
            case [":settings"]:
                await self.action_settings()
            case [":preview"]:
                self.action_preview()
            case [":download"]:
                self.action_external(stream=False)
            case [":open"]:
                self.action_external()
            case [":keys"]:
                hint.update(
                    "   ".join(f"{name} {self.key(name)}" for name in ACTIONS)
                    + "   •   :bind ACTION KEY   :unbind ACTION   :resetkeys"
                )
            case [":bind", name, keys]:
                self.bind_shortcut(name, keys)
            case [":unbind", name]:
                self.bind_shortcut(name, "")
            case [":resetkeys"]:
                self.prefs.shortcuts = {}
                self.shortcuts = bindings({})
                self.persist()
                self.refresh_view()
            case [":set", "split", state] if state in ("on", "off"):
                if self.prefs.split != (state == "on"):
                    self.action_split()
            case [":set", key, state] if key in (
                "brand",
                "prompt",
                "hints",
                "remember",
                "unread_first",
                "unread_only",
                "show_reactions",
            ) and state in ("on", "off"):
                setattr(self.prefs, key, state == "on")
                if key == "remember" and self.prefs.remember:
                    self.prefs.mode = self.style_mode
                    self.prefs.compact = self.compact
                self.persist()
                if key in ("unread_first", "unread_only") and self.listing == "chats":
                    self.refresh_chats()
                else:
                    self.refresh_view()
            case [":alias", first, *rest] if not self.listing and not isinstance(
                self.current, Feed
            ):
                self.prefs.aliases[self.chat_key(self.current)] = " ".join(
                    [first, *rest]
                )
                self.persist()
                self.redraw_chat()
            case [":unalias"] if not self.listing and not isinstance(
                self.current, Feed
            ):
                self.prefs.aliases.pop(self.chat_key(self.current), None)
                self.persist()
                self.redraw_chat()
            case [":compact"]:
                self.action_compact()
            case [":q"]:
                self.exit()
            case [":archive"]:
                if getattr(self.remote, "archived", None):
                    self.folder = len(self.folders) - 1
                    self.show_list()
                else:
                    self.notify(self.tr("archive_empty"))
            case [":folders"]:
                self.show_list(overview=True)
            case [":folder", number] if (
                number.isdecimal()
                and len(number) < 6
                and int(number) < len(self.folders)
            ):
                self.folder = int(number)
                self.show_list()
            case [":ls"]:
                self.show_list()
            case [":back"]:
                self.action_close_list()
            case [":color", *args]:
                colors = self.prefs.colors.copy()
                if args == ["reset"]:
                    colors.pop(self.scheme, None)
                elif len(args) == 2:
                    key, value = args
                    colors[self.scheme] = colors.get(self.scheme, {}) | {key: value}
                    try:
                        validate_colors(colors)
                    except ValueError as exc:
                        hint.update(error_text(exc, self.tr))
                        return
                else:
                    hint.update(
                        ":color post|selection|accent|sender|info|muted #RRGGBB   :color reset"
                    )
                    return
                self.prefs.colors = colors
                self.persist()
                if self.listing:
                    self.show_list(reset=False, overview=self.listing == "folders")
                else:
                    self.redraw_chat(stay=True)
            case [":theme", choice] if choice in Scheme:
                self.scheme = Scheme(choice)
                self.apply_scheme()
                if self.listing:
                    self.show_list(reset=False, overview=self.listing == "folders")
                else:
                    self.redraw_chat()
                self.prefs.theme = self.scheme
                self.persist()
            case [":theme", *_]:
                hint.update(self.tr("theme", self.scheme.value))
            case [":start", screen] if screen in Start:
                try:
                    self.prefs.start = Start(screen)
                    self.prefs.save()
                except OSError:
                    hint.update(self.tr("save_error"))
                else:
                    hint.update(self.tr("start_saved", screen))
            case [":more"] if self.remote and not self.listing:
                self.load_history(older=True)
            case [":use", number] if (
                number.isascii()
                and number.isdigit()
                and len(number) < 9
                and int(number) < len(self.chats)
            ):
                self.switch(list(self.chats)[int(number)])
            case [":use", name] if name in self.chats:
                self.switch(name)
            case [":template", *args]:
                pattern = value[len(":template") :].strip()
                if not args:
                    hint.update(Text(self.prefs.template))
                    return
                if pattern == "reset":
                    pattern = DEFAULT_TEMPLATE
                try:
                    template_parts(pattern)
                    prefs = replace(self.prefs, template=pattern)
                    if prefs.remember:
                        prefs.mode = Mode.template
                    prefs.save()
                except ValueError as exc:
                    event.input.value = value
                    hint.update(error_text(exc, self.tr))
                    return
                except OSError:
                    hint.update(self.tr("settings_error"))
                    return
                self.prefs = prefs
                self.style_mode = Mode.template
                self.reformat_history()
            case [":mode", name] if name in Mode:
                self.set_mode(Mode(name))
            case [":help"]:
                hint.update(
                    (":demo next|auto|stop|sync  " if self.demo else "")
                    + self.tr("help")
                )
            case _:
                hint.update(self.tr("invalid_command") + self.tr("help"))


async def live_session(mode, start, scheme, prefs):
    record("auth.connecting")
    client, remember = client_for_user(prefs.tr)
    try:
        await client.start(
            phone=lambda: input(prefs.tr("phone")),
            code_callback=lambda: getpass(prefs.tr("code")),
            password=lambda: getpass(prefs.tr("password")),
        )
        record("auth.connected")
        remember()
        remote = Telegram(client, prefs.tr)
        with timed("folder.load"):
            await remote.dialogs()
        try:
            await TeleLog(mode, remote, start, scheme, prefs).run_async()
        finally:
            await remote.stop_video()
    finally:
        await client.disconnect()
        record("auth.disconnected")


def run(
    live: Annotated[
        bool, typer.Option("--live", help=startup_text("live_help"))
    ] = False,
    demo: bool = typer.Option(False, "--demo", help=startup_text("demo_help")),
    theme: Annotated[
        Scheme | None, typer.Option("--theme", help=startup_text("theme_help"))
    ] = None,
    mode: Annotated[Mode | None, typer.Option("--mode")] = None,
    start: Annotated[
        Start | None, typer.Option("--start", help=startup_text("start_help"))
    ] = None,
):
    if live == demo:
        raise typer.BadParameter(startup_text("choose_mode"))
    try:
        prefs = (DemoPreferences if demo else Preferences).load()
    except (ValueError, TypeError, OSError) as exc:
        raise typer.BadParameter(
            startup_text(
                "config_error", (DemoPreferences if demo else Preferences).path()
            )
        ) from exc
    journal.configure(prefs, demo)
    record("config.loaded")
    if live:
        use_project_interpreter()
        try:
            asyncio.run(
                live_session(
                    mode, start or prefs.start, theme or prefs.theme, prefs=prefs
                )
            )
        except (EOFError, OSError, ValueError, RuntimeError, RPCError) as exc:
            failure("auth.session_failed", exc)
            typer.echo(
                prefs.tr("telegram_error", type(exc).__name__),
                err=True,
            )
            raise typer.Exit(1) from None
        return
    TeleLog(
        mode, remote=Demo(), start=start or prefs.start, scheme=theme, prefs=prefs
    ).run()


def use_project_interpreter():
    # Linux TUN routing uses /proc/<pid>/exe, not the console script name.
    if sys.platform != "linux":
        return
    binary = Path(sys.executable).with_name("telelog-python")
    if binary.is_file() and Path("/proc/self/exe").resolve() != binary.resolve():
        os.execv(binary, [str(binary), *sys.argv])


def main():
    try:
        typer.run(run)
    except Exception as exc:
        failure("app.unhandled", exc)
        raise
    finally:
        journal.close()
