"""Local browser assets and sample messages for the settings window."""

import html
import json
from datetime import datetime
from importlib.resources import files

from aiohttp import web

from .colors import PALETTES, Scheme, validate_colors
from .i18n import LANGUAGES, catalog, error_text
from .model import Message
from .modes import Mode, render

# Pin both assets to this process across in-place upgrades.
ASSETS = {
    "settings." + ext: (
        files("telelog").joinpath("static", "settings." + ext).read_bytes(),
        mime,
    )
    for ext, mime in (("css", "text/css"), ("js", "text/javascript"))
}
NO_STORE = {"Cache-Control": "no-store"}


async def asset(request):
    name = request.match_info["name"]
    if name not in ASSETS:
        raise web.HTTPNotFound()
    body, mime = ASSETS[name]
    return web.Response(body=body, content_type=mime, headers=NO_STORE)


def page(language):
    labels = {
        k: v for k, v in catalog(language).items() if k.startswith(("web_", "log_"))
    }
    translations = json.dumps(
        {"labels": labels, "languages": LANGUAGES, "modes": list(Mode)},
        ensure_ascii=False,
    ).replace("<", r"\u003c")
    return web.Response(
        text=f"""<!doctype html>
<html lang="{language}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(labels["web_title"])}</title>
<link rel="stylesheet" href="/static/settings.css"></head>
<body><div id="root"></div>
<script type="application/json" id="translations">{translations}</script>
<script type="module" src="/static/settings.js"></script></body></html>""",
        content_type="text/html",
        headers={
            **NO_STORE,
            "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            "Referrer-Policy": "no-referrer",
        },
    )


async def preview(request, tr):
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        data = await request.json()
        mode = Mode(data["mode"])
        theme = Scheme(data["theme"])
        validate_colors({theme: data["colors"]})
        palette = PALETTES[theme]._replace(**data["colors"])
        template = data["template"]
        if not isinstance(template, str):
            raise TypeError("Invalid template")
        suffix = " …" if data["compact"] and not mode.structured else tr("web_ready")
        rows = []
        for i, (clock, body) in enumerate(
            [("12:03:21", tr("web_build")), ("12:04:18", tr("web_passed") + suffix)], 1
        ):
            message = Message(
                datetime.fromisoformat("2026-12-25T" + clock), "alex", body, id=i
            )
            line = render(message, "backend", mode, palette, template)
            # Renderers use disjoint color spans; keep sample text as plain JSON.
            parts = []
            pos = 0
            for span in line.spans:
                if span.start > pos:
                    parts.append({"text": line.plain[pos : span.start]})
                parts.append(
                    {
                        "text": line.plain[span.start : span.end],
                        "color": str(span.style),
                    }
                )
                pos = span.end
            parts.append({"text": line.plain[pos:]})
            rows.append(parts)
        return web.json_response(rows, headers=NO_STORE)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise web.HTTPBadRequest(text=error_text(exc, tr)) from exc
