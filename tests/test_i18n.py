import asyncio
from string import Formatter

import pytest
from aiohttp import ClientSession
from textual.widgets import Input, Static

from telelog.cli import TeleLog
from telelog.i18n import LANGUAGES, catalog
from telelog.preferences import Preferences


def test_translation_keys_and_format_fields():
    def fields(text):
        return sorted(
            (name, spec)
            for _, name, spec, _ in Formatter().parse(text)
            if name is not None
        )

    original = catalog("ru")
    for lang in LANGUAGES:
        translated = catalog(lang)
        assert translated.keys() == original.keys()
        for key, value in translated.items():
            assert value.strip() and fields(value) == fields(original[key]), key
    with pytest.raises(ValueError):
        Preferences.from_dict({"language": "unknown"})


def test_language_switch():
    async def run():
        app = TeleLog()
        async with app.run_test() as pilot, ClientSession() as client:
            field = app.query_one(Input)
            hint = app.query_one("#hint", Static)
            messages = app.query_one("#messages", Static)
            original = messages.content.plain
            field.value = ":lang en"
            await pilot.press("enter")
            assert Preferences.load().language == "en"
            assert "next chat" in hint.content and messages.content.plain == original
            field.value = ":bind reader f4"
            await pilot.press("enter")
            assert "already assigned" in hint.content
            field.value = "Черновик"
            await pilot.press("f1", "f1")
            assert "Work" in messages.content.plain
            url, token = (await app.settings_server.start()).split("#")
            page = await (await client.get(url)).text()
            assert '<html lang="en">' in page and "Appearance" in page
            assert "{{html:" not in page and "{{js:" not in page
            client.headers["Authorization"] = "Bearer " + token
            api = url + "settings"
            base = (await (await client.get(api)).json())["values"]
            result = await client.put(
                api, json={"base": base, "values": base | {"language": "ru"}}
            )
            assert result.status == 200
            assert "Работа" in messages.content.plain
            await pilot.press("escape")
            assert field.value == "Черновик"
            assert Preferences.load().language == "ru"

    asyncio.run(run())


def test_settings_survive_in_place_update(monkeypatch, tmp_path):
    from telelog import i18n, settings_page

    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "settings.js").write_text("new_release_only")
    monkeypatch.setattr(settings_page, "files", lambda package: tmp_path)
    monkeypatch.setattr(i18n, "files", lambda package: tmp_path)

    async def run():
        app = TeleLog()
        async with app.run_test(), ClientSession() as client:
            url = (await app.settings_server.start()).split("#")[0]
            for language in LANGUAGES:
                app.prefs.language = language
                async with client.get(url) as response:
                    assert response.status == 200
                    page = await response.text()
                    assert f'<html lang="{language}">' in page
                    assert app.tr("web_appearance") in page
                    script = await (await client.get(url + "static/settings.js")).text()
                    assert script and "new_release_only" not in script

    asyncio.run(run())
