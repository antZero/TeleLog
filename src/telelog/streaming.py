"""Serve a single Telegram video to a local media player."""

import asyncio
import secrets
import shutil
import sys

from aiohttp import web
from telethon.errors import RPCError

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
        port = self.runner.addresses[0][1]
        return f"http://127.0.0.1:{port}{self.path}"

    async def close(self):
        await self.runner.cleanup()

    async def serve(self, request):
        doc = self.raw.document
        header = request.headers.get("Range")
        try:
            start, stop = byte_range(header, doc.size)
        except ValueError:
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
                        self.started.set()
                    offset += len(chunk)
                if offset < stop:
                    raise OSError("Incomplete video")
        except (OSError, RuntimeError, ValueError, RPCError):
            if request.transport and not request.transport.is_closing():
                request.transport.close()
                self.on_error()
        return response


async def play(url):
    # A URL passed to xdg-open would normally launch the browser.
    for name in ("mpv", "vlc", "celluloid", "gst-play-1.0"):
        if executable := shutil.which(name):
            break
    else:
        if sys.platform != "darwin":
            return False
        executable = "open"
        name = "quicktime"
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
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        stdin=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(0.5):
            return await proc.wait() == 0
    except TimeoutError:
        return True
