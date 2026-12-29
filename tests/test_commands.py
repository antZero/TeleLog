import asyncio

from textual.widgets import Input, Static

from telelog.cli import TeleLog


def test_input_routing():
    async def run():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)

            async def submit(value):
                field.value = value
                await pilot.press("enter")

            await submit("::q")
            assert app.chats["backend"][-1].body == ":q"
            count = len(app.chats["backend"])
            await submit(":unknown")
            assert len(app.chats["backend"]) == count
            assert app.tr("invalid_command") in str(
                app.query_one("#hint", Static).content
            )
            await submit(":ls")
            assert app.listing == "chats"
            await submit("alex")
            assert app.current == "alex" and not app.listing
            await pilot.press("f9")
            assert app.reading is not None
            await submit(":preview")
            assert app.reading is not None
            await submit(":mode sql")
            assert app.reading is None and app.style_mode.value == "sql"
            await submit(":template {sender}  {message}")
            assert app.prefs.template == "{sender}  {message}"
            await submit(":template {oops}")
            assert field.value == ":template {oops}"

    asyncio.run(run())
