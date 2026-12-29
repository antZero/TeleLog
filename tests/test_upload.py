import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from PIL import Image
from textual.widgets import Input

from telelog.cli import TeleLog
from telelog.demo import Demo
from telelog.startup import Start
from telelog.telegram import Telegram
from telelog.upload import UploadDialog


def test_demo_upload(tmp_path):
    path = tmp_path / "проба 1.txt"
    path.write_text("demo")

    async def run():
        demo = Demo()
        app = TeleLog(remote=demo, start=Start.saved)
        async with app.run_test(size=(120, 16)) as pilot:
            await app.workers.wait_for_complete()
            draft = app.query_one(Input)
            draft.value = "unsent"
            await pilot.press("ctrl+r", "ctrl+t")
            dlg = app.screen
            assert isinstance(dlg, UploadDialog)
            dlg.query_one("#path", Input).value = str(path)
            await pilot.press("enter")
            assert dlg.checked and len(app.posts()) == 2
            dlg.query_one("#caption", Input).value = "[red] caption"
            await pilot.press("ctrl+s")
            await app.workers.wait_for_complete()
            row = app.posts()[-1]
            assert row.body == "[red] caption" and row.reply_to == 2
            assert draft.value == "unsent" and not app.replies
            assert row.attachments[0].kind == "FILE"
            path.unlink()
            dest = await app.transfers.download_item("saved", row.attachments[0], False)
            assert dest.read_text() == "demo"
            snapshot = demo.uploads["saved", row.id]
        assert not snapshot.exists()

    asyncio.run(run())


def test_photo_review_and_retry(tmp_path):
    path = tmp_path / "image 1.png"
    Image.new("RGB", (8, 8)).save(path)

    async def run():
        demo = Demo()
        app = TeleLog(remote=demo, start=Start.saved)
        async with app.run_test(size=(110, 15)) as pilot:
            await app.workers.wait_for_complete()
            app.query_one(Input).value = f':photo "{path}"'
            await pilot.press("enter")
            dlg = app.screen
            assert dlg.checked and dlg.photo
            path.write_bytes(path.read_bytes() + b"extra")
            await pilot.press("ctrl+s")
            await app.workers.wait_for_complete()
            assert dlg.checked is None and len(app.posts()) == 2
            await pilot.press("enter")
            upload = demo.upload
            demo.upload = AsyncMock(side_effect=OSError)
            await pilot.press("ctrl+s")
            await app.workers.wait_for_complete()
            assert app.screen == dlg and not dlg.busy
            demo.upload = upload
            await pilot.press("ctrl+s")
            await app.workers.wait_for_complete()
            assert app.posts()[-1].attachments[0].kind == "IMG"

    asyncio.run(run())


def test_invalid_path_and_cancel(tmp_path):
    async def run():
        demo = Demo()
        demo.upload = AsyncMock()
        app = TeleLog(remote=demo, start=Start.saved)
        async with app.run_test() as pilot:
            app.query_one(Input).value = f":file {tmp_path}"
            await pilot.press("enter", "ctrl+s", "escape")
            assert not isinstance(app.screen, UploadDialog)
            demo.upload.assert_not_called()

    asyncio.run(run())


def test_upload_telegram(tmp_path):
    async def run():
        raw = SimpleNamespace(
            id=5,
            raw_text="caption",
            out=True,
            date=datetime.now(UTC),
            photo=True,
            reply_to_msg_id=3,
        )
        client = Mock(send_file=AsyncMock(return_value=raw))
        remote = Telegram(client)
        progress = Mock()
        for photo in (True, False):
            path = tmp_path / "image.png"
            msg = await remote.upload(
                "saved",
                path,
                photo=photo,
                caption="caption",
                reply_to=3,
                progress=progress,
            )
            assert msg.id == 5
            client.send_file.assert_awaited_with(
                "me",
                path,
                force_document=not photo,
                parse_mode=None,
                caption="caption",
                reply_to=3,
                progress_callback=progress,
            )

    asyncio.run(run())
