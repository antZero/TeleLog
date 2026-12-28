"""Offline conversations for interactive demos and reproducible screenshots."""

import asyncio
import secrets
import shutil
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from aiohttp import web

from .diagnostics import record
from .media import FORMATS, demo_photo
from .model import Attachment, Message
from .preferences import Preferences
from .streaming import play


@dataclass
class DemoPreferences(Preferences):
    feeds: dict[str, dict[str, list[str]]] = field(
        default_factory=lambda: {
            "demo:0": {
                "Morning Brief": ["demo:orbit", "demo:fieldnotes", "demo:studio"]
            },
            "demo:1": {"Release Watch": ["demo:backend", "demo:ops"]},
            "demo:2": {"Observatory": ["demo:orbit", "demo:fieldnotes"]},
        }
    )
    feed_dedup: dict[str, list[str]] = field(
        default_factory=lambda: {"demo:0": ["Morning Brief"]}
    )

    @staticmethod
    def path():
        return Preferences.path().with_name("demo.json")


RELEASE = (
    "Release 2.4 is ready for the evening window. The new offline maps cover all "
    "six trails, including the north ridge. Download the route pack before leaving town."
)
REPORT = (
    "Field report 017   /   Pine Ridge Observatory\n\n"
    "At 04:20 the last clouds cleared the east ridge. The camera picked up a faint green arc "
    "above the tree line. Twelve minutes later it stretched across the whole valley.\n\n"
    "We compared the timestamps from both stations. The west camera was running 18 seconds "
    "fast, which explains why the frames looked out of order in yesterday’s cut.\n\n"
    "Tonight we will move the second tripod closer to the lake to catch the reflection. "
    "Meet at the lower gate at 21:30. Bring a red light and a spare battery."
)


class Demo:
    def __init__(self):
        self.now = datetime(2026, 4, 17, 9, 42, tzinfo=UTC)
        self.records = {}
        self.unread = {}
        self.read_max = {}
        self.upload_dir = None
        self.uploads = {}
        self.video = None
        self.sequence = 0
        self._seed()
        self.last_ids = {name: rows[-1].id for name, rows in self.records.items()}
        self.peers = list(self.records)
        self.names = {f"demo:{name}": name for name in self.peers}
        self.folders = [
            ("All", self.peers),
            ("Engineering", ["backend", "ops", "studio"]),
            ("Channels", ["orbit", "fieldnotes", "studio"]),
            ("Friends", ["alex", "coffee"]),
            ("Media", ["coffee", "screening", "files"]),
        ]

    def _seed(self):
        def chat(name, unread, rows):
            self.records[name] = [
                Message(
                    self.now - timedelta(minutes=minutes),
                    sender,
                    body,
                    id=i,
                    **(extra[0] if extra else {}),
                )
                for i, (minutes, sender, body, *extra) in enumerate(rows, 1)
            ]
            self.unread[name] = unread
            self.read_max[name] = len(rows) - unread

        archive = []
        for i in range(105):
            service = ("tiles", "routing", "search", "weather", "sync")[i % 5]
            archive.append(
                (
                    1700 - i * 15,
                    ("mina", "leo", "sam")[i % 3],
                    f"Build {410 + i} · {service} · {120 + i} checks passed in {18 + i % 11}s. "
                    + (
                        "Archive checkpoint: baseline for the new routing engine."
                        if i == 3
                        else "Ready for review."
                    ),
                )
            )
        chat(
            "backend",
            3,
            archive
            + [
                (36, "mina", "Are we still on for the map release at 10?"),
                (
                    34,
                    "leo",
                    "Yes. I ran the lake route with airplane mode on. All six tiles loaded.",
                ),
                (30, "me", "What about the delay on the first request?"),
                (
                    26,
                    "sam",
                    "Found it. We were loading the entire elevation index for a single point.",
                ),
                (23, "mina", "Can you run the benchmark again with a cold cache?"),
                (
                    18,
                    "sam",
                    "Cold cache: 84 ms. Warm cache: 12 ms. No timeouts in 5,000 requests.",
                    {"reply_to": 110},
                ),
                (12, "me", "Nice. I will update the release notes."),
                (
                    8,
                    "leo",
                    "The Android build is green. One more check on the offline route.",
                ),
                (
                    4,
                    "mina",
                    "All clear from the trail team. The north ridge is back on the map.",
                ),
                (1, "sam", "Tag is up. Who wants to take the first shift?"),
            ],
        )
        chat(
            "ops",
            2,
            [
                (32, "ci", "Build 515 passed · 226 checks · 24s"),
                (15, "ops", "Canary running in two regions."),
                (3, "ci", "Release 2.4 deployed to staging."),
            ],
        )
        chat(
            "orbit",
            3,
            [
                (
                    58,
                    "orbit",
                    "The moon sets before midnight this week. Good conditions for a long exposure.",
                ),
                (28, "orbit", RELEASE),
                (
                    14,
                    "orbit",
                    "Clear skies expected after 21:00. The moon will be below the horizon by 22:16.",
                ),
                (
                    2,
                    "orbit",
                    "Station 03 is online. First images from the north ridge arrive at sunset.",
                ),
            ],
        )
        chat(
            "fieldnotes",
            2,
            [
                (
                    48,
                    "fieldnotes",
                    "The upper path is open again. Take the footbridge past the old mill.",
                ),
                (24, "fieldnotes", RELEASE),
                (6, "fieldnotes", REPORT),
            ],
        )
        chat(
            "studio",
            1,
            [
                (
                    54,
                    "studio",
                    "A new palette for contour lines. Slate for the valleys, amber for the peaks.",
                ),
                (
                    20,
                    "studio",
                    "Design review moved to 11:30. Bring a map that works without a legend.",
                ),
                (
                    9,
                    "studio",
                    "Two studies in color and scale.",
                    {"attachments": (Attachment(3, "IMG", ".png"),)},
                ),
            ],
        )
        chat(
            "alex",
            1,
            [
                (35, "alex", "Coffee before the screening?"),
                (13, "me", "Sure. The place by the station?"),
                (5, "alex", "See you at 18:30. I have the tickets.", {"reply_to": 2}),
            ],
        )
        chat(
            "coffee",
            2,
            [
                (
                    50,
                    "lena",
                    "Can we use the fractal prints for the new coffee labels?",
                ),
                (
                    11,
                    "ira",
                    "Two options for the first batch.",
                    {"album": 7, "attachments": (Attachment(2, "IMG", ".png"),)},
                ),
                (
                    11,
                    "ira",
                    "",
                    {"album": 7, "attachments": (Attachment(3, "IMG", ".png"),)},
                ),
            ],
        )
        chat(
            "screening",
            1,
            [
                (
                    12,
                    "leo",
                    "Headphone check · low-volume pink noise",
                    {"attachments": (Attachment(1, "AUDIO", ".ogg"),)},
                ),
                (
                    7,
                    "leo",
                    "Motion test · 4 seconds · silent",
                    {"attachments": (Attachment(2, "VIDEO", ".webm"),)},
                ),
            ],
        )
        chat(
            "files",
            1,
            [
                (
                    10,
                    "mina",
                    "Field report · plain text",
                    {"attachments": (Attachment(1, "FILE", ".txt"),)},
                )
            ],
        )
        chat(
            "saved",
            0,
            [
                (42, "me", "Pack the camera, tripod and a spare battery."),
                (17, "me", "Try Ctrl+F in backend and search for archive checkpoint."),
            ],
        )

    async def history(self, name, offset=0):
        return [row for row in self.records[name] if not offset or row.id < offset][
            -50:
        ]

    async def search(self, name, query):
        for row in reversed(self.records[name]):
            if query.casefold() in row.body.casefold():
                yield row

    async def context(self, name, message_id):
        rows = self.records[name]
        index = next((i for i, row in enumerate(rows) if row.id == message_id), None)
        if index is None:
            return []
        return rows[max(0, index - 10) : index + 11]

    def append(self, name, sender, body, reply_to=None):
        rows = self.records[name]
        self.now += timedelta(seconds=17)
        self.last_ids[name] += 1
        row = Message(self.now, sender, body, id=self.last_ids[name], reply_to=reply_to)
        rows.append(row)
        return row

    async def send(self, name, body, *, reply_to=None):
        return self.append(name, "me", body, reply_to)

    def incoming(self, name):
        updates = (
            "The latest route is ready for review.",
            "I checked the timestamps. Everything lines up.",
            "The archive is synced. We can publish the next batch.",
            "Next checkpoint in ten minutes.",
        )
        text = updates[self.sequence % len(updates)]
        self.sequence += 1
        return self.append(
            name,
            self.records[name][-1].sender
            if name in ("orbit", "fieldnotes", "studio")
            else "mina",
            text,
        )

    async def upload(self, name, path, *, photo, caption, reply_to, progress):
        if self.upload_dir is None:
            self.upload_dir = TemporaryDirectory(prefix="telelog-demo-")
        snapshot = Path(self.upload_dir.name) / secrets.token_hex(16)
        await asyncio.to_thread(shutil.copyfile, path, snapshot)
        size = snapshot.stat().st_size
        progress(size, size)
        row = self.append(name, "me", caption, reply_to)
        suffix = path.suffix.lower()
        if suffix == ".jpeg":
            suffix = ".jpg"
        if suffix not in {ext for _, ext in FORMATS.values()}:
            suffix = ""
        item = Attachment(row.id, "IMG" if photo else "FILE", suffix)
        row = replace(row, attachments=(item,))
        self.records[name][-1] = row
        self.uploads[name, row.id] = snapshot
        return row

    async def change_message(self, name, target, body):
        rows = self.records[name]
        index = rows.index(target)
        if not rows[index].mine:
            raise ValueError
        if body is None:
            rows.pop(index)
            if snapshot := self.uploads.pop((name, target.id), None):
                snapshot.unlink(missing_ok=True)
        else:
            rows[index] = replace(rows[index], body=body)

    async def react(self, name, message_id, emoji):
        rows = self.records[name]
        index = next(i for i, row in enumerate(rows) if row.id == message_id)
        rows[index] = rows[index].with_reaction(emoji)
        return rows[index].reactions

    async def acknowledge(self, name, max_id):
        # TeleLog applies the local counter change after this coroutine returns.
        pass

    async def refresh_counts(self, update):
        for name in self.peers:
            update(name, self.read_max[name], self.unread[name])

    async def download(self, name, item, path, preview, progress=None):
        if snapshot := self.uploads.get((name, item.message_id)):
            await asyncio.to_thread(shutil.copyfile, snapshot, path)
        elif item.kind == "IMG":
            await asyncio.to_thread(demo_photo, path, 1 + item.message_id % 2)
        elif item.kind in ("VIDEO", "AUDIO"):
            asset = "demo.webm" if item.kind == "VIDEO" else "demo.ogg"
            path.write_bytes(files("telelog").joinpath(asset).read_bytes())
        else:
            path.write_text(REPORT, encoding="utf-8")
        if progress:
            size = path.stat().st_size
            progress(size, size)

    async def stop_video(self):
        if self.video:
            await self.video.cleanup()
            self.video = None

    async def stream_video(self, name, item, on_error):
        await self.stop_video()
        path = "/" + secrets.token_urlsafe(32) + "/demo.webm"

        async def serve(request):
            record("demo.video_request", method=request.method)
            return web.FileResponse(files("telelog").joinpath("demo.webm"))

        app = web.Application()
        app.router.add_get(path, serve)
        self.video = web.AppRunner(app, access_log=None)
        await self.video.setup()
        try:
            await web.TCPSite(self.video, "127.0.0.1", 0).start()
            url = f"http://127.0.0.1:{self.video.addresses[0][1]}{path}"
            if await play(url, on_error):
                return True
        except OSError:
            pass
        await self.stop_video()
        return False
