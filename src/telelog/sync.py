"""Chat history paging and serialized read confirmations for a session."""

import asyncio
import logging

from .diagnostics import record, timed


class HistoryLoader:
    def __init__(self, remote, chats, numbers):
        self.remote = remote
        self.chats = chats
        self.numbers = numbers
        self.loaded = set()
        self.stale = set()
        self.loading = set()
        self.exhausted = set()
        self.limit = asyncio.Semaphore(4)

    def invalidate(self):
        self.stale.update(self.loaded)
        self.exhausted.clear()

    def older_sources(self, sources):
        pending = [name for name in sources if name not in self.exhausted]
        # Advance the shallowest history first so a merged feed has no gaps.
        if not pending or not all(self.chats[name] for name in pending):
            return pending
        latest = max(self.chats[name][0].time for name in pending)
        return [name for name in pending if self.chats[name][0].time == latest]

    def reserve(self, name, older):
        if name in self.loading or (older and name in self.exhausted):
            return None
        self.loading.add(name)
        if older and name in self.loaded and self.chats[name]:
            return self.chats[name][0].id
        return 0

    async def fetch(self, name, offset, older, merge):
        try:
            async with self.limit:
                with timed("chat.history", older=older, index=self.numbers.get(name)):
                    rows = await self.remote.history(name, offset)
                record("chat.loaded", level=logging.DEBUG, count=len(rows))
        finally:
            self.loading.discard(name)
        if not rows:
            self.exhausted.add(name)
        if offset and not any(m.id < offset for m in rows):
            self.exhausted.add(name)
            return False
        current = self.chats[name]
        if not offset and rows and current and current[-1].id < min(m.id for m in rows):
            current.clear()
        merge(name, rows)
        self.loaded.add(name)
        if not offset:
            self.stale.discard(name)
        return True


class ReadReceipts:
    def __init__(self, remote, chats):
        self.remote = remote
        self.chats = chats
        self.pending = {}

    def update(self, name, max_id, count):
        record("chat.read_update", level=logging.DEBUG, remaining=count)
        if max_id < self.remote.read_max.get(name, 0):
            return False
        self.remote.read_max[name] = max_id
        self.remote.unread[name] = count
        return True

    def queue(self, name, limit):
        """Return True only when a new worker is needed for this source."""
        if limit <= self.remote.read_max.get(name, 0):
            return False
        if name in self.pending:
            self.pending[name] = max(limit, self.pending[name])
            return False
        self.pending[name] = limit
        return True

    async def flush(self, name, refresh_counts):
        try:
            while self.pending[name] > self.remote.read_max.get(name, 0):
                target = self.pending[name]
                with timed("chat.acknowledge"):
                    await self.remote.acknowledge(name, target)
                if self.remote.read_max.get(name, 0) < target:
                    remaining = sum(
                        m.id > target and not m.mine for m in self.chats[name]
                    )
                    self.update(name, target, remaining)
                    refresh_counts(name)
        finally:
            self.pending.pop(name, None)
