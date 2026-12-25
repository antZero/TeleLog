import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from .modes import Mode
from .shortcuts import bindings


@dataclass
class Preferences:
    brand: bool = False
    hints: bool = True
    prompt: bool = True
    remember: bool = True
    mode: Mode = Mode.docker
    unread_first: bool = False
    compact: bool = False
    aliases: dict[str, str] = field(default_factory=dict)
    shortcuts: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def path():
        return Path.home() / ".config/telelog/config.json"

    @classmethod
    def load(cls):
        try:
            data = json.loads(cls.path().read_text())
        except FileNotFoundError:
            return cls()
        if not isinstance(data, dict):
            raise TypeError
        prefs = cls(**data)
        bindings(prefs.shortcuts)
        prefs.mode = Mode(prefs.mode)
        if any(
            type(v) is not bool
            for v in (
                prefs.brand,
                prefs.hints,
                prefs.prompt,
                prefs.remember,
                prefs.compact,
                prefs.unread_first,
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
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
            json.dump(asdict(self), temp, ensure_ascii=False, indent=2)
            temp.write("\n")
        Path(temp.name).replace(path)
