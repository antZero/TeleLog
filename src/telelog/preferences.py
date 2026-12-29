import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from .colors import Scheme, legacy_scheme, validate_colors
from .feeds import validate_feed_options, validate_feeds
from .i18n import LANGUAGES, Label, translate
from .modes import DEFAULT_TEMPLATE, Mode, template_parts
from .privacy import MAX_DELAY, MODES
from .shortcuts import bindings
from .startup import Start, legacy_start


@dataclass
class Preferences:
    hide_mode: str = "off"
    hide_delay: int = 0
    log_enabled: bool = True
    log_level: str = "INFO"
    log_size_mb: int = 1
    log_backups: int = 2
    language: str = "ru"
    theme: Scheme = Scheme.terminal
    start: Start = Start.folders
    brand: bool = False
    hints: bool = True
    prompt: bool = True
    remember: bool = True
    mode: Mode = Mode.docker
    template: str = DEFAULT_TEMPLATE
    unread_only: bool = False
    unread_first: bool = False
    split: bool = False
    compact: bool = False
    show_reactions: bool = True
    colors: dict[str, dict[str, str]] = field(default_factory=dict)
    feed_dedup: dict[str, list[str]] = field(default_factory=dict)
    feed_media_dedup: dict[str, list[str]] = field(default_factory=dict)
    feed_receipts: dict[str, list[str]] = field(default_factory=dict)
    feeds: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    aliases: dict[str, str] = field(default_factory=dict)
    shortcuts: dict[str, str] = field(default_factory=dict)

    def tr(self, key, *args):
        return translate(self.language, key, *args)

    @staticmethod
    def path():
        return Path.home() / ".config/telelog/config.json"

    @classmethod
    def load(cls):
        try:
            try:
                raw = cls.path().read_text(encoding="utf-8")
            except UnicodeDecodeError:
                # Older installations used the platform encoding.
                raw = cls.path().read_text()
            data = json.loads(raw)
        except FileNotFoundError:
            data = {}
        if not isinstance(data, dict):
            raise TypeError
        if cls is not Preferences:
            return cls.from_dict(data)
        if "theme" not in data:
            data["theme"] = legacy_scheme()
        if "start" not in data:
            data["start"] = legacy_start()
        return cls.from_dict(data)

    @classmethod
    def from_dict(cls, data):
        prefs = cls(**data)
        if (
            prefs.hide_mode not in MODES
            or type(prefs.hide_delay) is not int
            or not 0 <= prefs.hide_delay <= MAX_DELAY
        ):
            raise ValueError(Label("hide_usage"))
        if prefs.language not in LANGUAGES:
            raise ValueError("Unsupported language")
        if (
            prefs.log_level not in ("DEBUG", "INFO", "WARNING", "ERROR")
            or type(prefs.log_size_mb) is not int
            or not 1 <= prefs.log_size_mb <= 100
            or type(prefs.log_backups) is not int
            or not 1 <= prefs.log_backups <= 10
        ):
            raise ValueError("Invalid log settings")
        prefs.theme = Scheme(prefs.theme)
        prefs.start = Start(prefs.start)
        validate_feeds(prefs.feeds)
        validate_feed_options(prefs.feeds, prefs.feed_receipts)
        validate_feed_options(prefs.feeds, prefs.feed_dedup)
        validate_feed_options(prefs.feeds, prefs.feed_media_dedup)
        validate_colors(prefs.colors)
        bindings(prefs.shortcuts)
        prefs.mode = Mode(prefs.mode)
        if not isinstance(prefs.template, str):
            raise TypeError
        template_parts(prefs.template)
        if any(
            type(v) is not bool
            for v in (
                prefs.log_enabled,
                prefs.brand,
                prefs.hints,
                prefs.prompt,
                prefs.remember,
                prefs.split,
                prefs.compact,
                prefs.show_reactions,
                prefs.unread_first,
                prefs.unread_only,
            )
        ):
            raise ValueError
        if not isinstance(prefs.aliases, dict) or not all(
            isinstance(v, str) and v.strip() for v in prefs.aliases.values()
        ):
            raise ValueError
        return prefs

    def save(self):
        path = self.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as temp:
            json.dump(asdict(self), temp, ensure_ascii=False, indent=2)
            temp.write("\n")
        Path(temp.name).replace(path)
