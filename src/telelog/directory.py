"""Shared chat and folder identities, labels and membership for terminal and web."""

from .feeds import Feed


class ChatDirectory:
    def __init__(self, remote, folders, chats, *, demo, preferences):
        self.folders = folders
        self.remote = remote
        self.demo = demo
        self.preferences = preferences
        self.keys = (
            {name: str(peer) for peer, name in remote.names.items()} if remote else {}
        )
        self.chat_by_key = {self.chat_key(name): name for name in chats}

    @property
    def prefs(self):
        # Applying settings can replace the whole preferences object.
        return self.preferences()

    def folder_title(self, index):
        if getattr(self.remote, "archived", None) and index == len(self.folders) - 1:
            return self.prefs.tr("archive")
        if index == 0:
            return self.prefs.tr("all")
        if not self.remote and index in (1, 2):
            return self.prefs.tr("work" if index == 1 else "personal")
        return self.folders[index][0]

    def chat_key(self, name):
        if self.remote and name == "saved":
            return "saved"
        return self.keys[name] if self.remote else f"demo:{name}"

    def folder_id(self, index):
        if not self.remote or self.demo:
            return f"demo:{index}"
        folder_ids = getattr(self.remote, "folder_ids", range(len(self.folders)))
        return f"live:{self.keys.get('saved', 'saved')}:{folder_ids[index]}"

    def sources(self, feed):
        ids = self.prefs.feeds.get(feed.folder, {}).get(feed.title, [])
        archived = getattr(self.remote, "archived", set())
        return [
            self.chat_by_key[key]
            for key in ids
            if key in self.chat_by_key
            and (self.chat_by_key[key] in archived) == feed.folder.endswith(":archive")
        ]

    def alias(self, name):
        if isinstance(name, Feed):
            return None
        return self.prefs.aliases.get(self.chat_key(name))

    def label(self, name):
        return self.alias(name) or (
            name.partition(" · ")[2]
            if self.remote and not self.demo and name != "saved"
            else name
        )

    def list_rows(self, folder, overview):
        _, names = self.folders[folder]
        unread = self.remote.unread if self.remote else {}
        rows = []
        if overview:
            header = self.prefs.tr("folders")
            for i, (label, items) in enumerate(self.folders):
                rows.append((i, self.folder_title(i), len(items)))
        else:
            header = f"{folder} · {self.folder_title(folder)}"
            for name in names:
                label = self.label(name)
                rows.append((name, label, unread.get(name) or ""))
            if self.prefs.unread_first:
                rows.sort(key=lambda row: not row[2])
            key_folder = self.folder_id(folder)
            feeds = [
                Feed(key_folder, key) for key in self.prefs.feeds.get(key_folder, {})
            ]
            rows[:0] = [
                (
                    feed,
                    feed.title,
                    sum(unread.get(n, 0) for n in self.sources(feed)) or "",
                )
                for feed in feeds
            ]
        if not overview and self.prefs.unread_only:
            header += " · " + self.prefs.tr("web_unread_only")
            rows = [row for row in rows if row[2]]
        empty = (
            self.prefs.tr("no_unread")
            if not overview and self.prefs.unread_only
            else self.prefs.tr("empty_folder")
        )
        return header, rows, empty

    def feed_data(self, index):
        archive = getattr(self.remote, "archived", set())
        in_archive = bool(archive and index == len(self.folders) - 1)
        _, names = self.folders[index if in_archive else 0]
        folder = self.folder_id(index)
        feeds = self.prefs.feeds.get(folder, {})
        chats = {self.chat_key(name): self.label(name) for name in names}
        for members in feeds.values():
            for key in members:
                if key not in chats:
                    name = self.chat_by_key.get(key)
                    if not name or (name in archive) == in_archive:
                        chats[key] = (
                            self.label(name) if name else self.prefs.tr("unavailable")
                        )
        return {
            "folder": folder,
            "index": index,
            "title": self.folder_title(index),
            "chats": chats,
            "groups": [
                {
                    "title": self.folder_title(i),
                    "ids": [
                        self.chat_key(n) for n in members if self.chat_key(n) in chats
                    ],
                }
                for i, (_, members) in enumerate(self.folders)
                if i and (not archive or i != len(self.folders) - 1)
            ]
            if not in_archive
            else [],
            "feeds": {
                title: [key for key in members if key in chats]
                for title, members in feeds.items()
            },
            **self.prefs.feed_options(folder),
        }
