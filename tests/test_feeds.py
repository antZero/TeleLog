import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from aiohttp import ClientSession
from textual.widgets import Input

from telelog.cli import TeleLog
from telelog.feeds import Feed
from telelog.model import Message
from telelog.preferences import Preferences
from telelog.telegram import Telegram


def test_feed_commands():
    async def run():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)

            async def submit(value):
                field.value = value
                await pilot.press("enter")

            await submit(":feed new Все новости")
            await submit(":feed add Все новости")
            await submit(":use coffee")
            await submit(":feed add Все новости")
            await submit(":feed list")
            feed = Feed("demo:0", "Все новости")
            assert app.matches[0] == feed

            await submit(":feed open Все новости")
            assert app.current == feed
            assert len(app.posts()) == 9
            assert app.posts()[-1].source == "coffee"
            assert len(app.selected_items()) == 2
            await pilot.press("f9")
            assert app.reading.source == "coffee"
            await pilot.press("left")
            await submit("test")
            assert field.value == "test"
            await submit(":source")
            assert app.current == "coffee" and app.post == app.posts()[-1]
            await submit(":folder 1")
            assert feed not in app.matches
            assert Preferences.load().feeds["demo:0"][feed.title] == [
                "demo:backend",
                "demo:coffee",
            ]

    asyncio.run(run())


def test_feed_browser_and_history():
    async def run():
        remote = Telegram(Mock())
        a, b = "1 · One", "2 · Two"
        remote.names = {10: a, 20: b}
        remote.peers.update({a: 1, b: 2})
        remote.folders = [("Все", [a, b])]
        remote.unread.update({a: 2, b: 1})
        remote.acknowledge = AsyncMock()
        now = datetime.now(UTC)

        async def history(name, offset):
            if offset:
                return [Message(now - timedelta(hours=1), name, "older", 1)]
            return [Message(now + timedelta(seconds=int(name == a)), name, "hello", 2)]

        remote.history = history
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot, ClientSession() as client:
            url, token = (await app.settings_server.start()).split("#")
            api = url + "feeds"
            assert (await client.get(api)).status == 403
            client.headers["Authorization"] = "Bearer " + token
            base = await (await client.get(api)).json()
            payload = {"base": base, "feeds": {"News": ["10", "20"]}}
            assert (await client.put(api, json=payload)).status == 200
            assert (await client.put(api, json=payload)).status == 409
            app.feed_command(["open", "News"])
            await app.workers.wait_for_complete()
            assert [m.source for m in app.posts()] == [b, a]
            app.receive(b, Message(now + timedelta(seconds=3), "Two", "new", 3))
            assert app.posts()[-1].body == "new"
            app.load_history(older=True)
            await app.workers.wait_for_complete()
            assert app.posts()[0].body == "older"
            assert remote.unread[b] == 2
            remote.acknowledge.assert_not_called()
            await pilot.press("left")
            assert app.matches[app.selection] == app.current
            app.feed_command(["delete", "News"])
            assert app.current is None

    asyncio.run(run())


def test_settings_uses_highlighted_folder():
    async def run():
        app = TeleLog()
        async with app.run_test() as pilot, ClientSession() as client:
            await pilot.press("f1", "f1", "down")
            assert app.listing == "folders" and app.selected_folder == 1
            url, token = (await app.settings_server.start()).split("#")
            api = url + "feeds"
            client.headers["Authorization"] = "Bearer " + token
            base = await (await client.get(api)).json()
            assert base["title"] == "Работа"
            payload = {"base": base, "feeds": {"News": ["demo:coffee"]}}
            assert (await client.put(api, json=payload)).status == 200
            assert "≡ 1" in app.query_one("#messages").content.plain
            await pilot.press("enter", "down")
            assert app.matches[0] == Feed("demo:1", "News")
            app.feed_command(["new", "Second"])
            assert app.matches[app.selection] == Feed("demo:1", "Second")

    asyncio.run(run())


def test_feed_read_receipts():
    async def run():
        remote = Telegram(Mock())
        a, b = "1 · One", "2 · Two"
        remote.names = {10: a, 20: b}
        remote.peers.update({a: 1, b: 2})
        remote.folders = [("Все", [a, b])]
        remote.unread.update({a: 3, b: 1})
        remote.acknowledge = AsyncMock()
        now = datetime.now(UTC)

        async def history(name, offset):
            return [
                Message(now + timedelta(seconds=i), name, "post", i)
                for i in ([1, 2, 4] if name == a else [3])
            ]

        remote.history = history
        app = TeleLog(remote=remote)
        async with app.run_test() as pilot, ClientSession() as client:
            app.save_feeds(app.folder_key, {"News": ["10", "20"], "Other": ["10"]})
            app.feed_command(["open", "News"])
            await app.workers.wait_for_complete()
            await pilot.press("f9", "left")
            remote.acknowledge.assert_not_awaited()
            url, token = (await app.settings_server.start()).split("#")
            api = url + "feeds"
            client.headers["Authorization"] = "Bearer " + token
            base = await (await client.get(api)).json()
            assert not base["receipts"]
            payload = {"base": base, "feeds": base["feeds"], "receipts": ["News"]}
            assert (await client.put(api, json=payload)).status == 200
            assert Preferences.load().feed_receipts == {app.folder_key: ["News"]}
            await pilot.press("up", "up")
            assert remote.acknowledge.await_count == 2
            await pilot.press("f9")
            await app.workers.wait_for_complete()
            remote.acknowledge.assert_awaited_with(a, 2)
            assert remote.unread[a] == 1 and remote.unread[b] == 0
            await pilot.press("down", "left")
            await app.workers.wait_for_complete()
            remote.acknowledge.assert_any_await(b, 3)
            app.feed_command(["open", "Other"])
            await pilot.press("f7", "enter")
            assert remote.acknowledge.await_count == 2
            app.feed_command(["read", "on"])
            await pilot.press("f8", "f8")
            await app.workers.wait_for_complete()
            remote.acknowledge.assert_awaited_with(a, 4)
            app.feed_command(["read", "off"])
            app.feed_command(["delete", "News"])
            assert not Preferences.load().feed_receipts

    asyncio.run(run())


def test_feed_navigation_reuses_wrapped_posts(monkeypatch):
    from telelog import history
    from telelog.cli import History

    async def run():
        prefs = Preferences(feeds={"demo:0": {"News": ["demo:backend", "demo:coffee"]}})
        app = TeleLog(prefs=prefs)
        app.current = Feed("demo:0", "News")
        now = datetime.now(UTC)
        for name in ("backend", "coffee"):
            app.chats[name] = [
                Message(
                    now + timedelta(seconds=i),
                    name,
                    f"{i} " + "длинная строка " * 45,
                    i,
                )
                for i in range(60)
            ]
        render = Mock(wraps=history.render)
        monkeypatch.setattr(history, "render", render)
        async with app.run_test(size=(205, 15)) as pilot:
            await pilot.pause()
            messages = app.query_one(history.Messages)
            view = app.query_one(History)
            for compact in (False, True):
                if compact:
                    await pilot.press("f7")
                render.reset_mock()
                blocks = messages.blocks
                await pilot.press("up", "up", "up", "up", "down")
                assert messages.blocks is blocks
                render.assert_not_called()
                assert app.post == messages.rows[messages.selected]
                assert view.scroll_y == messages.offsets[messages.selected]
                assert str(app.palette.post) in str(
                    list(messages.render_line(view.scroll_y))
                )
                assert str(app.palette.post) not in str(
                    list(messages.render_line(messages.offsets[messages.selected - 1]))
                )
                selected = app.post
                await pilot.resize_terminal(85 if not compact else 105, 15)
                await pilot.pause()
                assert messages.blocks is not blocks and app.post == selected
                assert render.called

    asyncio.run(run())


def test_group_rules():
    from dataclasses import replace

    from telelog.feeds import collapse_duplicates
    from telelog.model import Attachment

    first = Message(datetime.now(UTC), "A", "news " * 20, 1, source="A")
    copy = replace(first, source="B", body="news\n" * 20)
    groups = collapse_duplicates([first, copy, replace(copy, source="C")])
    assert len(groups) == 1 and [x.source for x in groups[0].copies] == ["B", "C"]
    for other in (
        replace(copy, source="A"),
        replace(copy, time=first.time + timedelta(hours=25)),
        replace(copy, reply_to=5),
        replace(copy, attachments=(Attachment(1, "IMG", ".jpg"),)),
        replace(copy, body=first.body + "!"),
    ):
        assert len(collapse_duplicates([first, other])) == 2
    assert (
        len(collapse_duplicates([replace(first, body="OK"), replace(copy, body="OK")]))
        == 2
    )


def test_feed_dedup_reader_and_source():
    async def run():
        app = TeleLog()
        now = datetime.now(UTC)
        text = "Публикация для тестирования. " * 5
        app.chats["backend"] = [Message(now, "ira", text, 1)]
        app.chats["alex"] = [Message(now + timedelta(minutes=1), "alex", text, 1)]
        app.chats["coffee"] = []
        async with app.run_test() as pilot:
            app.save_feeds(
                app.folder_key, {"News": ["demo:backend", "demo:alex", "demo:coffee"]}
            )
            app.feed_command(["open", "News"])
            assert len(app.posts()) == 2
            field = app.query_one(Input)
            field.value = ":feed dedup on"
            await pilot.press("enter")
            assert (
                len(app.posts()) == 1
                and "(+1)" in app.query_one("#messages").content.plain
            )
            assert Preferences.load().feed_dedup == {"demo:0": ["News"]}
            await pilot.press("f9")
            assert "2 · alex" in app.query_one("#messages").content.plain
            app.merge("coffee", [Message(now - timedelta(minutes=1), "ira", text, 1)])
            assert app.reading.source == "coffee"
            assert "3 · alex" in app.query_one("#messages").content.plain
            field.value = ":source 3"
            await pilot.press("enter")
            assert app.current == "alex" and app.post == app.chats["alex"][0]
            app.feed_command(["open", "News"])
            app.feed_command(["dedup", "off"])
            assert len(app.posts()) == 3 and not Preferences.load().feed_dedup

    asyncio.run(run())


def test_media_duplicates():
    from dataclasses import replace
    from types import SimpleNamespace

    from telelog.feeds import collapse_duplicates
    from telelog.media import attachment

    def video(msg, key):
        return attachment(
            SimpleNamespace(
                id=msg, document=SimpleNamespace(id=key, mime_type="video/mp4")
            )
        )

    photo = attachment(SimpleNamespace(id=2, photo=SimpleNamespace(id=44)))
    first = Message(
        datetime.now(UTC), "A", "news " * 20, 1, source="A", attachments=video(1, 42)
    )
    copy = replace(first, source="B", body="news\n" * 20, attachments=video(4, 42))
    assert len(collapse_duplicates([first, copy])) == 2
    for items in (photo, video(1, 42), photo + video(1, 42)):
        assert (
            len(
                collapse_duplicates(
                    [
                        replace(first, attachments=items),
                        replace(copy, attachments=items),
                    ],
                    media_dedup=True,
                )
            )
            == 1
        )
    for items in (photo, video(4, 43), video(4, None), photo + video(4, 42), ()):
        assert (
            len(
                collapse_duplicates(
                    [first, replace(copy, attachments=items)], media_dedup=True
                )
            )
            == 2
        )

    async def run():
        app = TeleLog()
        app.chats["backend"] = [first]
        app.chats["alex"] = [copy]
        async with app.run_test():
            app.save_feeds(app.folder_key, {"News": ["demo:backend", "demo:alex"]})
            app.feed_command(["open", "News"])
            assert len(app.posts()) == 2
            app.feed_command(["media", "on"])
            assert len(app.posts()) == 1 and app.posts()[0].copies[0].id == copy.id
            assert Preferences.load().feed_media_dedup == {"demo:0": ["News"]}
            app.feed_command(["media", "off"])
            assert len(app.posts()) == 2

    asyncio.run(run())


def test_feed_options_keep_other_folders_and_prune_deleted_titles():
    original = Preferences().with_feeds(
        "a", {"news": ["1"]}, {"dedup": ["news"], "media_dedup": ["news"]}
    )
    updated = original.with_feeds("b", {"news": ["2"]}, {"receipts": ["news"]})
    result = updated.with_feeds("a", {}, {})
    assert original.feeds == {"a": {"news": ["1"]}}
    assert not result.feed_dedup and not result.feed_media_dedup
    assert result.feed_receipts == {"b": ["news"]}
