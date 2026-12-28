import asyncio

import pytest
from textual import events
from textual.widgets import Input, TextArea

from telelog.cli import TeleLog
from telelog.demo import Demo, DemoPreferences
from telelog.preferences import Preferences
from telelog.startup import Start


def test_manual_cover_in_editor():
    async def run():
        app = TeleLog(remote=Demo(), start=Start.saved)
        async with app.run_test() as pilot:
            await app.workers.wait_for_complete()
            await pilot.press("ctrl+g")
            editor = app.screen.query_one(TextArea)
            editor.text = "sensitive draft"
            await pilot.press("ctrl+l")
            assert app.privacy.mode == "blank"
            app.post_message(events.AppBlur())
            await pilot.pause()
            app.post_message(events.AppFocus())
            await pilot.pause()
            await pilot.press("x", "ctrl+s", "escape")
            app.post_message(events.Paste("test"))
            await pilot.pause()
            assert app.privacy.mode == "blank" and editor.text == "sensitive draft"
            await pilot.press("ctrl+l", "escape")
            assert (
                app.privacy.mode is None and app.posts()[-1].body != "sensitive draft"
            )

    asyncio.run(run())


def test_auto_hide_and_unread():
    async def run():
        remote = Demo()
        app = TeleLog(
            remote=remote, start=Start.chats, prefs=DemoPreferences(hide_mode="logs")
        )
        async with app.run_test() as pilot:
            app.switch("alex")
            await app.workers.wait_for_complete()
            field = app.query_one(Input)
            field.value = "draft"
            before = remote.unread["alex"]
            app.post_message(events.AppBlur())
            await pilot.pause()
            assert app.privacy.mode == "logs"
            app.receive("alex", remote.incoming("alex"))
            await app.workers.wait_for_complete()
            assert remote.unread["alex"] == before + 1
            app.post_message(events.AppFocus())
            await pilot.pause()
            assert app.privacy.mode is None and field.value == "draft"
            assert app.privacy.ticker is None

    asyncio.run(run())


def test_commands_and_delay():
    async def run():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)

            async def command(value):
                field.value = value
                await pilot.press("enter")

            await command(":set hide blank")
            await command(":set hide_delay 1")
            assert Preferences.load().hide_delay == 1
            app.post_message(events.AppBlur())
            await pilot.pause()
            assert not app.privacy.mode and app.privacy.pending
            app.post_message(events.AppFocus())
            await pilot.pause()
            assert app.privacy.pending is None
            app.post_message(events.AppBlur())
            await pilot.pause(1.1)
            assert app.privacy.mode == "blank"
            app.post_message(events.AppFocus())
            await pilot.pause()
            await command(":set hide off")
            await command(":bind hide ctrl+w")
            await command(":hide")
            assert app.privacy.mode == "blank"
            await pilot.press("ctrl+w")
            assert not app.privacy.mode

    asyncio.run(run())


@pytest.mark.parametrize(
    "overrides",
    [
        {"hide_mode": "bad"},
        {"hide_delay": -1},
        {"hide_delay": True},
        {"hide_delay": 61},
    ],
)
def test_invalid_settings(overrides):
    with pytest.raises(ValueError):
        Preferences.from_dict(overrides)


def test_cover_replaces_terminal_updates(monkeypatch):
    from rich.console import Console
    from rich.text import Text
    from textual.app import App

    async def run():
        app = TeleLog()
        async with app.run_test() as pilot:
            console = Console(force_terminal=True)
            frames = []

            def capture(self, screen, renderable):
                if renderable is not None:
                    frames.append(
                        "".join(segment.text for segment in console.render(renderable))
                    )

            with monkeypatch.context() as patch:
                patch.setattr(App, "_display", capture)
                for mode in ("blank", "logs"):
                    app.privacy.show(mode)
                    app._display(app.screen, Text("secret"))
                    app._display(app.screen, Text("another secret"))
                    assert len(frames) == 1
                    frame = frames.pop()
                    assert "\x1b[2J" in frame and "secret" not in frame
                    assert ("INFO" in frame) == (mode == "logs")
                app.privacy.show(None)
                app._display(app.screen, Text("visible"))
                assert "visible" in frames.pop()
            await pilot.pause()

    asyncio.run(run())
