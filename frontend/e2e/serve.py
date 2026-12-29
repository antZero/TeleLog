"""Run the real settings service against a disposable demo for one browser test."""

import asyncio
import os
import sys
import tempfile


async def serve():
    from telelog.cli import TeleLog
    from telelog.demo import Demo

    app = TeleLog(remote=Demo())
    async with app.run_test():
        print(await app.settings_server.start(), file=sys.__stdout__, flush=True)
        await asyncio.to_thread(sys.stdin.readline)


with tempfile.TemporaryDirectory() as home:
    os.environ.update(HOME=home, USERPROFILE=home)
    asyncio.run(serve())
