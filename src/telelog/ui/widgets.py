from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Input, Static

from ..diagnostics import timed
from ..shortcuts import ACTIONS


class CommandInput(Input):
    async def on_key(self, event):
        name = self.app.shortcuts.get(event.key)
        if not name or (self.value and event.key in ("left", "right")):
            return
        event.stop()
        event.prevent_default()
        if event.key == "left" and name == "browse" and self.app.reading is not None:
            self.app.close_reader()
            return
        with timed("ui.action", action=name):
            await self.app.run_action(ACTIONS[name][0])


class JumpToBottom(Static):
    DEFAULT_CSS = """
    JumpToBottom { display: none; height: 1; text-align:center; color:#a4e9ef; background:#193347; }
    Screen.quiet JumpToBottom {color:#b5aa95; background:#171717;}
    """

    def on_click(self):
        self.app.action_bottom()


class History(VerticalScroll, can_focus=False):
    """Keep keyboard input in the command field while scrolling."""

    def on_mouse_scroll_up(self):
        if self.scroll_y <= 1 and not self.app.listing:
            self.app.load_history(older=True)


MIN_SPLIT_WIDTH = 90


class Panes(Horizontal):
    def on_resize(self, event):
        if self.app.split != (
            self.app.prefs.split and event.size.width >= MIN_SPLIT_WIDTH
        ):
            self.app.call_after_refresh(self.app.apply_panes)


APP_CSS = """
Screen { background: #10161e; }
#bar { background: #193347; color: #a4e9ef; padding: 0 1; }
#panes {height: 1fr;}
#history { width: 1fr; height: 1fr; padding: 1; scrollbar-gutter: stable; }
#hint { color: #99aebf; padding: 0 1; }
#command { height: 1; }
#reply { height: 1; padding: 0 1; text-wrap: nowrap; text-overflow: ellipsis; }
#prompt { width: 2; padding-left: 1; color: #929292; }
Input { width: 1fr; border: none; height: 1; background: #192633; }
Input:focus { border: none; }
Screen.quiet { background: #000000; color: #c1c1c1; background-tint: transparent; }
Screen.quiet #bar, Screen.quiet #hint { background: #000000; color: #929292; }
Screen.quiet Input, Screen.quiet Input:focus {
    background: #000000; color: #c1c1c1; background-tint: transparent;
}
Screen.quiet Input > .input--placeholder { color: #818181; }
Screen.quiet #history {
    scrollbar-background: #000000; scrollbar-color: #333333;
    scrollbar-background-hover: #000000; scrollbar-color-hover: #555555;
}
"""
