import asyncio
from unittest.mock import AsyncMock, Mock

from telelog.model import Attachment
from telelog.transfers import Transfers


def test_cancel_before_worker_starts_and_retry(monkeypatch):
    worker = Mock()
    transfers = Transfers(
        None,
        {"chat": "0"},
        tr=lambda key: key,
        notify=Mock(),
        display=Mock(),
        start=Mock(return_value=worker),
    )
    photo = Attachment(1, "IMG", ".png")
    transfers.open("chat", photo)
    transfers.cancel()
    worker.cancel.assert_called_once()
    assert transfers.opening is None and transfers.status == ""
    launch = AsyncMock()
    monkeypatch.setattr("telelog.transfers.open_file", launch)
    transfers.open("chat", photo)
    asyncio.run(transfers.start.call_args.args[0]())
    launch.assert_awaited_once()
    path = launch.call_args.args[0]
    assert path.is_file()
    transfers.close()
    assert not path.exists()


def test_cache_isolated_by_source_and_preview():
    async def run():
        remote = Mock(download=AsyncMock())
        transfers = Transfers(
            remote,
            {"a": "0", "b": "1"},
            tr=Mock(),
            notify=Mock(),
            display=Mock(),
            start=Mock(),
        )
        try:
            item = Attachment(3, "IMG", ".jpg")
            path = await transfers.download_item("a", item, False)
            assert await transfers.download_item("a", item, False) == path
            assert await transfers.download_item("a", item, True) != path
            assert await transfers.download_item("b", item, False) != path
            assert remote.download.await_count == 3
        finally:
            transfers.close()

    asyncio.run(run())
