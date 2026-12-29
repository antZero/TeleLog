import asyncio
from dataclasses import replace
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from textual.widgets import Input, Static

from telelog.cli import TeleLog
from telelog.media import Gallery
from telelog.model import group_posts
from telelog.telegram import convert


def test_album():
    def photo(i, caption):
        return convert(
            SimpleNamespace(
                id=i,
                photo=True,
                grouped_id=90,
                raw_text=caption,
                out=True,
                date=datetime.now(),
            )
        )

    posts = group_posts([photo(1, ""), photo(2, "caption")])
    assert len(posts) == 1 and posts[0].display_body() == "[IMG×2] caption"


def test_gallery(monkeypatch):
    launch = AsyncMock()
    zoom = AsyncMock(side_effect=[11, 0, 11, 0])
    monkeypatch.setattr("telelog.media.photo_window", zoom)
    monkeypatch.setattr("telelog.transfers.open_file", launch)

    async def session():
        app = TeleLog()
        async with app.run_test(size=(80, 17)) as pilot:
            app.switch("coffee")
            field = app.query_one(Input)
            field.value = "черновик"
            assert app.transfers.media_temp is None
            await pilot.press("f10")
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, Gallery)
            assert "▀" in app.screen.query_one("#picture", Static).content.plain
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert app.screen.index == 1 and zoom.await_count == 2
            await pilot.press("left")
            await pilot.press("right")
            await app.workers.wait_for_complete()
            assert app.screen.index == 1
            await pilot.press("ctrl+o")
            await app.workers.wait_for_complete()
            launch.assert_awaited_once()
            path = launch.call_args.args[0]
            assert path.exists() and path.name.endswith("-2-0.png")
            await pilot.press("left", "escape")
            assert not isinstance(app.screen, Gallery)
            assert field.value == "черновик"
            await pilot.press("ctrl+o")
            await app.workers.wait_for_complete()
            assert launch.await_count == 1
            assert isinstance(app.screen, Gallery) and app.screen.index == 1
            assert zoom.await_count == 4
            await pilot.press("escape")
        assert not path.exists()

    asyncio.run(session())


def test_live_download(tmp_path):
    from telelog.telegram import Telegram

    photo = SimpleNamespace(
        sizes=[
            SimpleNamespace(w=w, type=t)
            for w, t in [(320, "m"), (800, "x"), (1280, "y")]
        ]
    )
    raw = SimpleNamespace(
        id=42,
        photo=photo,
        media=SimpleNamespace(),
        raw_text="Caption",
        out=True,
        date=datetime.now(),
    )
    client = AsyncMock()
    client.get_messages.return_value = raw
    remote = Telegram(client)
    post = convert(raw)
    assert post.display_body() == "[IMG] Caption"
    client.download_media.assert_not_called()
    for preview, expected in [(True, "x"), (False, None)]:
        asyncio.run(
            remote.download("saved", post.attachments[0], tmp_path / "test", preview)
        )
        assert client.download_media.await_args.kwargs["thumb"] == expected


def test_transfer_progress(monkeypatch):
    async def session():
        app = TeleLog()
        finish = asyncio.Event()

        async def download(name, item, preview, progress):
            progress(8_000_000, 16_000_000)
            await finish.wait()
            return "test.mp4"

        launch = AsyncMock()
        monkeypatch.setattr("telelog.transfers.open_file", launch)
        monkeypatch.setattr(
            app.transfers, "download_item", AsyncMock(side_effect=download)
        )
        async with app.run_test() as pilot:
            app.switch("coffee")

            post = app.chats["coffee"][-1]
            app.chats["coffee"][-1] = replace(post, attachments=post.attachments[:1])
            await pilot.press("ctrl+o", "ctrl+o")
            widget = app.query_one("#transfer", Static)
            assert widget.display and "50%" in widget.content
            assert app.transfers.download_item.await_count == 1
            finish.set()
            await app.workers.wait_for_complete()
            assert not widget.display
            launch.assert_awaited_once()

    asyncio.run(session())


def test_stalled_download(monkeypatch):
    from telelog.demo import Demo

    async def session():
        remote = Demo()
        app = TeleLog(remote=remote)
        launch = AsyncMock()
        monkeypatch.setattr("telelog.transfers.open_file", launch)

        async def stall(name, item, path, preview, progress):
            path.write_bytes(b"x")
            progress(1, 10)
            await asyncio.Event().wait()

        async with app.run_test() as pilot:
            app.switch("files")
            await app.workers.wait_for_complete()
            original = remote.download
            monkeypatch.setattr(remote, "download", stall)
            await pilot.press("ctrl+o")
            assert app.transfers.opening and "10%" in app.transfer
            app.query_one(Input).value = ":download cancel"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert not app.transfers.opening and not app.transfer
            monkeypatch.setattr("telelog.transfers.DOWNLOAD_IDLE_SECONDS", 0.03)
            await pilot.press("ctrl+o")
            await app.workers.wait_for_complete()
            assert not app.transfers.opening and not app.transfer
            launch.assert_not_awaited()
            monkeypatch.setattr(remote, "download", original)
            await pilot.press("ctrl+o")
            await app.workers.wait_for_complete()
            launch.assert_awaited_once()

    asyncio.run(session())
