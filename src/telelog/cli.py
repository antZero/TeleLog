import asyncio
import os
import sys
from datetime import datetime
from getpass import getpass
from pathlib import Path
from typing import Annotated, ClassVar

import typer
from rich.text import Text
from telethon.errors import RPCError
from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Input, Static

from .model import Message, demo_chats
from .modes import Mode, render
from .telegram import Telegram, client_for_user

HINT = "F2/F3 режим   F4 чат   F5/F6 папки   PgUp/PgDn история   :help   :q"
HELP = ":folders  :folder N  :ls  :use <номер или имя>  :more  :mode docker|minimal|spring|json  :q  •  :: для текста с двоеточием"


class TeleLog(App):
    CSS = """
    Screen { background: #10161e; }
    #bar { background: #193347; color: #a4e9ef; padding: 0 1; }
    #history { height: 1fr; padding: 1; }
    #hint { color: #99aebf; padding: 0 1; }
    Input { border: none; height: 1; background: #192633; }
    Input:focus { border: none; }
    """
    BINDINGS: ClassVar = [
        ("f2", "previous", ""),
        ("f3", "next", ""),
        ("f5", "folder(-1)", ""),
        ("f6", "folder(1)", ""),
        ("f4", "chat", ""),
        ("pageup", "up_page", ""),
        ("pagedown", "down_page", ""),
    ]

    def __init__(self, mode: Mode = Mode.docker, remote: Telegram | None = None):
        super().__init__()
        self.remote = remote
        self.chats = {name: [] for name in remote.peers} if remote else demo_chats()
        self.folders = (
            remote.folders
            if remote
            else [
                ("Все", list(self.chats)),
                ("Работа", ["backend", "coffee"]),
                ("Личные", ["alex", "saved"]),
            ]
        )
        self.folder = 0
        self.numbers = {name: str(i) for i, name in enumerate(self.chats)}
        self.loaded = set()
        self.listing = False
        self.current = next(iter(self.chats))
        self.style_mode = mode
        self.drafts = {}

    def compose(self) -> ComposeResult:
        yield Static(id="bar", markup=False)
        with VerticalScroll(id="history"):
            yield Static(id="messages", markup=False)
        yield Static(HINT, id="hint", markup=False)
        yield Input(placeholder="Сообщение или :команда")

    def on_mount(self):
        self.query_one(Input).focus()
        self.redraw_chat()
        if self.remote:
            self.listener = self.remote.listen(self.receive)
            self.load_history()

    def on_unmount(self):
        if self.remote and hasattr(self, "listener"):
            self.remote.client.remove_event_handler(self.listener)

    def merge(self, name, messages):
        indexed = {m.id: m for m in self.chats[name]}
        indexed.update({m.id: m for m in messages})
        self.chats[name] = sorted(indexed.values(), key=lambda m: m.id)

    def receive(self, name, message):
        self.merge(name, [message])
        if name != self.current and message.sender != "me":
            self.remote.unread[name] += 1
        if self.listing == "chats" and name in self.folders[self.folder][1]:
            self.show_list(reset=False)
        elif not self.listing and name == self.current:
            self.redraw_chat()

    def load_history(self, older=False):
        name = self.current
        if not self.remote or (name in self.loaded and not older):
            return
        offset = self.chats[name][0].id if older and self.chats[name] else 0

        async def fetch():
            try:
                rows = await self.remote.history(name, offset)
            except (OSError, ValueError, RuntimeError, RPCError) as exc:
                self.query_one("#hint", Static).update(
                    f"История {name}: {type(exc).__name__}. Повторите :more"
                )
                return
            self.merge(name, rows)
            self.loaded.add(name)
            if self.current == name and not self.listing:
                self.redraw_chat()
                if offset:
                    self.query_one(VerticalScroll).scroll_home(animate=False)
                if not rows:
                    self.query_one("#hint", Static).update("Больше сообщений нет")

        self.query_one("#hint", Static).update("Загрузка истории…")
        self.run_worker(fetch(), group=name, exclusive=True)

    def action_folder(self, step):
        self.folder = (self.folder + step) % len(self.folders)
        self.show_list()

    def show_list(self, reset=True, overview=False):
        self.listing = "folders" if overview else "chats"
        title, names = self.folders[self.folder]
        unread = self.remote.unread if self.remote else {}
        lines = Text()
        if overview:
            header = "Папки"
            hint = ":folder N открыть    F5/F6 сменить папку    :back вернуться"
            for i, (label, items) in enumerate(self.folders):
                lines.append(
                    f"{'›' if i == self.folder else ' '} {i:3}   {label}  ({len(items)})\n",
                    "bold cyan" if i == self.folder else "",
                )
        else:
            header = f"{self.folder} · {title}   /   {len(names)} чатов"
            hint = "F5/F6 папки   :folders список   :use N открыть   :back вернуться"
            lines.append("    №    Новые   Чат\n", "dim")
            for name in names:
                count = unread.get(name) or ""
                label = (
                    name.partition(" · ")[2]
                    if self.remote and name != "saved"
                    else name
                )
                lines.append(
                    f"{'›' if name == self.current else ' '} {self.numbers[name]:>3}  ",
                    "cyan",
                )
                lines.append(f"{count:>7}   ", "bold yellow")
                lines.append(label + "\n", "bold" if count else "")
            if not names:
                lines.append("В папке нет чатов", "dim")
        self.query_one("#bar", Static).update(f"TeleLog  /  {header}")
        self.query_one("#messages", Static).update(lines)
        self.query_one("#hint", Static).update(hint)
        if reset:
            self.query_one(VerticalScroll).scroll_home(animate=False)

    def redraw_chat(self):
        self.listing = False
        status = "LIVE" if self.remote else "DEMO"
        rows = self.chats[self.current]
        self.query_one("#bar", Static).update(
            f"TeleLog  /  {status}   •   {self.current}   /   {self.style_mode.value}   •   {len(rows)}"
        )
        lines = Text("\n").join(render(m, self.current, self.style_mode) for m in rows)
        self.query_one("#messages", Static).update(lines)
        self.query_one(VerticalScroll).scroll_end(animate=False)
        self.query_one("#hint", Static).update(HINT)

    def cycle(self, step):
        modes = list(Mode)
        self.style_mode = modes[(modes.index(self.style_mode) + step) % len(modes)]
        self.redraw_chat()

    def action_previous(self):
        self.cycle(-1)

    def action_next(self):
        self.cycle(1)

    def action_up_page(self):
        self.query_one(VerticalScroll).scroll_page_up()

    def action_down_page(self):
        self.query_one(VerticalScroll).scroll_page_down()

    def switch(self, name):
        field = self.query_one(Input)
        self.drafts[self.current] = field.value
        self.current = name
        field.value = self.drafts.get(name, "")
        field.cursor_position = len(field.value)
        self.redraw_chat()

        self.load_history()

    def action_chat(self):
        names = self.folders[self.folder][1]
        if names:
            self.switch(
                names[(names.index(self.current) + 1) % len(names)]
                if self.current in names
                else names[0]
            )

    async def on_input_submitted(self, event: Input.Submitted):
        value = event.value.strip()
        event.input.value = ""
        if not value:
            return
        hint = self.query_one("#hint", Static)
        if not value.startswith(":") or value.startswith("::"):
            if self.listing:
                event.input.value = value
                hint.update("Выберите чат через :use или вернитесь через :back")
                return
            body = value.removeprefix(":")
            if self.remote:
                name = self.current
                hint.update("Отправка…")
                try:
                    sent = await self.remote.send(name, body)
                except (OSError, ValueError, RuntimeError, RPCError) as exc:
                    event.input.value = value
                    hint.update(f"Нет подтверждения отправки ({type(exc).__name__})")
                    return
                self.merge(name, [sent])
            else:
                self.chats[self.current].append(Message(datetime.now(), "me", body))
            self.redraw_chat()
            return
        match value.split():
            case [":q"]:
                self.exit()
            case [":folders"]:
                self.show_list(overview=True)
            case [":folder", number] if (
                number.isdecimal()
                and len(number) < 6
                and int(number) < len(self.folders)
            ):
                self.folder = int(number)
                self.show_list()
            case [":ls"]:
                self.show_list()
            case [":back"]:
                self.redraw_chat()
            case [":more"] if self.remote and not self.listing:
                self.load_history(older=True)
            case [":use", number] if (
                number.isascii()
                and number.isdigit()
                and len(number) < 9
                and int(number) < len(self.chats)
            ):
                self.switch(list(self.chats)[int(number)])
            case [":use", name] if name in self.chats:
                self.switch(name)
            case [":mode", name] if name in Mode:
                self.style_mode = Mode(name)
                self.redraw_chat()
            case [":help"]:
                hint.update(HELP)
            case _:
                hint.update("Проверьте команду или аргумент. " + HELP)


async def live_session(mode):
    client, remember = client_for_user()
    try:
        await client.start(
            phone=lambda: input("Номер телефона (+...): "),
            code_callback=lambda: getpass("Код Telegram: "),
            password=lambda: getpass("Пароль 2FA: "),
        )
        remember()
        remote = Telegram(client)
        await remote.dialogs()
        await TeleLog(mode, remote).run_async()
    finally:
        await client.disconnect()


def run(
    live: Annotated[
        bool, typer.Option("--live", help="Подключить личный Telegram")
    ] = False,
    demo: bool = typer.Option(False, "--demo", help="Открыть локальные тестовые чаты"),
    mode: Annotated[Mode, typer.Option("--mode")] = Mode.docker,
):
    if live == demo:
        raise typer.BadParameter("Укажите один режим подключения --demo или --live")
    if live:
        use_project_interpreter()
        try:
            asyncio.run(live_session(mode))
        except (EOFError, OSError, ValueError, RuntimeError, RPCError) as exc:
            typer.echo(
                f"Ошибка Telegram ({type(exc).__name__}). Проверьте подключение и данные входа.",
                err=True,
            )
            raise typer.Exit(1) from None
        return
    TeleLog(mode).run()


def use_project_interpreter():
    # Linux TUN routing uses /proc/<pid>/exe, not the console script name.
    if sys.platform != "linux":
        return
    binary = Path(sys.executable).with_name("telelog-python")
    if binary.is_file() and Path("/proc/self/exe").resolve() != binary.resolve():
        os.execv(binary, [str(binary), *sys.argv])


def main():
    typer.run(run)
