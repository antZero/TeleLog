"""Per-session attachment cache and external viewer transfers."""

import asyncio
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from telethon.errors import RPCError

from .diagnostics import record, timed
from .media import demo_photo, open_file

DOWNLOAD_IDLE_SECONDS = 60


class Transfers:
    def __init__(self, remote, numbers, *, tr, notify, display, start):
        self.remote = remote
        self.numbers = numbers
        self.tr = tr
        self.notify = notify
        self.display = display
        self.start = start
        self.media_temp = None
        self.opening = None
        self.worker = None
        self.status = ""
        self.running = False

    def close(self):
        if self.media_temp:
            self.media_temp.cleanup()
            self.media_temp = None

    def cancel(self):
        if self.worker is None:
            self.notify(self.tr("download_idle"))
            return
        self.worker.cancel()
        # A worker cancelled before its first tick never enters launch's finally.
        if not self.running:
            self.finish()
        self.notify(self.tr("download_cancelled"))

    def update_transfer(self, text):
        self.status = text
        self.display(text)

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

    def open(self, name, item, *, stream=True):
        record("attachment.open", kind=item.kind, stream=stream)
        if not item.suffix:
            record("attachment.unsupported", level=logging.WARNING)
            self.notify(self.tr("unsupported"), severity="warning")
            return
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
            await self.launch(name, item, stream)

        self.worker = self.start(launch)

    def finish(self):
        self.running = False
        self.worker = None
        self.opening = None
        self.update_transfer("")

    async def launch(self, name, item, stream):
        self.running = True
        try:
            if (
                stream
                and item.kind == "VIDEO"
                and self.remote
                and await self.stream(name, item)
            ):
                return
            record("attachment.download")
            self.update_transfer(self.tr("download_start"))
            path = await self.download_item(name, item, False, self.download_progress)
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
                self.tr("transfer_error", self.status, type(exc).__name__) + " · :logs",
                severity="error",
                timeout=12,
            )
        finally:
            self.finish()

    async def stream(self, name, item):
        failed = False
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
            return True
        record("stream.fallback", level=logging.WARNING)
        self.notify(self.tr("no_player"))
        return False
