import asyncio
import os
import sys
from getpass import getpass
from pathlib import Path
from typing import Annotated

import typer
from telethon.errors import RPCError

from .app import History, JumpToBottom, TeleLog
from .colors import Scheme
from .demo import Demo, DemoPreferences
from .diagnostics import failure, journal, record, timed
from .i18n import startup_text
from .modes import Mode
from .preferences import Preferences
from .startup import Start
from .telegram import Telegram, client_for_user

__all__ = ["History", "JumpToBottom", "TeleLog", "main", "run"]


async def live_session(mode, start, scheme, prefs):
    record("auth.connecting")
    client, remember = client_for_user(prefs.tr)
    try:
        await client.start(
            phone=lambda: input(prefs.tr("phone")),
            code_callback=lambda: getpass(prefs.tr("code")),
            password=lambda: getpass(prefs.tr("password")),
        )
        record("auth.connected")
        remember()
        remote = Telegram(client, prefs.tr)
        with timed("folder.load"):
            await remote.dialogs()
        try:
            await TeleLog(mode, remote, start, scheme, prefs).run_async()
        finally:
            await remote.stop_video()
    finally:
        await client.disconnect()
        record("auth.disconnected")


def run(
    live: Annotated[
        bool, typer.Option("--live", help=startup_text("live_help"))
    ] = False,
    demo: bool = typer.Option(False, "--demo", help=startup_text("demo_help")),
    theme: Annotated[
        Scheme | None, typer.Option("--theme", help=startup_text("theme_help"))
    ] = None,
    mode: Annotated[Mode | None, typer.Option("--mode")] = None,
    start: Annotated[
        Start | None, typer.Option("--start", help=startup_text("start_help"))
    ] = None,
):
    if live == demo:
        raise typer.BadParameter(startup_text("choose_mode"))
    try:
        prefs = (DemoPreferences if demo else Preferences).load()
    except (ValueError, TypeError, OSError) as exc:
        raise typer.BadParameter(
            startup_text(
                "config_error", (DemoPreferences if demo else Preferences).path()
            )
        ) from exc
    journal.configure(prefs, demo)
    record("config.loaded")
    if live:
        use_project_interpreter()
        try:
            asyncio.run(
                live_session(
                    mode, start or prefs.start, theme or prefs.theme, prefs=prefs
                )
            )
        except (EOFError, OSError, ValueError, RuntimeError, RPCError) as exc:
            failure("auth.session_failed", exc)
            typer.echo(
                prefs.tr("telegram_error", type(exc).__name__),
                err=True,
            )
            raise typer.Exit(1) from None
        return
    TeleLog(
        mode, remote=Demo(), start=start or prefs.start, scheme=theme, prefs=prefs
    ).run()


def use_project_interpreter():
    # Linux TUN routing uses /proc/<pid>/exe, not the console script name.
    if sys.platform != "linux" or getattr(sys, "frozen", False):
        return
    binary = Path(sys.executable).with_name("telelog-python")
    if binary.is_file() and Path("/proc/self/exe").resolve() != binary.resolve():
        os.execv(binary, [str(binary), *sys.argv])


def main():
    try:
        typer.run(run)
    except Exception as exc:
        failure("app.unhandled", exc)
        raise
    finally:
        journal.close()
