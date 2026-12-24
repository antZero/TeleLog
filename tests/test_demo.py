import asyncio
import json

from textual.widgets import Input, Static

from telelog.cli import Mode, TeleLog


def test_session():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)
            field.value = "Черновик"
            await pilot.press("f3")
            assert app.style_mode == Mode.minimal
            assert field.value == "Черновик"
            await pilot.press("f4")
            assert field.value == ""
            field.value = "[red]Привет!"
            await pilot.press("enter")
            assert app.chats["alex"][-1].body == "[red]Привет!"
            field.value = ":mode json"
            await pilot.press("enter")
            output = app.query_one("#messages", Static).content.plain
            assert json.loads(output.splitlines()[-1])["message"] == "[red]Привет!"
            field.value = ":use backend"
            await pilot.press("enter")
            assert field.value == "Черновик"
            assert len(app.chats["backend"]) == 6
            field.value = ":mode wrong"
            await pilot.press("enter")
            assert app.style_mode == Mode.json
            await pilot.press("f2", "f3", "f3", "pageup", "pagedown")
            assert app.style_mode == Mode.spring
            field.value = ":q"
            await pilot.press("enter")

    asyncio.run(session())
