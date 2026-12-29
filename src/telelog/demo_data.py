"""Deterministic sample posts, albums and unread counts for offline demos."""

from datetime import datetime, timedelta

from .model import Attachment, Message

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


def sample_chats(now: datetime):
    records = {}
    unread_counts = {}
    read_max = {}

    def chat(name, unread, rows):
        records[name] = [
            Message(
                now - timedelta(minutes=minutes),
                sender,
                body,
                id=i,
                **(extra[0] if extra else {}),
            )
            for i, (minutes, sender, body, *extra) in enumerate(rows, 1)
        ]
        unread_counts[name] = unread
        read_max[name] = len(rows) - unread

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
    return records, unread_counts, read_max
