import asyncio

from aiohttp import ClientSession
from textual.widgets import Input

from telelog.cli import TeleLog
from telelog.preferences import Preferences


def test_legacy_settings(tmp_path):
    folder = Preferences.path().parent
    folder.mkdir(parents=True)
    (folder / "theme").write_text("mono")
    (folder / "start").write_text("chats")
    Preferences.path().write_text('{"brand":true}')
    prefs = Preferences.load()
    assert prefs.brand and prefs.theme == "mono" and prefs.start == "chats"
    prefs.save()
    (folder / "theme").unlink()
    assert Preferences.load() == prefs


def test_web_settings(monkeypatch):
    opened = []
    monkeypatch.setattr(
        "webbrowser.open_new_tab", lambda url: opened.append(url) or True
    )

    async def session():
        app = TeleLog()
        app.prefs.aliases["demo:alex"] = "private"
        async with app.run_test() as pilot, ClientSession() as client:
            field = app.query_one(Input)
            field.value = "черновик"
            await pilot.press("f12")
            await app.workers.wait_for_complete()
            url, token = opened[0].split("#")
            assert "Настройки" in await (await client.get(url)).text()
            api = url + "settings"
            assert (await client.get(api)).status == 403
            client.headers["Authorization"] = "Bearer " + token
            assert (
                await client.get(api, headers={"Origin": "https://example.org"})
            ).status == 403
            assert (
                await client.delete(
                    url + "logs", headers={"Origin": "https://example.org"}
                )
            ).status == 403
            base = (await (await client.get(api)).json())["values"]
            for key, invalid in (
                ("log_size_mb", 0),
                ("log_backups", True),
                ("log_level", "unknown"),
                ("log_enabled", 1),
            ):
                response = await client.put(
                    api, json={"base": base, "values": base | {key: invalid}}
                )
                assert response.status == 400
            assert "aliases" not in base
            values = base | {
                "log_level": "WARNING",
                "log_size_mb": 3,
                "theme": "classic",
                "mode": "minimal",
                "compact": True,
                "start": "saved",
            }
            payload = {"base": base, "values": values}
            values["shortcuts"] = base["shortcuts"] | {"settings": "f4"}
            assert (await client.put(api, json=payload)).status == 400
            assert not app.compact
            values["shortcuts"]["settings"] = "ctrl+n"
            response = await client.put(api, json=payload)
            assert response.status == 200, await response.text()
            assert app.scheme == "classic" and app.style_mode == "minimal"
            assert app.compact and field.value == "черновик"
            assert app.shortcuts["ctrl+n"] == "settings"
            assert Preferences.load().start == "saved"
            assert Preferences.load().log_level == "WARNING"
            assert (await client.delete(url + "logs")).status == 204
            assert Preferences.load().aliases == app.prefs.aliases
            assert (await client.put(api, json=payload)).status == 409
            field.value = ":settings"
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert opened == [opened[0]] * 2
        assert app.settings_server.runner is None

    asyncio.run(session())


def test_theme_colors():
    async def session():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)

            async def submit(cmd):
                field.value = cmd
                await pilot.press("enter")

            original = app.palette
            await submit(":color post #34495e")
            assert app.palette.post == "#34495e"
            await submit(":theme classic")
            classic = app.palette
            await submit(":color post invalid")
            assert app.palette == classic
            await submit(":color post #112233")
            assert app.palette.post == "#112233"
            await submit(":color reset")
            assert app.palette == classic
            await submit(":theme terminal")
            assert app.palette == original._replace(post="#34495e")
            assert Preferences.load().colors == {"terminal": {"post": "#34495e"}}

    asyncio.run(session())


def test_settings_preview_uses_terminal_modes():
    from datetime import datetime

    from telelog.model import Message
    from telelog.modes import DEFAULT_TEMPLATE, Mode, render

    async def run():
        app = TeleLog()
        async with app.run_test(), ClientSession() as client:
            url, token = (await app.settings_server.start()).split("#")
            endpoint = url + "preview"
            assert (await client.post(endpoint, json={})).status == 403
            client.headers["Authorization"] = "Bearer " + token
            body = {
                "theme": "terminal",
                "colors": {},
                "template": DEFAULT_TEMPLATE,
                "compact": False,
            }
            sample = Message(
                datetime.fromisoformat("2026-12-25T12:03:21"),
                "alex",
                app.tr("web_build"),
                id=1,
            )
            for mode in Mode:
                response = await client.post(endpoint, json={**body, "mode": mode})
                rows = await response.json()
                assert (
                    "".join(segment["text"] for segment in rows[0])
                    == render(sample, "backend", mode).plain
                )
            for invalid in [
                {"mode": "template", "template": "{unknown}"},
                {"mode": "docker", "colors": {"post": "red"}},
            ]:
                assert (await client.post(endpoint, json=body | invalid)).status == 400

    asyncio.run(run())
