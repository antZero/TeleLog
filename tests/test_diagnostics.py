import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from textual.widgets import Input, Log

from telelog import diagnostics, streaming
from telelog.cli import TeleLog
from telelog.demo import Demo


def test_late_player_failure(monkeypatch):
    async def run():
        output = asyncio.StreamReader()
        proc = SimpleNamespace(stdout=output, wait=AsyncMock(return_value=0))
        monkeypatch.setattr(
            streaming.shutil,
            "which",
            lambda name: name if name == "gst-play-1.0" else None,
        )
        monkeypatch.setattr(
            asyncio, "create_subprocess_exec", AsyncMock(return_value=proc)
        )
        failed = asyncio.Event()
        assert await streaming.play("http://localhost/secret", failed.set)
        output.feed_data(b"ERROR missing decoder for http://localhost/secret\n")
        output.feed_eof()
        await asyncio.wait_for(failed.wait(), 2)
        log = diagnostics.log_path().read_text()
        assert "reason=decoder" in log and "player.exit" in log
        assert "secret" not in log

    asyncio.run(run())


def test_logs_screen():
    async def run():
        app = TeleLog(remote=Demo())
        async with app.run_test() as pilot:
            original = app.screen
            app.query_one(Input).value = ":logs"
            await pilot.press("enter")
            assert isinstance(app.screen, diagnostics.Diagnostics)
            assert app.screen.query_one(Log).line_count
            await pilot.press("escape")
            assert app.screen is original

    asyncio.run(run())


def test_memory_fallback(tmp_path, monkeypatch):
    blocked = tmp_path / "file"
    blocked.touch()
    monkeypatch.setattr(diagnostics, "log_path", lambda: blocked / "test.log")
    journal = diagnostics.Journal()
    journal.record("test")
    assert journal.handler is None and journal.recent[-1][1].endswith("test")


def test_commands_and_redaction():
    async def run():
        app = TeleLog(remote=Demo())
        async with app.run_test() as pilot:

            async def command(text):
                app.query_one(Input).value = text
                await pilot.press("enter")

            await command(":debug on")
            await pilot.press("down")
            await command(":unknown-secret")
            try:
                raise RuntimeError("private message")
            except RuntimeError as exc:
                diagnostics.failure("app.unhandled", exc)
            path = diagnostics.journal.target()
            log = path.read_text()
            assert "ui.action" in log and "elapsed_ms=" in log
            assert "test_diagnostics.py" in log
            assert "private message" not in log and "unknown-secret" not in log
            await command(":logs error")
            assert len(app.screen.last) == 1
            assert "app.unhandled" in app.screen.last[0]
            await pilot.press("escape")
            await command(":debug off")
            assert app.prefs.log_level == "INFO"
            diagnostics.log_path().write_text("live")
            await command(":logs clear")
            assert not path.exists() and diagnostics.log_path().read_text() == "live"

    asyncio.run(run())


def test_levels_rotation_and_disable():
    from telelog.preferences import Preferences

    journal = diagnostics.Journal()
    journal.configure(Preferences(log_level="ERROR", log_backups=1))
    journal.record("skip")
    assert not journal.target().exists()
    journal.size = 100
    for i in range(5):
        journal.record("failed", level=40, attempt=i)
    assert journal.target().with_suffix(".log.1").exists()
    assert not journal.target().with_suffix(".log.2").exists()
    journal.configure(Preferences(log_enabled=False))
    journal.clear()
    journal.record("skip", level=40)
    assert not journal.recent and not journal.target().exists()


def test_gstreamer_window_closed():
    async def run(extra=b"", code=0):
        output = asyncio.StreamReader()
        output.feed_data(
            b" "
            * 4080
            + b"ERROR Output window was closed for http://localhost/secret\n"
            b"ERROR debug information: gstximagesink.c\n" + extra
        )
        output.feed_eof()
        proc = SimpleNamespace(stdout=output, wait=AsyncMock(return_value=code))
        return await streaming.monitor(proc, "gst-play-1.0")

    assert asyncio.run(run())
    assert not asyncio.run(run(b"ERROR missing decoder"))
    assert not asyncio.run(run(code=1))
