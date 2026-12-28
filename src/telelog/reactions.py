from rich.text import Text
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

EMOJI = ("👍", "👎", "❤", "🔥", "🥰", "👏", "😁", "🤔", "😢", "🎉", "🤩", "🙏")


class ReactionPicker(ModalScreen):
    DEFAULT_CSS = """
    ReactionPicker {align: center middle; background: black 60%;}
    ReactionPicker Vertical {
        width: 62; max-width: 100%; height: auto; max-height: 100%;
        background: #10161e; border: round #8598a7; padding: 0 1;
    }
    ReactionPicker #choices {margin: 1 0;}
    ReactionPicker #keys {color: #99aebf;}
    """

    def __init__(self, source, post):
        super().__init__()
        self.source = source
        self.post = post
        self.index = next(
            (
                i
                for i, e in enumerate(EMOJI)
                if any(r.mine and r.emoji == e for r in post.reactions)
            ),
            0,
        )

    def compose(self):
        with Vertical():
            yield Static(Text(self.source + "  ·  #" + str(self.post.id), style="bold"))
            yield Static(Text(" ".join(self.post.display_body().split())[:85]))
            yield Static(id="choices")
            yield Static(self.app.tr("reaction_keys"), id="keys", markup=False)

    def on_mount(self):
        self.draw_choices()

    def draw_choices(self):
        row = Text()
        for i, emoji in enumerate(EMOJI):
            row.append(" " + emoji + " ", "reverse" if i == self.index else "")
        if self.post.reactions:
            row.append("\n" + self.post.reaction_summary())
        self.query_one("#choices", Static).update(row)

    def on_key(self, event):
        event.stop()
        event.prevent_default()
        if event.key == "escape" or self.app.shortcuts.get(event.key) == "back":
            self.dismiss()
        elif event.key == "enter":
            self.dismiss(EMOJI[self.index])
        elif event.key in ("delete", "backspace"):
            self.dismiss("")
        elif event.key in ("left", "right", "up", "down"):
            self.index = (
                self.index + (1 if event.key in ("right", "down") else -1)
            ) % len(EMOJI)
            self.draw_choices()
