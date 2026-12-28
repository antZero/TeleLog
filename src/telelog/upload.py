"""Confirm one local attachment before handing it to the active backend."""

import asyncio
from pathlib import Path
from typing import NamedTuple

from PIL import Image
from rich.text import Text
from telethon.errors import RPCError
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from .diagnostics import timed


class ReviewedFile(NamedTuple):
    path: Path
    device: int
    inode: int
    size: int
    modified: int


def inspect_file(value, photo):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    path = Path(value).expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError
    info = path.stat()
    if not info.st_size:
        raise ValueError
    with path.open("rb") as handle:
        if photo:
            if path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                raise ValueError
            with Image.open(handle, formats=["PNG", "JPEG"]) as image:
                image.verify()
    return ReviewedFile(path, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


class UploadDialog(ModalScreen):
    BINDINGS = (
        Binding("escape", "cancel", priority=True),
        Binding("ctrl+t", "toggle_photo", priority=True),
        Binding("ctrl+s", "send", priority=True),
    )
    DEFAULT_CSS = """
    UploadDialog {align:center middle; background:black 60%;}
    UploadDialog Vertical {
        width:78; max-width:100%; height:auto; max-height:100%;
        background:#10161e; border:round #8598a7; padding: 0 1;
    }
    UploadDialog Input {width:100%; height:1; padding:0 1; background:#192633;}
    UploadDialog Input:focus {background:#25394b;}
    UploadDialog #details {color:#a4e9ef;}
    UploadDialog #status {color:#b5aa95;}
    """

    def __init__(self, name, reply, path, photo):
        super().__init__()
        self.chat = name
        self.reply_id = reply.id if reply else None
        self.initial = path
        self.photo = photo
        self.checked = None
        self.busy = False

    def compose(self):
        tr = self.app.tr
        with Vertical():
            reply = f"  ↩ #{self.reply_id}" if self.reply_id else ""
            yield Static(Text(tr("upload_to", self.chat) + reply, style="bold"))
            yield Input(self.initial, placeholder=tr("upload_path"), id="path")
            yield Static(id="details", markup=False)
            yield Input(placeholder=tr("upload_caption"), id="caption")
            yield Static(id="status", markup=False)

    def on_mount(self):
        self.reset_check()
        self.query_one("#path", Input).focus()
        if self.initial:
            self.call_after_refresh(self.check_path)

    def reset_check(self):
        self.checked = None
        self.query_one("#details", Static).update(
            self.app.tr("upload_photo" if self.photo else "upload_file")
        )
        self.status(self.app.tr("upload_keys"))

    def status(self, text):
        self.query_one("#status", Static).update(text)

    def on_input_changed(self, event):
        event.stop()
        if event.input.id == "path" and event.value == event.input.value:
            self.reset_check()

    async def on_input_submitted(self, event):
        event.stop()
        if not self.busy:
            await self.check_path()

    def action_cancel(self):
        if not self.busy:
            self.dismiss()

    async def action_toggle_photo(self):
        if not self.busy:
            self.photo = not self.photo
            self.reset_check()
            if self.query_one("#path", Input).value:
                await self.check_path()

    async def check_path(self):
        field = self.query_one("#path", Input)
        value = field.value
        photo = self.photo
        try:
            checked = await asyncio.to_thread(inspect_file, value, photo)
        except (
            OSError,
            ValueError,
            RuntimeError,
            SyntaxError,
            Image.DecompressionBombError,
        ):
            self.reset_check()
            self.status(self.app.tr("upload_bad_photo" if photo else "upload_bad_file"))
            field.focus()
            return
        if field.value != value or photo != self.photo:
            return
        self.checked = checked
        kind = self.app.tr("upload_photo" if photo else "upload_file")
        self.query_one("#details", Static).update(
            f"{kind} · {checked.size:,} B · {checked.path}"
        )
        self.status(self.app.tr("upload_confirm"))
        self.query_one("#caption", Input).focus()

    def progress(self, done, total):
        if total:
            self.status(
                self.app.tr("progress", done * 100 // total, done / 1e6, total / 1e6)
            )

    async def action_send(self):
        if self.busy:
            return
        if self.checked is None:
            await self.check_path()
            return
        self.busy = True
        for field in self.query(Input):
            field.disabled = True
        self.status(self.app.tr("sending"))
        self.run_worker(self.send_attachment())

    async def send_attachment(self):
        try:
            path = self.checked.path
            value = self.query_one("#path", Input).value
            if await asyncio.to_thread(inspect_file, value, self.photo) != self.checked:
                self.reset_check()
                self.status(self.app.tr("upload_changed"))
                return
            with timed("attachment.upload", photo=self.photo):
                sent = await self.app.remote.upload(
                    self.chat,
                    path,
                    photo=self.photo,
                    caption=self.query_one("#caption", Input).value,
                    reply_to=self.reply_id,
                    progress=self.progress,
                )
        except (
            OSError,
            RuntimeError,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
            RPCError,
        ) as exc:
            self.status(self.app.tr("send_error", type(exc).__name__))
        else:
            self.dismiss(sent)
            return
        finally:
            self.busy = False
            for field in self.query(Input):
                field.disabled = False
