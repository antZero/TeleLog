"""Selection and reader position, independent of terminal widgets."""

from dataclasses import dataclass

from .model import Message


@dataclass
class ReadingPosition:
    # None follows the newest post. A reader retains its original return point.
    post: Message | None = None
    reading: Message | None = None
    expanded: bool = False
    origin: Message | None = None
    scroll_y: float = 0

    def reset(self):
        self.post = self.reading = self.origin = None
        self.expanded = False
        self.scroll_y = 0

    def open_reader(self, rows, scroll_y):
        self.scroll_y = scroll_y
        self.reading = self.post if self.post in rows else rows[-1]
        self.origin = self.reading

    def close_reader(self, rows):
        self.reading = None
        if self.post is None and rows and self.origin != rows[-1]:
            self.post = self.origin
        self.origin = None
        return self.scroll_y

    def step_reader(self, rows, step):
        index = rows.index(self.reading) + step
        if not 0 <= index < len(rows):
            return False
        self.reading = rows[index]
        return True

    def toggle(self, latest):
        self.expanded = not self.expanded
        if self.post is None:
            self.post = latest
        if not self.expanded and self.post == latest:
            self.post = None

    def move(self, rows, index, step, compact):
        target = max(0, min(len(rows) - 1, index + step))
        follow = (target == index and step > 0) or (compact and target == len(rows) - 1)
        self.post = None if follow else rows[target]
        self.expanded = False
        return target

    def remap(self, resolve):
        if self.post is not None:
            self.post = resolve(self.post)
        if self.reading is not None:
            self.reading = resolve(self.reading)
        if self.origin is not None:
            self.origin = resolve(self.origin)

    def regroup(self, rows):
        def grouped(old):
            if not old.source:
                return old
            return next((row for row in rows if old == row or old in row.copies), old)

        self.remap(grouped)

    def refresh_albums(self, name, rows):
        albums = {m.album: m for m in rows if m.album and m.source in (None, name)}
        self.remap(
            lambda old: (
                albums.get(old.album, old) if old.source in (None, name) else old
            )
        )

    def edited(self, message_id, updated, messages, index):
        self.remap(lambda old: updated if old.id == message_id else old)
        if updated is None:
            self.expanded = False
            if self.post is None and index < len(messages):
                self.post = messages[index]
