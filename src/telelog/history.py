from bisect import bisect_right
from dataclasses import dataclass

from rich.text import Text
from textual.strip import Strip
from textual.widgets import Static

from .modes import Mode, preview, render


@dataclass
class PostLayout:
    text: Text
    lines: list[Text]


class Messages(Static):
    """Keep wrapped posts for the current view and paint only requested rows."""

    def __init__(self):
        super().__init__(id="messages", markup=False)
        self.cache = {}
        self.rows = []
        self.blocks = []
        self.offsets = []
        self.height_rows = 0
        self.selected = None
        self.gap = 0

    def update(self, content="", *, layout=True):
        # Lists and the single-post reader use the ordinary Static renderer.
        self.rows = []
        self.blocks = []
        self.height_rows = 0
        super().update(content, layout=layout)

    @property
    def content(self):
        if not self.blocks:
            return super().content
        separator = Text("\n" * (self.gap + 1))
        return separator.join(block.text for block in self.blocks)

    def show_posts(
        self,
        rows,
        posts,
        width,
        mode,
        palette,
        compact,
        selected,
        expanded,
        divider,
        template,
    ):
        pattern = template if mode == Mode.template else None
        cache = {}
        blocks = []
        offsets = []
        height = 0
        for index, (message, source) in enumerate(posts):
            short = compact and not (index == selected and expanded)
            prefix = divider.get(index)
            key = (
                message,
                message.reactions,
                source,
                width,
                mode,
                palette,
                short,
                prefix,
                pattern,
            )
            block = self.cache.get(key)
            if block is None:
                text = render(message, source, mode, palette, template)
                if short:
                    text = preview(text, width, palette)
                if message.reactions and not mode.structured:
                    text.append("\n" + message.reaction_summary(), palette.accent)
                if prefix:
                    text = Text(prefix, palette.accent) + text
                block = PostLayout(text, list(text.wrap(self.app.console, width)))
            cache[key] = block
            blocks.append(block)
            offsets.append(height)
            height += len(block.lines) + int(compact)
        self.cache = cache
        if not blocks:
            self.update(Text())
            return
        height -= int(compact)
        layout = not self.blocks or self.height_rows != height
        self.height_rows = height
        self.gap = int(compact)
        self.wrap_width = width
        self.rows = rows
        self.blocks = blocks
        self.offsets = offsets
        self.selected = selected
        self.highlight = palette.post
        if layout:
            self.clear_cached_dimensions()
        self.refresh(layout=layout)

    def on_resize(self, event):
        if (
            self.blocks
            and event.size.width > 0
            and self.wrap_width != max(4, event.size.width)
        ):
            self.app.call_after_refresh(self.app.resize_history)

    def get_content_height(self, container, viewport, width):
        if self.blocks:
            return self.height_rows
        return super().get_content_height(container, viewport, width)

    def get_selection(self, selection):
        if not self.blocks:
            return super().get_selection(selection)
        parts = []
        for start, block in zip(self.offsets, self.blocks):
            for row, line in enumerate(block.lines):
                span = selection.get_span(start + row)
                if span is not None:
                    left, right = span
                    parts.append(line.plain[left : None if right < 0 else right])
            if self.gap and selection.get_span(start + len(block.lines)) is not None:
                parts.append("")
        return "\n".join(parts), "\n"

    def render_line(self, y):
        if not self.blocks:
            return super().render_line(y)
        style = self.visual_style.rich_style
        index = bisect_right(self.offsets, y) - 1
        row = y - self.offsets[index]
        lines = self.blocks[index].lines
        if index < 0 or row >= len(lines):
            return Strip.blank(self.size.width, style)
        line = lines[row]
        if index == self.selected:
            line = line.copy()
            line.stylize(f"on {self.highlight}")
        if self.text_selection and (span := self.text_selection.get_span(y)):
            line = line.copy()
            line.stylize("reverse", span[0], None if span[1] < 0 else span[1])
        strip = Strip(line.render(self.app.console)).apply_style(style)
        return strip.apply_offsets(0, y).adjust_cell_length(self.size.width, style)
