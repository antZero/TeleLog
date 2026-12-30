import asyncio
import os
import sys
from unittest.mock import AsyncMock, Mock

from telelog import media
from telelog.process import desktop_env


def test_frozen_viewer(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    spawn = AsyncMock()
    spawn.return_value.wait.return_value = 0
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    asyncio.run(media.photo_window("photo.jpg", "1/2"))
    assert spawn.call_args.args == (
        sys.executable,
        "--photo-window",
        "photo.jpg",
        "1/2",
    )


def test_windows_file_association(monkeypatch):
    start = Mock()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(os, "startfile", start, raising=False)
    asyncio.run(media.open_file("sample.txt"))
    start.assert_called_once_with("sample.txt")


def test_linux_player_environment(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    assert "LD_LIBRARY_PATH" not in desktop_env()
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/custom")
    assert desktop_env()["LD_LIBRARY_PATH"] == "/custom"
    assert os.environ["LD_LIBRARY_PATH"] == "/bundle"
