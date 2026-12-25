"""Run with uv run python scripts/demo_screenshots.py. Uses only built-in examples."""

import asyncio
import os
import re
from pathlib import Path

from telelog.cli import History, TeleLog
from telelog.colors import Scheme
from telelog.demo import Demo, DemoPreferences
from telelog.modes import Mode
from telelog.startup import Start

OUT = Path(__file__).resolve().parents[1] / "docs" / "demo"


async def main():
    os.environ.pop("NO_COLOR", None)
    OUT.mkdir(parents=True, exist_ok=True)
    app = TeleLog(
        mode=Mode.minimal,
        remote=Demo(),
        start=Start.chats,
        prefs=DemoPreferences(language="en", compact=True, theme=Scheme.classic),
    )
    async with app.run_test(size=(120, 20)) as pilot:

        async def capture(name):
            await app.workers.wait_for_complete()
            await pilot.pause()
            svg = app.export_screenshot(title="TeleLog  /  Offline demo", simplify=True)
            # Keep the exported SVG self-contained on GitHub and offline.
            svg = re.sub(r"@font-face\s*\{[^}]*\}", "", svg)
            svg = "\n".join(line.rstrip() for line in svg.splitlines()) + "\n"
            (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")

        await pilot.resize_terminal(86, 17)
        await capture("chats")
        await pilot.resize_terminal(118, 23)
        await pilot.press("enter")
        await capture("feed")
        app.compact = False
        app.style_mode = Mode.docker
        app.scheme = Scheme.terminal
        app.apply_scheme()
        app.switch("backend")
        await app.workers.wait_for_complete()
        await pilot.press("up", "ctrl+r")
        await pilot.resize_terminal(118, 22)
        await pilot.pause()
        app.query_one(History).scroll_end(animate=False)
        await capture("chat")


if __name__ == "__main__":
    asyncio.run(main())
