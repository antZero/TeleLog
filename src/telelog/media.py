import asyncio
import os
import sys

from PIL import Image, ImageOps
from rich.color import Color
from rich.style import Style
from rich.text import Text
from telethon.errors import RPCError
from textual.screen import ModalScreen
from textual.widgets import Static

from .diagnostics import failure, record
from .model import Attachment
from .process import desktop_env

FORMATS = {
    "image/jpeg": ("IMG", ".jpg"),
    "image/png": ("IMG", ".png"),
    "image/webp": ("IMG", ".webp"),
    "image/gif": ("IMG", ".gif"),
    "video/mp4": ("VIDEO", ".mp4"),
    "video/webm": ("VIDEO", ".webm"),
    "video/quicktime": ("VIDEO", ".mov"),
    "audio/ogg": ("AUDIO", ".ogg"),
    "audio/mpeg": ("AUDIO", ".mp3"),
    "audio/mp4": ("AUDIO", ".m4a"),
    "audio/wav": ("AUDIO", ".wav"),
    "application/pdf": ("FILE", ".pdf"),
    "text/plain": ("FILE", ".txt"),
}


def media_key(kind, media):
    identifier = getattr(media, "id", None)
    return (kind, identifier) if isinstance(identifier, int) and identifier else None


def attachment(raw):
    if getattr(raw, "photo", None) and not getattr(raw, "web_preview", None):
        return (Attachment(raw.id, "IMG", ".jpg", media_key("photo", raw.photo)),)
    if doc := getattr(raw, "document", None):
        kind, suffix = FORMATS.get(doc.mime_type, ("FILE", ""))
        return (Attachment(raw.id, kind, suffix, media_key("document", doc)),)
    return ()


def pixels(path, width, height):
    with Image.open(path) as image:
        image.thumbnail((max(1, width), max(2, 2 * height)), Image.Resampling.LANCZOS)
        rgb = ImageOps.exif_transpose(image).convert("RGB")
    text = Text(no_wrap=True)
    for y in range(0, rgb.height, 2):
        if y:
            text.append("\n")
        for x in range(rgb.width):
            top = Color.from_rgb(*rgb.getpixel((x, y)))
            bottom = Color.from_rgb(*rgb.getpixel((x, min(y + 1, rgb.height - 1))))
            text.append("▀", Style(color=top, bgcolor=bottom))
    return text


async def open_file(path):
    if sys.platform == "win32":
        record("viewer.launch", program="startfile")
        await asyncio.to_thread(os.startfile, str(path))
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    record("viewer.launch", program=opener)
    proc = await asyncio.create_subprocess_exec(
        opener,
        str(path),
        stdout=asyncio.subprocess.DEVNULL,
        env=desktop_env(),
        stderr=asyncio.subprocess.DEVNULL,
    )
    code = await proc.wait()
    record("viewer.exit", code=code)
    if code:
        raise OSError("viewer failed")


async def photo_window(path, position):
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        *(
            ["--photo-window"]
            if getattr(sys, "frozen", False)
            else ["-m", "telelog.photo_window"]
        ),
        str(path),
        position,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        return await process.wait()
    finally:
        if process.returncode is None:
            process.terminate()
            await process.wait()


class Gallery(ModalScreen):
    DEFAULT_CSS = """
    Gallery {background: black;}
    Gallery #picture {height: 1fr; width: 100%; content-align: center middle;}
    Gallery #caption {height: 1; color: #aaaaaa; text-align: center;}
    """

    def __init__(self, items, download, source, *, zoom=False):
        super().__init__()
        self.source = source
        self.items = items
        self.download = download
        self.index = 0
        self.auto_zoom = zoom

    def compose(self):
        yield Static(id="picture", markup=False)
        yield Static(id="transfer", markup=False)
        yield Static(id="caption", markup=False)

    def on_mount(self):
        self.app.update_transfer(self.app.transfer)
        self.show_item()
        if self.auto_zoom:
            self.run_worker(self.zoom, exclusive=True, group="zoom")

    def on_resize(self):
        if self.is_mounted:
            self.show_item()

    def on_key(self, event):
        event.stop()
        event.prevent_default()
        if event.key == "escape" or self.app.shortcuts.get(event.key) == "back":
            self.dismiss()
        elif event.key == "enter" and self.items[self.index].kind == "IMG":
            self.run_worker(self.zoom, exclusive=True, group="zoom")
        elif event.key in ("left", "right"):
            self.workers.cancel_group(self, "zoom")
            self.index = (self.index + (1 if event.key == "right" else -1)) % len(
                self.items
            )
            self.show_item()
        elif self.app.shortcuts.get(event.key) == "open":
            self.app.open_item(self.items[self.index], source=self.source)

    async def zoom(self):
        while self.items[self.index].kind == "IMG":
            try:
                path = await self.download(self.items[self.index], False)
                result = await photo_window(path, f"{self.index + 1}/{len(self.items)}")
            except (OSError, ValueError, RuntimeError, RPCError) as exc:
                failure("viewer.failed", exc)
                result = 1
            if result not in (10, 11):
                if result:
                    self.notify(self.app.tr("window_error"), severity="warning")
                return
            self.index = (self.index + (1 if result == 11 else -1)) % len(self.items)
            self.show_item()

    def show_item(self):
        item = self.items[self.index]
        zoom = self.app.tr("zoom") if item.kind == "IMG" else ""
        self.query_one("#caption", Static).update(
            self.app.tr(
                "gallery", self.index + 1, len(self.items), zoom, self.app.key("open")
            )
        )
        panel = self.query_one("#picture", Static)
        if item.kind != "IMG":
            self.workers.cancel_group(self, "photo")
            panel.update(self.app.tr("external", item.kind, self.app.key("open")))
            return
        panel.update(self.app.tr("loading"))

        async def load():
            try:
                path = await self.download(item, True)
                picture = await asyncio.to_thread(
                    pixels, path, self.size.width, self.size.height - 1
                )
                panel.update(picture)
            except (
                OSError,
                ValueError,
                RuntimeError,
                RPCError,
                Image.DecompressionBombError,
            ) as exc:
                failure("attachment.preview_failed", exc)
                panel.update(self.app.tr("image_error"))

        self.run_worker(load, exclusive=True, group="photo")


def demo_photo(path, number):
    bounds = (-2, -1, 1, 1) if number == 1 else (-0.8, 0.05, -0.65, 0.15)
    pattern = Image.effect_mandelbrot((480, 320), bounds, 60)
    ImageOps.colorize(pattern, "#152448", "#ffca67" if number == 1 else "#59f0e6").save(
        path, format="PNG"
    )
