import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from aiohttp import ClientSession

from telelog.streaming import BLOCK, VideoStream


class Chunks:
    def __init__(self, data, offset, request_size):
        self.data = data
        self.offset = offset
        self.step = request_size

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def __aiter__(self):
        for offset in range(self.offset, len(self.data), self.step):
            yield self.data[offset : offset + self.step]


def test_range_stream():
    async def session():
        data = bytes(range(256)) * 1500
        raw = SimpleNamespace(
            document=SimpleNamespace(size=len(data), mime_type="video/mp4")
        )
        client = Mock()
        client.iter_download.side_effect = lambda doc, **kw: Chunks(data, **kw)
        error = Mock()
        stream = VideoStream(client, raw, error)
        url = await stream.start()
        try:
            async with ClientSession() as http:
                async with http.head(url) as head:
                    assert head.content_length == len(data)
                    assert not stream.started.is_set()
                async with http.get(url + "bad") as bad:
                    assert bad.status == 404
                async with http.get(url, headers={"Range": "bytes=500000-"}) as invalid:
                    assert invalid.status == 416
                client.iter_download.assert_not_called()
                for spec, expected in [
                    ("bytes=131075-262145", data[131075:262146]),
                    ("bytes=-22", data[-22:]),
                    ("bytes=33-", data[33:]),
                ]:
                    async with http.get(url, headers={"Range": spec}) as response:
                        assert response.status == 206
                        assert await response.read() == expected
                        assert stream.started.is_set()
                assert client.iter_download.call_args_list[0].kwargs["offset"] == BLOCK
                async with http.get(url) as response:
                    assert await response.read() == data
                error.assert_not_called()
        finally:
            await stream.close()

    asyncio.run(session())


def test_video_opens_without_full_download(monkeypatch):
    from unittest.mock import AsyncMock

    from telelog.cli import TeleLog
    from telelog.model import Attachment
    from telelog.telegram import Telegram

    async def session():
        remote = Telegram(Mock())
        remote.folders = [("Все", ["saved"])]
        remote.history = AsyncMock(return_value=[])
        remote.stream_video = AsyncMock(return_value=True)
        app = TeleLog(remote=remote)
        app.transfers.download_item = AsyncMock(return_value="test.mp4")
        launch = AsyncMock()
        monkeypatch.setattr("telelog.transfers.open_file", launch)
        async with app.run_test():
            item = Attachment(4, "VIDEO", ".mp4")
            app.open_item(item)
            await app.workers.wait_for_complete()
            remote.stream_video.assert_awaited_once()
            app.transfers.download_item.assert_not_called()
            remote.stream_video.return_value = False
            app.open_item(item)
            await app.workers.wait_for_complete()
            launch.assert_awaited_once_with("test.mp4")

    asyncio.run(session())


def test_player_disconnect_cancels_download():
    async def session():
        closed = asyncio.Event()

        class Slow(Chunks):
            async def __aiter__(self):
                yield b"a" * BLOCK
                await asyncio.Event().wait()

            async def __aexit__(self, *args):
                closed.set()

        client = Mock()
        client.iter_download.return_value = Slow(b"", 0, BLOCK)
        raw = SimpleNamespace(
            document=SimpleNamespace(size=BLOCK * 10, mime_type="video/mp4")
        )
        error = Mock()
        stream = VideoStream(client, raw, error)
        url = await stream.start()
        try:
            async with ClientSession() as http, http.get(url) as response:
                assert await response.content.readexactly(1) == b"a"
            await asyncio.wait_for(closed.wait(), 2)
            error.assert_not_called()
        finally:
            await stream.close()

    asyncio.run(session())


def test_gstreamer_player(monkeypatch):
    from unittest.mock import AsyncMock

    from telelog.streaming import play

    monkeypatch.setattr(
        "telelog.streaming.shutil.which",
        lambda name: "/usr/bin/" + name if name in {"totem", "gst-play-1.0"} else None,
    )
    spawn = AsyncMock(return_value=SimpleNamespace(wait=AsyncMock(return_value=0)))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    url = "http://127.0.0.1:8000/test"
    assert asyncio.run(play(url))
    assert spawn.call_args.args == ("/usr/bin/gst-play-1.0", "--no-interactive", url)
