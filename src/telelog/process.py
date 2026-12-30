"""Environment for external desktop applications."""

import os
import sys


def desktop_env():
    if sys.platform != "linux" or not getattr(sys, "frozen", False):
        return None
    # PyInstaller prepends its own libraries, which can break system players.
    env = os.environ.copy()
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is None:
        env.pop("LD_LIBRARY_PATH", None)
    else:
        env["LD_LIBRARY_PATH"] = original
    return env
