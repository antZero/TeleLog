import asyncio

import pytest
from textual.widgets import Input, Static

from telelog.cli import TeleLog
from telelog.preferences import Preferences
from telelog.shortcuts import bindings


@pytest.mark.parametrize(
    "key", ["a", "shift+a", "enter", "ctrl+c", "f4", "ctrl+ctrl+z", "f65"]
)
def test_invalid_key(key):
    with pytest.raises(ValueError):
        bindings({"compact": key})


def test_custom_bindings():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)

            async def submit(cmd):
                field.value = cmd
                await pilot.press("enter")

            await submit(":bind next_chat ctrl+n,f10")
            assert "CTRL+N/F10" in app.query_one("#hint", Static).content
            await pilot.press("f4")
            assert app.current == "backend"
            await pilot.press("ctrl+n")
            assert app.current == "alex"
            await pilot.press("shift+f4")
            assert app.current == "backend"
            await submit(":bind compact ctrl+n")
            assert "уже назначено" in app.query_one("#hint", Static).content
            await submit(":unbind browse")
            await pilot.press("left", "f1")
            assert not app.listing
        other = TeleLog(prefs=Preferences.load())
        async with other.run_test() as pilot:
            await pilot.press("f10")
            assert other.current == "alex"
            other.query_one(Input).value = ":resetkeys"
            await pilot.press("enter", "f4")
            assert other.current == "coffee"
            assert not Preferences.load().shortcuts

    asyncio.run(session())
