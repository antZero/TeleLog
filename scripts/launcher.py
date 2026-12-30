"""Entry point for self-contained desktop builds."""

import asyncio
import logging
import os
import sys
import tempfile
from importlib.resources import files


async def smoke_test():
    import tkinter

    from telelog.app import VERSION, TeleLog
    from telelog.demo import Demo
    from telelog.settings_page import ASSETS, page

    tkinter.Tcl().eval("info patchlevel")
    app = TeleLog(remote=Demo())
    async with app.run_test() as pilot:
        await app.workers.wait_for_complete()
        await pilot.press("f7")
        if not app.posts() or not page("en").text or not page("ru").text:
            raise RuntimeError("Demo or translations missing")
        for name in ("demo.webm", "demo.ogg"):
            if not files("telelog").joinpath(name).is_file():
                raise RuntimeError(name)
        if not all(body for body, _ in ASSETS.values()) or VERSION == "unknown":
            raise RuntimeError("Missing UI or version metadata")
    print(f"TeleLog {VERSION} offline check passed")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--photo-window"] and len(sys.argv) == 4:
        import tkinter as tk

        from telelog.photo_window import show

        sys.exit(show(tk.Tk(), sys.argv[2], sys.argv[3]))
    if sys.argv[1:] == ["--smoke-test"]:
        with tempfile.TemporaryDirectory() as home:
            os.environ.update(HOME=home, USERPROFILE=home)
            try:
                asyncio.run(smoke_test())
            finally:
                logging.shutdown()
    else:
        from telelog.cli import main

        main()
