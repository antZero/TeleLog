"""Serve a single Telegram video to a local media player."""

import asyncio
import logging
import secrets
import shutil
import sys
import time

from aiohttp import web
from telethon.errors import RPCError

from .diagnostics import record
from .process import desktop_env

BLOCK = 128 * 1024


def byte_range(header, size):
    if header is None:
        return 0, size
    if not header.startswith("bytes="):
        raise ValueError
    first, sep, last = header[6:].partition("-")
    if not sep or not (first + last).isascii() or not (first + last).isdigit():
        raise ValueError
    if first:
        start = int(first)
        stop = min(size, int(last) + 1) if last else size
    else:
        start = max(0, size - int(last))
        stop = size
    if start >= stop:
        raise ValueError
    return start, stop


class VideoStream:
    def __init__(self, client, raw, on_error):
        self.started = asyncio.Event()
        self.failed = asyncio.Event()
        self.startup_done = asyncio.Event()
        self.created = time.monotonic()
        self.client = client
        self.raw = raw
        self.on_error = on_error
        self.path = "/" + secrets.token_urlsafe(32) + "/video"
        app = web.Application()
        app.router.add_get(self.path, self.serve)
        self.runner = web.AppRunner(
            app, access_log=None, handler_cancellation=True, shutdown_timeout=1
        )

    async def start(self):
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        record("stream.ready", bytes=self.raw.document.size)
        port = self.runner.addresses[0][1]
        return f"http://127.0.0.1:{port}{self.path}"

    async def close(self):
        await self.runner.cleanup()
        record("stream.closed")

    async def serve(self, request):
        doc = self.raw.document
        header = request.headers.get("Range")
        try:
            start, stop = byte_range(header, doc.size)
        except ValueError:
            record("stream.range_invalid", level=logging.WARNING)
            raise web.HTTPRequestRangeNotSatisfiable(
                headers={"Content-Range": f"bytes */{doc.size}"}
            ) from None
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Type": doc.mime_type,
            "Content-Length": str(stop - start),
            "Cache-Control": "no-store",
        }
        if header is not None:
            headers["Content-Range"] = f"bytes {start}-{stop - 1}/{doc.size}"
        record("stream.request", method=request.method, start=start, stop=stop)
        response = web.StreamResponse(status=206 if header else 200, headers=headers)
        await response.prepare(request)
        if request.method == "HEAD":
            return response
        offset = start - start % BLOCK
        try:
            async with self.client.iter_download(
                doc, offset=offset, request_size=BLOCK
            ) as chunks:
                iterator = aiter(chunks)
                while offset < stop:
                    async with asyncio.timeout(30):
                        chunk = await anext(iterator, None)
                    if not chunk:
                        break
                    data = chunk[max(0, start - offset) : stop - offset]
                    if data:
                        await response.write(data)
                        if not self.started.is_set():
                            record(
                                "stream.first_bytes",
                                bytes=len(data),
                                elapsed_ms=int(
                                    (time.monotonic() - self.created) * 1000
                                ),
                            )
                            self.started.set()
                            self.startup_done.set()
                    offset += len(chunk)
                if offset < stop:
                    raise OSError("Incomplete video")
            record("stream.complete", bytes=stop - start)
        except asyncio.CancelledError:
            record("stream.request_cancelled", offset=offset)
            raise
        except (OSError, RuntimeError, ValueError, RPCError) as exc:
            record(
                "stream.read_failed",
                level=logging.ERROR,
                error=type(exc).__name__,
                offset=offset,
            )
            if request.transport and not request.transport.is_closing():
                request.transport.close()
                self.fail()
        return response

    def fail(self):
        if not self.failed.is_set():
            self.failed.set()
            self.startup_done.set()
            self.on_error()


_monitors = set()


async def player_lines(output):
    # Progress uses carriage returns. Keep partial diagnostics across pipe reads.
    pending = b""
    while chunk := await output.read(4096):
        *lines, pending = (pending + chunk.replace(b"\r", b"\n")).split(b"\n")
        for line in lines:
            yield line
        if len(pending) > 16384:
            yield pending
            pending = b""
    if pending:
        yield pending


async def monitor(proc, name):
    # Player output may contain the private stream URL. Only log known categories.
    started = time.monotonic()
    errors = set()
    if getattr(proc, "stdout", None) is not None:
        closed = False
        async for line in player_lines(proc.stdout):
            text = line.decode("utf-8", "replace").lower().strip()
            if name == "gst-play-1.0":
                if "output window was closed" in text:
                    closed = True
                    record("player.window_closed", player=name)
                    continue
                # gst-play also prefixes the following debug line with ERROR.
                if closed and text.startswith("error debug information:"):
                    continue
            for kind, terms in (
                (
                    "decoder",
                    (
                        "missing decoder",
                        "no decoder",
                        "missing plugin",
                        "no suitable decoder",
                        "отсутствует декодер",
                    ),
                ),
                (
                    "display",
                    (
                        "cannot open display",
                        "could not initialise",
                        "failed to create video output",
                        "could not initialize",
                    ),
                ),
                (
                    "connection",
                    ("connection refused", "failed to connect", "connection reset"),
                ),
                ("timeout", ("timed out", "timeout")),
                (
                    "format",
                    (
                        "invalid data",
                        "could not determine type",
                        "not-negotiated",
                        "corrupt",
                    ),
                ),
                ("player_error", ("error ", "error:", "ошибка:")),
            ):
                if kind not in errors and any(term in text for term in terms):
                    errors.add(kind)
                    record(
                        "player.diagnostic",
                        level=logging.WARNING,
                        player=name,
                        reason=kind,
                    )
    code = await proc.wait()
    ok = code == 0 and not (name == "gst-play-1.0" and "player_error" in errors)
    record(
        "player.exit",
        level=logging.INFO if ok else logging.ERROR,
        player=name,
        code=code,
        elapsed_ms=int((time.monotonic() - started) * 1000),
    )
    return ok


async def play(url, on_failure=None):
    # A URL passed to xdg-open would normally launch the browser.
    for name in ("mpv", "vlc", "celluloid", "gst-play-1.0"):
        if executable := shutil.which(name):
            break
    else:
        if sys.platform != "darwin":
            record("player.not_found", level=logging.WARNING)
            return False
        executable = "open"
        name = "quicktime"
    record("player.launch", player=name)
    proc = await asyncio.create_subprocess_exec(
        executable,
        *(
            ["--no-interactive"]
            if name == "gst-play-1.0"
            else ["-a", "QuickTime Player"]
            if name == "quicktime"
            else []
        ),
        url,
        stdout=asyncio.subprocess.PIPE,
        env=desktop_env(),
        stderr=asyncio.subprocess.STDOUT,
        stdin=asyncio.subprocess.DEVNULL,
    )
    task = asyncio.create_task(monitor(proc, name))
    _monitors.add(task)
    task.add_done_callback(_monitors.discard)
    done, _ = await asyncio.wait([task], timeout=0.5)
    if done:
        return task.result()

    def finished(result):
        if not result.cancelled() and not result.result() and on_failure:
            on_failure()

    task.add_done_callback(finished)
    record("player.running", player=name)
    return True
