"""Loopback settings UI. Only the browser fragment carries the session token."""

import asyncio
import html
import json
import re
import secrets
import webbrowser
from dataclasses import asdict
from importlib.resources import files

from aiohttp import web
from textual.screen import ModalScreen

from .colors import PALETTES
from .diagnostics import failure, journal
from .i18n import LANGUAGES, error_text
from .shortcuts import ACTIONS, bindings

# Keep the form in sync with the running Python code across in-place upgrades.
SETTINGS_HTML = files("telelog").joinpath("settings.html").read_text(encoding="utf-8")


def key_fields(mapping):
    return {
        name: ",".join(key for key, action in mapping.items() if action == name)
        for name in ACTIONS
    }


class SettingsServer:
    def __init__(self, app):
        self.app = app
        self.runner = None
        self.timer = None

    async def start(self):
        if not self.runner:
            site = web.Application(client_max_size=65536)
            site.router.add_get("/", self.page)
            site.router.add_delete("/logs", self.api)
            site.router.add_get("/feeds", self.api)
            site.router.add_put("/feeds", self.api)
            site.router.add_get("/settings", self.api)
            site.router.add_put("/settings", self.api)
            runner = web.AppRunner(site, access_log=None)
            await runner.setup()
            try:
                await web.TCPSite(runner, "127.0.0.1", 0).start()
            except OSError:
                await runner.cleanup()
                raise
            self.runner = runner
            self.origin = f"http://127.0.0.1:{runner.addresses[0][1]}"
            self.token = secrets.token_urlsafe(32)
        self.touch()
        return f"{self.origin}/#{self.token}"

    def touch(self):
        if self.timer:
            self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(
            30 * 60, lambda: asyncio.create_task(self.close())
        )

    async def close(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.runner:
            runner, self.runner = self.runner, None
            await runner.cleanup()

    async def open_browser(self, url):
        try:
            if await asyncio.to_thread(webbrowser.open_new_tab, url):
                return
        except (webbrowser.Error, OSError):
            pass
        self.app.notify(self.app.tr("browser", url), timeout=30)

    async def page(self, request):
        options = "".join(
            f'<option value="{code}">{html.escape(name)}</option>'
            for code, name in LANGUAGES.items()
        )
        template = SETTINGS_HTML.replace(
            "{{language}}", self.app.prefs.language
        ).replace("{{options}}", options)

        def localize(match):
            kind, key = match.groups()
            value = self.app.tr(key)
            if kind == "html":
                return html.escape(value)
            return json.dumps(value).replace("<", r"\u003c")

        return web.Response(
            text=re.sub(r"{{(html|js):((?:web_|log_)\w+)}}", localize, template),
            content_type="text/html",
            headers={
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
                "Referrer-Policy": "no-referrer",
            },
        )

    def snapshot(self):
        data = asdict(self.app.prefs)
        del (
            data["aliases"],
            data["feeds"],
            data["feed_receipts"],
            data["feed_dedup"],
            data["feed_media_dedup"],
        )
        data.update(
            theme=self.app.scheme,
            mode=self.app.style_mode,
            compact=self.app.compact,
            shortcuts=key_fields(self.app.shortcuts),
        )
        return data

    def feed_data(self):
        app = self.app
        index = app.selected_folder
        archive = getattr(app.remote, "archived", set())
        in_archive = bool(archive and index == len(app.folders) - 1)
        _, names = app.folders[index if in_archive else 0]
        folder = app.folder_id(index)
        feeds = app.prefs.feeds.get(folder, {})
        chats = {app.chat_key(name): app.label(name) for name in names}
        for members in feeds.values():
            for key in members:
                if key not in chats:
                    name = app.chat_by_key.get(key)
                    if not name or (name in archive) == in_archive:
                        chats[key] = (
                            app.label(name) if name else self.app.tr("unavailable")
                        )
        return {
            "folder": folder,
            "index": index,
            "title": app.folder_title(index),
            "chats": chats,
            "groups": [
                {
                    "title": app.folder_title(i),
                    "ids": [
                        app.chat_key(n) for n in members if app.chat_key(n) in chats
                    ],
                }
                for i, (_, members) in enumerate(app.folders)
                if i and (not archive or i != len(app.folders) - 1)
            ]
            if not in_archive
            else [],
            "feeds": {
                title: [key for key in members if key in chats]
                for title, members in feeds.items()
            },
            "dedup": app.prefs.feed_dedup.get(folder, []),
            "media_dedup": app.prefs.feed_media_dedup.get(folder, []),
            "receipts": app.prefs.feed_receipts.get(folder, []),
        }

    async def feed_api(self, request):
        if request.method == "PUT":
            try:
                data = await request.json()
                current = self.feed_data()
                if data["base"] != current or isinstance(
                    self.app.screen,
                    ModalScreen,
                ):
                    raise web.HTTPConflict(text=self.app.tr("folder_changed"))
                feeds = data["feeds"]
                if not isinstance(feeds, dict):
                    raise TypeError(self.app.tr("unknown_source"))
                if any(
                    key not in current["chats"] for ids in feeds.values() for key in ids
                ):
                    raise ValueError(self.app.tr("unknown_source"))
                # Keep hidden archived memberships for a future unarchive.
                for title, ids in feeds.items():
                    hidden = [
                        key
                        for key in self.app.prefs.feeds.get(current["folder"], {}).get(
                            title, []
                        )
                        if key not in current["chats"]
                    ]
                    if isinstance(ids, list):
                        ids.extend(hidden)
                self.app.save_feeds(
                    current["folder"],
                    feeds,
                    data.get("receipts"),
                    data.get("dedup"),
                    data.get("media_dedup"),
                )
            except (TypeError, ValueError, KeyError) as exc:
                raise web.HTTPBadRequest(text=error_text(exc, self.app.tr)) from exc
            except OSError as exc:
                failure("config.save_failed", exc)
                raise web.HTTPInternalServerError(
                    text=self.app.tr("feeds_error")
                ) from exc
        return web.json_response(
            self.feed_data(), headers={"Cache-Control": "no-store"}
        )

    async def api(self, request):
        if (
            request.headers.get("Authorization") != f"Bearer {self.token}"
            or request.headers.get("Origin", self.origin) != self.origin
            or f"http://{request.host}" != self.origin
        ):
            raise web.HTTPForbidden()
        self.touch()
        if request.path == "/logs":
            try:
                journal.clear()
            except OSError as exc:
                raise web.HTTPInternalServerError() from exc
            return web.Response(status=204)
        if request.path == "/feeds":
            return await self.feed_api(request)
        if request.method == "PUT":
            if request.content_type != "application/json":
                raise web.HTTPUnsupportedMediaType()
            try:
                payload = await request.json()
                current = self.snapshot()
                if payload["base"] != current:
                    raise web.HTTPConflict(text=self.app.tr("changed"))
                if isinstance(
                    self.app.screen,
                    ModalScreen,
                ):
                    raise web.HTTPConflict(text=self.app.tr("close_gallery"))
                data = payload["values"]
                if (
                    data.keys() != current.keys()
                    or data["shortcuts"].keys() != ACTIONS.keys()
                ):
                    raise ValueError(self.app.tr("incomplete"))
                prefs = type(self.app.prefs).from_dict(data)
                prefs.feeds = self.app.prefs.feeds
                prefs.feed_receipts = self.app.prefs.feed_receipts
                prefs.feed_dedup = self.app.prefs.feed_dedup
                prefs.feed_media_dedup = self.app.prefs.feed_media_dedup
                prefs.aliases = self.app.prefs.aliases
                scheme, mode, compact = prefs.theme, prefs.mode, prefs.compact
                if scheme == self.app.scheme:
                    prefs.theme = self.app.prefs.theme
                if not prefs.remember or (
                    self.app.prefs.remember and mode == self.app.style_mode
                ):
                    prefs.mode = self.app.prefs.mode
                if not prefs.remember:
                    prefs.compact = self.app.prefs.compact
                if prefs.shortcuts == current["shortcuts"]:
                    prefs.shortcuts = self.app.prefs.shortcuts
                elif key_fields(bindings(prefs.shortcuts)) == key_fields(bindings({})):
                    prefs.shortcuts = {}
                prefs.save()
            except (KeyError, AttributeError, TypeError, ValueError) as exc:
                raise web.HTTPBadRequest(text=error_text(exc, self.app.tr)) from exc
            except OSError as exc:
                failure("config.save_failed", exc)
                raise web.HTTPInternalServerError(
                    text=self.app.tr("settings_error")
                ) from exc
            self.app.apply_settings(prefs, scheme, mode, compact)
        return web.json_response(
            {
                "values": self.snapshot(),
                "defaults": key_fields(bindings({})),
                "palettes": {
                    name: palette._asdict() for name, palette in PALETTES.items()
                },
            },
            headers={"Cache-Control": "no-store"},
        )
