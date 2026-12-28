import asyncio
import logging
import os
from getpass import getpass
from pathlib import Path

from telethon import TelegramClient, events, functions, types, utils

from .diagnostics import record
from .folders import build_folders
from .i18n import startup_text
from .media import attachment
from .model import Message, Reaction
from .streaming import VideoStream, play


class SessionClient(TelegramClient):
    # Telethon 1.x has no public reconnect event.
    on_reconnected = None

    async def _handle_auto_reconnect(self):
        await super()._handle_auto_reconnect()
        if self.on_reconnected:
            self.on_reconnected()


def client_for_user(translate=startup_text):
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
            print(translate("credentials"))
            api_id = input("API ID: ").strip()
            secret = getpass("API hash: ").strip()
    if not api_id or not secret:
        raise ValueError("Missing credentials")
    client = SessionClient(
        str(folder / "account"), int(api_id), secret, flood_sleep_threshold=0
    )

    def remember():
        if not os.getenv("TELELOG_API_ID") and not keys.exists():
            with keys.open("x") as file:
                keys.chmod(0o600)
                file.write(f"{api_id}\n{secret}\n")

    return client, remember


class UnsupportedReactions(ValueError):
    pass


def reaction_counts(reactions):
    return (
        tuple(
            Reaction(item.reaction.emoticon, item.count, item.chosen_order is not None)
            for item in reactions.results
            if isinstance(item.reaction, types.ReactionEmoji) and item.count
        )
        if reactions
        else ()
    )


def convert(raw, translate=startup_text):
    sender = (
        "me"
        if raw.out
        else (utils.get_display_name(raw.sender) or str(raw.sender_id or "channel"))
    )
    items = attachment(raw)
    return Message(
        raw.date.astimezone(),
        sender,
        raw.raw_text
        or (
            ""
            if items
            else translate("attachment")
            if raw.media
            else translate("event")
        ),
        raw.id,
        getattr(raw, "sender_id", None),
        getattr(raw, "grouped_id", None),
        items,
        reply_to=getattr(raw, "reply_to_msg_id", None),
        reactions=reaction_counts(getattr(raw, "reactions", None)),
        outgoing=bool(raw.out),
    )


class Telegram:
    def __init__(self, client, translate=startup_text):
        self.translate = translate
        self.client = client
        self.peers = {"saved": "me"}
        self.names = {}
        self.archived = set()
        self.unread = {"saved": 0}
        self.read_max = {}
        self.video = None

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
            self.read_max[name] = dialog.dialog.read_inbox_max_id
        self.folder_ids = [0] + [
            rule.id for rule in filters.filters if hasattr(rule, "id")
        ]
        self.folders = build_folders(filters.filters, dialogs, self.names, me.id)
        if len(self.folders) > len(self.folder_ids):
            self.folder_ids.append("archive")
            self.archived = set(self.folders[-1][1])

    async def history(self, name, offset=0):
        return [
            convert(m, self.translate)
            async for m in self.client.iter_messages(
                self.peers[name], limit=50, offset_id=offset
            )
        ]

    async def search(self, name, query):
        async for message in self.client.iter_messages(
            self.peers[name], search=query, limit=None
        ):
            yield convert(message, self.translate)

    async def context(self, name, message_id):
        return [
            convert(message, self.translate)
            async for message in self.client.iter_messages(
                self.peers[name], offset_id=message_id, add_offset=-11, limit=21
            )
        ]

    async def media_message(self, name, item):
        raw = await self.client.get_messages(self.peers[name], ids=item.message_id)
        if (
            not raw
            or item not in attachment(raw)
            or getattr(raw.media, "ttl_seconds", None)
        ):
            raise ValueError
        return raw

    async def stop_video(self):
        if self.video is not None:
            video, self.video = self.video, None
            await video.close()

    async def stream_video(self, name, item, on_error):
        record("stream.fetch_metadata")
        raw = await self.media_message(name, item)
        if not raw.document.size:
            record("stream.unknown_size", level=logging.WARNING)
            return False
        await self.stop_video()
        video = self.video = VideoStream(self.client, raw, on_error)

        def failed():
            if self.video is video:
                video.fail()

        try:
            url = await video.start()
            if await play(url, failed):
                try:
                    async with asyncio.timeout(20):
                        await video.startup_done.wait()
                except TimeoutError:
                    record("stream.start_timeout", level=logging.ERROR, seconds=20)
                    video.fail()
                if video.failed.is_set():
                    await self.stop_video()
                return True
        except OSError as exc:
            record(
                "stream.launch_failed",
                level=logging.ERROR,
                error=type(exc).__name__,
                errno=exc.errno,
            )
        await self.stop_video()
        return False

    async def download(self, name, item, path, preview, progress=None):
        raw = await self.media_message(name, item)
        thumb = None
        if preview and raw.photo:
            sizes = [s for s in raw.photo.sizes if getattr(s, "w", 0) and s.w <= 800]
            if sizes:
                thumb = max(sizes, key=lambda s: s.w).type
        with path.open("wb") as output:
            if not await self.client.download_media(
                raw, file=output, thumb=thumb, progress_callback=progress
            ):
                raise OSError

    async def send(self, name, body, *, reply_to=None):
        options = {"reply_to": reply_to} if reply_to is not None else {}
        raw = await self.client.send_message(
            self.peers[name], body, parse_mode=None, link_preview=False, **options
        )
        return convert(raw, self.translate)

    async def upload(self, name, path, *, photo, caption, reply_to, progress):
        raw = await self.client.send_file(
            self.peers[name],
            path,
            force_document=not photo,
            caption=caption,
            parse_mode=None,
            reply_to=reply_to,
            progress_callback=progress,
        )
        return convert(raw, self.translate)

    async def change_message(self, name, target, body):
        peer = self.peers[name]
        raw = await self.client.get_messages(peer, ids=target.id)
        # Non-channel Telegram IDs are not scoped to the supplied dialog.
        if (
            not raw
            or not target.mine
            or not raw.out
            or raw.id != target.id
            or self.names.get(raw.chat_id) != name
            or getattr(raw, "grouped_id", None)
            or getattr(raw, "action", None)
            or (raw.raw_text or "") != target.body
        ):
            raise ValueError
        if body is None:
            await self.client.delete_messages(peer, [target.id], revoke=True)
        else:
            await self.client.edit_message(
                peer,
                target.id,
                body,
                parse_mode=None,
                link_preview=bool(raw.web_preview),
            )

    async def react(self, name, message_id, emoji):
        peer = self.peers[name]
        raw = await self.client.get_messages(peer, ids=message_id)
        if not raw:
            raise ValueError
        existing = raw.reactions
        if existing:
            chosen = [
                r.reaction for r in existing.results if r.chosen_order is not None
            ]
            if (
                existing.min
                or len(chosen) > 1
                or any(not isinstance(r, types.ReactionEmoji) for r in chosen)
            ):
                raise UnsupportedReactions
        result = await self.client(
            functions.messages.SendReactionRequest(
                peer=peer,
                msg_id=message_id,
                reaction=[types.ReactionEmoji(emoji)] if emoji else [],
            )
        )
        for update in getattr(result, "updates", ()):
            if (
                isinstance(update, types.UpdateMessageReactions)
                and update.msg_id == message_id
                and not update.reactions.min
            ):
                return reaction_counts(update.reactions)
        raw = await self.client.get_messages(peer, ids=message_id)
        if not raw:
            raise ValueError
        return reaction_counts(raw.reactions)

    async def acknowledge(self, name, max_id):
        await self.client.send_read_acknowledge(self.peers[name], max_id=max_id)

    async def refresh_counts(self, update):
        async for dialog in self.client.iter_dialogs(limit=None):
            name = self.names.get(dialog.id)
            if name and name != "saved":
                update(name, dialog.dialog.read_inbox_max_id, dialog.unread_count)

    def listen(self, receive, update, reconnect, reactions):
        async def read(event):
            name = self.names.get(event.chat_id)
            raw = event.original_update
            if name and not event.contents and not getattr(raw, "top_msg_id", None):
                update(name, event.max_id, raw.still_unread_count)

        self.client.on_reconnected = reconnect
        self.client.add_event_handler(read, events.MessageRead(inbox=True))

        async def handle(event):
            name = self.names.get(event.chat_id)
            if name:
                receive(name, convert(event.message, self.translate))

        async def changed(event):
            name = self.names.get(utils.get_peer_id(event.peer))
            if name:
                reactions(
                    name,
                    event.msg_id,
                    reaction_counts(event.reactions),
                    event.reactions.min,
                )

        self.client.add_event_handler(changed, events.Raw(types.UpdateMessageReactions))
        self.client.add_event_handler(handle, events.NewMessage())
        return handle, read, changed
