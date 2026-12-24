import os
from getpass import getpass
from pathlib import Path

from telethon import TelegramClient, events, functions, utils

from .folders import build_folders
from .model import Message


def client_for_user():
    folder = Path.home() / ".local/share/telelog"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.chmod(0o700)
    keys = folder / "api"
    api_id = os.getenv("TELELOG_API_ID")
    secret = os.getenv("TELELOG_API_HASH")
    if not api_id and not secret:
        if keys.exists():
            api_id, secret = keys.read_text().split()
        else:
            print("Получите API ID и API hash на https://my.telegram.org/apps")
            api_id = input("API ID: ").strip()
            secret = getpass("API hash: ").strip()
    if not api_id or not secret:
        raise ValueError("Missing credentials")
    client = TelegramClient(
        str(folder / "account"), int(api_id), secret, flood_sleep_threshold=0
    )

    def remember():
        if not os.getenv("TELELOG_API_ID") and not keys.exists():
            with keys.open("x") as file:
                keys.chmod(0o600)
                file.write(f"{api_id}\n{secret}\n")

    return client, remember


def convert(raw):
    sender = (
        "me"
        if raw.out
        else (utils.get_display_name(raw.sender) or str(raw.sender_id or "channel"))
    )
    return Message(
        raw.date.astimezone(),
        sender,
        raw.raw_text or ("[вложение]" if raw.media else "[событие]"),
        raw.id,
        getattr(raw, "sender_id", None),
    )


class Telegram:
    def __init__(self, client):
        self.client = client
        self.peers = {"saved": "me"}
        self.names = {}
        self.unread = {"saved": 0}

    async def dialogs(self):
        me = await self.client.get_me()
        self.names[me.id] = "saved"
        filters = await self.client(functions.messages.GetDialogFiltersRequest())
        dialogs = [d async for d in self.client.iter_dialogs(limit=None)]
        for dialog in dialogs:
            if dialog.id in self.names:
                continue
            name = f"{len(self.peers)} · {' '.join((dialog.name or str(dialog.id)).split())}"
            self.peers[name] = dialog.input_entity
            self.names[dialog.id] = name
            self.unread[name] = dialog.unread_count
        self.folders = build_folders(filters.filters, dialogs, self.names, me.id)

    async def history(self, name, offset=0):
        return [
            convert(m)
            async for m in self.client.iter_messages(
                self.peers[name], limit=50, offset_id=offset
            )
        ]

    async def send(self, name, body):
        raw = await self.client.send_message(
            self.peers[name], body, parse_mode=None, link_preview=False
        )
        return convert(raw)

    def listen(self, receive):
        async def handle(event):
            name = self.names.get(event.chat_id)
            if name:
                receive(name, convert(event.message))

        self.client.add_event_handler(handle, events.NewMessage())
        return handle
