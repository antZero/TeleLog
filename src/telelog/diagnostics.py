"""Local application diagnostics. Never pass message bodies, paths or URLs here."""

import logging
import time
import traceback
from collections import deque
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen
from textual.widgets import Log, Static


def log_path():
    return Path.home() / ".local/state/telelog/telelog.log"


class JournalHandler(RotatingFileHandler):
    def handleError(self, record):
        # A full disk must not break playback or print over the terminal UI.
        self.failed = True


class Journal:
    def __init__(self):
        self.enabled = True
        self.level = logging.INFO
        self.size = 1024 * 1024
        self.backups = 2
        self.demo = False
        self.path = None
        self.handler = None
        self.recent = deque(maxlen=200)
        self.formatter = logging.Formatter(
            "%(asctime)s.%(msecs)03d %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"
        )

    def target(self):
        return log_path().with_name("demo.log") if self.demo else log_path()

    def configure(self, prefs, demo=False):
        self.enabled = prefs.log_enabled
        self.level = getattr(logging, prefs.log_level)
        self.size = prefs.log_size_mb * 1024 * 1024
        self.backups = prefs.log_backups
        self.demo = demo
        if self.handler:
            self.handler.maxBytes = self.size
            self.handler.backupCount = self.backups
        if not self.enabled or self.target() != self.path:
            self.close()
            self.recent.clear()

    def close(self):
        if self.handler:
            self.handler.close()
        self.handler = self.path = None

    def clear(self):
        self.close()
        self.recent.clear()
        path = self.target()
        for suffix in ["", *(f".{i}" for i in range(1, 11))]:
            path.with_name(path.name + suffix).unlink(missing_ok=True)

    def open(self, path):
        if self.handler:
            self.handler.close()
        self.recent.clear()
        self.path = path
        self.handler = None
        try:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.handler = JournalHandler(
                path, maxBytes=self.size, backupCount=self.backups, encoding="utf-8"
            )
            self.handler.setFormatter(self.formatter)
            self.handler.failed = False
        except OSError:
            pass

    def record(self, event, *, level=logging.INFO, **fields):
        if not self.enabled or level < self.level:
            return
        path = self.target()
        if path != self.path:
            self.open(path)
        text = " ".join([event, *(f"{key}={value}" for key, value in fields.items())])
        entry = logging.LogRecord("telelog", level, "", 0, text, (), None)
        self.recent.append((level, self.formatter.format(entry)))
        if self.handler:
            self.handler.handle(entry)


journal = Journal()
record = journal.record


def failure(event, exc):
    # Avoid exception strings, source lines, locals and full filesystem paths.
    stack = " > ".join(
        f"{Path(frame.f_code.co_filename).name}:{line}:{frame.f_code.co_name}"
        for frame, line in traceback.walk_tb(exc.__traceback__)
    )
    record(event, level=logging.ERROR, error=type(exc).__name__, stack=stack)


@contextmanager
def timed(event, **fields):
    start = time.perf_counter()
    try:
        yield
    except Exception as exc:
        failure(event + ".failed", exc)
        raise
    else:
        record(
            event,
            level=logging.DEBUG,
            elapsed_ms=round((time.perf_counter() - start) * 1000, 2),
            **fields,
        )


class Diagnostics(ModalScreen):
    def __init__(self, minimum=logging.DEBUG):
        super().__init__()
        self.minimum = minimum

    BINDINGS = (Binding("escape", "dismiss", priority=True),)
    DEFAULT_CSS = """
    Diagnostics { background: black; }
    Diagnostics Log {height:1fr; background: black; color: #c1c1c1;}
    Diagnostics Static {height: auto; color: #98aab9;}
    """

    def compose(self) -> ComposeResult:
        yield Static("", markup=False)
        yield Log(max_lines=200, auto_scroll=True)

    def on_mount(self):
        self.last = None
        self.refresh_log()
        self.set_interval(0.5, self.refresh_log)

    def refresh_log(self):
        lines = tuple(line for level, line in journal.recent if level >= self.minimum)
        if self.last == lines:
            return
        previous = self.last
        self.last = lines
        target = (
            self.app.tr("log_disabled")
            if not journal.enabled
            else journal.target()
            if not journal.path or journal.handler and not journal.handler.failed
            else self.app.tr("log_memory")
        )
        self.query_one(Static).update(self.app.tr("log_title", target))
        log = self.query_one(Log)
        if previous and lines[: len(previous)] == previous:
            log.write_lines(lines[len(previous) :])
            return
        log.clear()
        log.write_lines(self.last or [self.app.tr("log_empty")])
