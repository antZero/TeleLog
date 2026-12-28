from rich.text import Text
from telethon.errors import RPCError
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static, TextArea

from .diagnostics import timed


class MessageDialog(ModalScreen):
    BINDINGS = (
        Binding("escape", "cancel", priority=True),
        Binding("ctrl+s", "save", priority=True),
        Binding("ctrl+y", "confirm_delete", priority=True),
    )
    DEFAULT_CSS = """
    MessageDialog {align: center middle; background: black 60%;}
    MessageDialog Vertical {
        width: 78; max-width: 100%; height: 15; max-height: 100%;
        background: #10161e; border: round #8598a7; padding: 0 1;
    }
    MessageDialog TextArea {height: 1fr; background: #10161e;}
    MessageDialog #status {height: auto; color: #b5aa95;}
    MessageDialog #title {height: 1; text-wrap: nowrap; text-overflow: ellipsis;}
    """

    def __init__(self, name, target, delete):
        super().__init__()
        self.name_key = name
        self.target = target
        self.delete = delete
        self.busy = False

    def compose(self):
        tr = self.app.tr
        with Vertical():
            title = tr("web_delete_message" if self.delete else "web_edit_message")
            yield Static(
                Text(f"{title} · {self.name_key} · #{self.target.id}", style="bold"),
                id="title",
            )
            yield TextArea(
                self.target.display_body() if self.delete else self.target.body,
                read_only=self.delete,
            )
            yield Static(
                tr("delete_confirm" if self.delete else "edit_confirm"),
                id="status",
                markup=False,
            )

    def on_mount(self):
        self.query_one(TextArea).focus()

    def action_cancel(self):
        if not self.busy:
            self.dismiss()

    def action_save(self):
        if not self.delete:
            self.submit()

    def action_confirm_delete(self):
        if self.delete:
            self.submit()

    def submit(self):
        if self.busy:
            return
        field = self.query_one(TextArea)
        status = self.query_one("#status", Static)
        if not self.delete:
            if not field.text.strip():
                status.update(self.app.tr("empty_edit"))
                return
            if field.text == self.target.body:
                self.dismiss()
                return
        self.busy = True
        field.read_only = True
        status.update(self.app.tr("sending"))
        self.run_worker(self.commit_change(None if self.delete else field.text))

    async def commit_change(self, body):
        try:
            with timed("chat.delete" if self.delete else "chat.edit"):
                if self.app.remote:
                    await self.app.remote.change_message(
                        self.name_key, self.target, body
                    )
        except (OSError, RuntimeError, ValueError, RPCError) as exc:
            self.busy = False
            self.query_one(TextArea).read_only = self.delete
            self.query_one("#status", Static).update(
                self.app.tr("change_failed", type(exc).__name__)
            )
            return
        self.dismiss((self.target.id, body))
