"""Terminal-only cover. No chat or diagnostic data enters the generated rows."""

from datetime import datetime
from time import time

from rich.control import Control
from rich.segment import Segment
from rich.style import Style

MODES = ("off", "blank", "logs")
MAX_DELAY = 60
INTERVAL = 2
SAMPLES = (
    "scheduler   checking pending jobs",
    "worker-02   queue drained  pending=0",
    "api         GET /health  200  3ms",
    "cache       refresh complete  entries=128",
    "worker-01   task completed  elapsed=18ms",
    "api         GET /metrics  200  5ms",
    "scheduler   next run in 12s",
)


class CoverFrame:
    def __init__(self, mode, size):
        self.mode = mode
        self.size = size
        self.tick = int(time() // INTERVAL)

    def __rich_console__(self, console, options):
        yield Control.clear().segment
        yield Control.home().segment
        if self.mode == "logs":
            style = Style(color="#929292")
            for y in range(self.size.height):
                index = self.tick - self.size.height + 1 + y
                stamp = datetime.fromtimestamp(index * INTERVAL).strftime("%H:%M:%S")
                text = f" {stamp}  INFO  {SAMPLES[index % len(SAMPLES)]}"
                yield Control.move_to(0, y).segment
                yield Segment(text[: max(0, self.size.width - 1)], style)
            yield Control.home().segment


class Privacy:
    def __init__(self, app):
        self.app = app
        self.mode = None
        self.manual = False
        self.pending = None
        self.ticker = None
        self.last_frame = None

    def cancel_delay(self):
        if self.pending:
            self.pending.stop()
            self.pending = None

    def configure(self):
        self.cancel_delay()
        prefs = self.app.prefs
        if self.manual:
            return
        if self.app.app_focus or prefs.hide_mode == "off":
            self.show(None)
        elif prefs.hide_delay and not self.mode:
            self.pending = self.app.set_timer(prefs.hide_delay, self.hide_after_delay)
        else:
            self.show(prefs.hide_mode)

    def hide_after_delay(self):
        self.pending = None
        if (
            not self.manual
            and not self.app.app_focus
            and self.app.prefs.hide_mode != "off"
        ):
            self.show(self.app.prefs.hide_mode)

    def toggle(self):
        self.cancel_delay()
        self.manual = not bool(self.mode)
        self.show(
            ("logs" if self.app.prefs.hide_mode == "logs" else "blank")
            if self.manual
            else None
        )

    def show(self, mode):
        if mode == self.mode:
            return
        self.mode = mode
        self.last_frame = None
        if self.ticker:
            self.ticker.stop()
            self.ticker = None
        if mode == "logs":
            self.ticker = self.app.set_interval(INTERVAL, self.app.refresh)
        self.app.refresh()

    def frame(self):
        frame = CoverFrame(self.mode, self.app.size)
        key = (frame.size, frame.tick if self.mode == "logs" else None)
        if key == self.last_frame:
            return None
        self.last_frame = key
        return frame
