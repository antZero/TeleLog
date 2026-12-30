"""Local clipboard helpers for terminals without OSC 52 support."""

import os
import shutil
import subprocess


def copy_local(text: str) -> bool:
    if os.environ.get("SSH_CONNECTION"):
        return False
    for display, command in (
        ("WAYLAND_DISPLAY", ["wl-copy"]),
        ("DISPLAY", ["xclip", "-selection", "clipboard"]),
    ):
        if os.environ.get(display) and shutil.which(command[0]):
            try:
                subprocess.run(
                    command,
                    input=text.encode(),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=1,
                    check=True,
                )
            except (OSError, subprocess.SubprocessError):
                continue
            return True
    return False
