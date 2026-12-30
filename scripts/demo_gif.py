"""Record the real offline UI with Playwright Chromium and Pillow."""

import asyncio
import os
import re
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

from telelog.app import TeleLog
from telelog.colors import Scheme
from telelog.demo import Demo, DemoPreferences
from telelog.modes import Mode
from telelog.startup import Start

OUT = Path(__file__).resolve().parents[1] / "docs/demo/telelog.gif"


async def record():
    os.environ.pop("NO_COLOR", None)
    prefs = DemoPreferences(language="en", theme=Scheme.classic, compact=True)
    app = TeleLog(mode=Mode.minimal, remote=Demo(), start=Start.chats, prefs=prefs)
    frames = []
    delays = []
    async with async_playwright() as pw, app.run_test(size=(100, 19)) as pilot:
        browser = await pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = await browser.new_page(viewport={"width": 1080, "height": 600})

        async def capture(title, duration):
            await app.workers.wait_for_complete()
            await pilot.pause()
            svg = app.export_screenshot(title="TeleLog   /   " + title, simplify=True)
            svg = re.sub(r"@font-face\s*\{[^}]*\}", "", svg)
            await page.set_content(
                "<style>body{margin:0;background:#0d1117}svg{display:block;width:100%}</style>"
                + svg
            )
            png = await page.locator("svg").screenshot()
            frames.append(Image.open(BytesIO(png)).convert("RGB"))
            delays.append(duration)

        await capture("Choose a feed", 1700)
        await pilot.press("enter")
        await capture("Enter   ·   Read several channels together", 2500)
        await pilot.press("up")
        await capture("↑   ·   Select a post", 1050)
        await pilot.press("f9")
        await capture("F9   ·   Read the full post", 2200)
        await pilot.press("escape")
        app.switch("backend")
        app.set_mode(Mode.docker)
        await capture("Docker   ·   Follow a chat", 2200)
        await pilot.press("f3")
        await capture("F3   ·   Change the log format", 1600)
        await pilot.press("f3")
        await capture("F3   ·   JSON", 1600)
        await pilot.press("up", "ctrl+r")
        for part in ["Looks", " good", " to me"]:
            await pilot.press(*part)
            await capture(
                "Ctrl+R   ·   Reply in context", 240 if part != " to me" else 1800
            )
        await browser.close()
    frames[0].save(
        OUT,
        save_all=True,
        append_images=frames[1:],
        duration=delays,
        loop=0,
        optimize=True,
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, USERPROFILE=home)
        asyncio.run(record())
