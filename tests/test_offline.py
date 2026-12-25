import asyncio
from unittest.mock import AsyncMock

from aiohttp import ClientSession
from textual.widgets import Input, Static

from telelog.cli import TeleLog
from telelog.demo import Demo, DemoPreferences
from telelog.preferences import Preferences
from telelog.startup import Start


def test_demo_chats_and_feeds():
    async def run():
        backend = Demo()
        app = TeleLog(remote=backend, start=Start.folders)
        async with app.run_test(size=(120, 22)) as pilot:

            async def command(value):
                app.query_one(Input).value = value
                await pilot.press("enter")
                await app.workers.wait_for_complete()

            await pilot.press("enter", "enter")
            await app.workers.wait_for_complete()
            assert app.current.title == "Morning Brief"
            assert any(post.copies for post in app.posts())
            assert "DEMO" in app.query_one("#bar", Static).content
            before = sum(backend.unread.values())
            await command(":demo next")
            assert sum(backend.unread.values()) == before + 1
            await command(":demo auto")
            assert app.demo_timer
            await command(":demo stop")
            assert not app.demo_timer
            await command(":use backend")
            assert len(app.posts()) == 50 and backend.unread["backend"] == 0
            await command(":find archive checkpoint")
            assert app.screen.hits[0].id == 4
            await pilot.press("escape")
            await command(":more")
            assert len(app.posts()) == 100
            await pilot.press("up", "ctrl+r")
            target = app.replies["backend"].id
            await command("test reply")
            assert backend.records["backend"][-1].reply_to == target
            await command(":demo sync")
            assert app.posts()[-1].body == "test reply"
            await command(":use coffee")
            assert len(app.selected_items()) == 2
            await command(":preview")
            assert app.screen.items[1].kind == "IMG"
            await pilot.press("escape")

    asyncio.run(run())


def test_demo_web_settings_are_isolated():
    Preferences(
        aliases={"123": "private"}, feeds={"live:1:0": {"private": ["123"]}}
    ).save()
    original = Preferences.path().read_bytes()

    async def run():
        app = TeleLog(remote=Demo(), prefs=DemoPreferences.load(), start=Start.chats)
        async with app.run_test(), ClientSession() as client:
            url, token = (await app.settings_server.start()).split("#")
            client.headers["Authorization"] = "Bearer " + token
            feeds = await (await client.get(url + "feeds")).json()
            assert "private" not in str(feeds) and "Morning Brief" in feeds["feeds"]
            base = (await (await client.get(url + "settings")).json())["values"]
            response = await client.put(
                url + "settings",
                json={"base": base, "values": base | {"language": "en"}},
            )
            assert response.status == 200 and DemoPreferences.load().language == "en"
            assert DemoPreferences.load().feeds == feeds_by_default

    feeds_by_default = DemoPreferences().feeds
    asyncio.run(run())
    assert Preferences.path().read_bytes() == original


def test_demo_media(tmp_path, monkeypatch):
    async def run():
        demo = Demo()
        for name in ["files", "coffee", "screening"]:
            for msg in demo.records[name]:
                for item in msg.attachments:
                    await demo.download(name, item, tmp_path / item.kind, False)
        assert (tmp_path / "IMG").read_bytes().startswith(b"\x89PNG")
        assert (tmp_path / "AUDIO").read_bytes().startswith(b"OggS")
        assert "Field report" in (tmp_path / "FILE").read_text()
        play = AsyncMock(return_value=True)
        monkeypatch.setattr("telelog.demo.play", play)
        try:
            video = demo.records["screening"][-1].attachments[0]
            assert await demo.stream_video("screening", video, None)
            async with (
                ClientSession() as client,
                client.get(
                    play.await_args.args[0], headers={"Range": "bytes=100-199"}
                ) as response,
            ):
                assert (
                    response.status == 206
                    and await response.read()
                    == (tmp_path / "VIDEO").read_bytes()[100:200]
                )
        finally:
            await demo.stop_video()

    asyncio.run(run())
