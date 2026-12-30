"""One-file console build for Windows and Linux."""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

# uv-managed Linux Python stores Tcl outside the system loader paths.
libraries = []
if sys.platform == "linux":
    libraries = [
        (str(p), ".") for p in (Path(sys.base_prefix) / "lib").glob("libtcl*.so")
    ]

assets = collect_data_files(
    "telelog", includes=["demo.ogg", "demo.webm", "static/*", "locales/*.json"]
)
assets += collect_data_files("textual")
assets += copy_metadata("telelog", recursive=True)
analysis = Analysis(
    ["launcher.py"],
    binaries=libraries,
    datas=assets,
    hiddenimports=collect_submodules("textual"),
)


# Package hooks can add installation records with absolute local paths.
def distributable(entry):
    return Path(entry[0]).name not in {
        "direct_url.json",
        "uv_build.json",
        "uv_cache.json",
    }


exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    list(filter(distributable, analysis.binaries)),
    list(filter(distributable, analysis.datas)),
    [("X utf8", None, "OPTION")],
    name="telelog",
    console=True,
    upx=False,
)
