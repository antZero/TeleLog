import json
import sys
from functools import cache
from importlib.resources import files
from pathlib import Path

LANGUAGES = {"ru": "Русский", "en": "English"}


# A language switch must use the same release as the running UI.
_CATALOGS = {
    language: json.loads(
        files("telelog")
        .joinpath("locales", language + ".json")
        .read_text(encoding="utf-8")
    )
    for language in LANGUAGES
}


def catalog(language):
    if language not in _CATALOGS:
        raise ValueError("Unsupported language")
    return _CATALOGS[language]


def translate(language, key, *args):
    template = catalog(language)[key]
    return template.format(*args) if args else template


@cache
def startup_language():
    # Typer builds its help before loading the full configuration.
    try:
        filename = "demo.json" if "--demo" in sys.argv else "config.json"
        path = Path.home() / ".config/telelog" / filename
        code = json.loads(path.read_text(encoding="utf-8")).get("language")
        if code in LANGUAGES:
            return code
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return "ru"


def startup_text(key, *args):
    return translate(startup_language(), key, *args)


class Label:
    """Defer validation messages until the caller knows the UI language."""

    def __init__(self, key, *args):
        self.key = key
        self.args = args

    def __str__(self):
        return startup_text(self.key, *self.args)


def error_text(exc, tr):
    if exc.args and isinstance(exc.args[0], Label):
        label = exc.args[0]
        return tr(label.key, *label.args)
    return str(exc)
