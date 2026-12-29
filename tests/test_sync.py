import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from telelog.model import Message
from telelog.sync import HistoryLoader, ReadReceipts


def test_coalesced_receipts_and_external_read():
    async def run():
        remote = SimpleNamespace(unread={"a": 4}, read_max={})
        rows = [Message(datetime.now(), "alex", "test", id=i) for i in range(1, 5)]
        receipts = ReadReceipts(remote, {"a": rows})
        calls = []

        async def acknowledge(name, target):
            calls.append(target)
            if target == 1:
                assert not receipts.queue(name, 3)
                assert not receipts.queue(name, 2)
            else:
                receipts.update(name, 4, 0)

        remote.acknowledge = acknowledge
        assert receipts.queue("a", 1)
        await receipts.flush("a", Mock())
        assert calls == [1, 3] and not receipts.pending
        assert not receipts.update("a", 2, 2)
        assert remote.unread["a"] == 0 and remote.read_max["a"] == 4

    asyncio.run(run())


def test_feed_pagination_advances_shallowest_sources():
    first = Message(datetime.now(), "alex", "test", id=1)
    later = Message(first.time + timedelta(hours=2), "alex", "test", id=5)
    loader = HistoryLoader(None, {"a": [first], "b": [later], "c": [later]}, {})
    loader.loaded.update(["a", "b", "c"])
    assert loader.older_sources(["a", "b", "c"]) == ["b", "c"]
    loader.exhausted.add("c")
    assert loader.older_sources(["a", "b", "c"]) == ["b"]
    assert loader.reserve("b", True) == 5
    assert loader.reserve("b", True) is None
    loader.invalidate()
    assert not loader.exhausted and loader.stale == loader.loaded
