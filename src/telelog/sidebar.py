"""The visible part of the folder or chat list in split view."""

from rich.text import Text
from textual.widgets import Static

from .feeds import Feed


class Sidebar(Static):
    DEFAULT_CSS = """
    Sidebar {
        display: none;
        width: 30%;
        min-width: 28;
        max-width: 44;
        height: 1fr;
        border-right: solid #454c54;
        padding: 0 1;
    }
    """
    rows = ()
    first = 0
    selected = -1

    def show_rows(self, title, rows, selected, empty):
        self.title_text = title
        self.rows = rows
        self.selected = selected
        self.empty = empty
        self.paint_rows()

    def on_resize(self):
        if hasattr(self, "title_text"):
            self.paint_rows()

    def on_mouse_scroll_up(self, event):
        self.scroll_rows(-3)
        event.stop()

    def on_mouse_scroll_down(self, event):
        self.scroll_rows(3)
        event.stop()

    def scroll_rows(self, step):
        if not self.app.listing:
            self.app.show_list()
        if self.rows:
            target = max(0, min(len(self.rows) - 1, self.selected + step))
            self.app.action_move(target - self.selected)

    def paint_rows(self):
        width = max(1, self.content_size.width)
        height = max(1, self.content_size.height - 1)
        palette = self.app.palette
        focused = bool(self.app.listing)
        header = Text(self.title_text, style="bold " + palette.accent)
        header.truncate(width, overflow="ellipsis")
        lines = [header]
        if not self.rows:
            lines.append(Text(self.empty, style="dim"))
        if self.selected < self.first:
            self.first = max(0, self.selected)
        elif self.selected >= self.first + height:
            self.first = self.selected - height + 1
        self.first = min(self.first, max(0, len(self.rows) - height))
        for i, (key, label, count) in enumerate(
            self.rows[self.first : self.first + height], self.first
        ):
            active = i == self.selected
            mark = (
                "›" if active and focused else "•" if key == self.app.current else " "
            )
            line = Text(mark + " ", palette.accent)
            line.append(
                ("≡ " if isinstance(key, Feed) else "") + label.replace("\n", " "),
                "bold" if count else "",
            )
            suffix = f" {count}" if count != "" else ""
            line.truncate(max(1, width - len(suffix)), overflow="ellipsis", pad=True)
            line.append(suffix, palette.sender)
            if active:
                line.stylize(
                    f"bold on {palette.selection if focused else palette.post}"
                )
            lines.append(line)
        self.update(Text("\n").join(lines))

    def on_click(self, event):
        offset = event.get_content_offset(self)
        if offset is None or offset.y < 1:
            return
        index = self.first + offset.y - 1
        if index < len(self.rows):
            self.app.open_entry(self.rows[index][0])
