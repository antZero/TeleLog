"""Create and smoke-test a native TeleLog executable and release archive."""

import hashlib
import platform
import subprocess
import sys
import tarfile
import zipfile
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    windows = sys.platform == "win32"
    if sys.platform not in ("linux", "win32") or platform.machine().lower() not in (
        "x86_64",
        "amd64",
    ):
        raise SystemExit("This build targets Linux or Windows x86-64.")
    out = ROOT / "dist"
    os_name = "windows" if windows else "linux"
    name = f"telelog-{version('telelog')}-{os_name}-x86_64"
    exe = out / ("telelog.exe" if windows else "telelog")
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "scripts/telelog.spec"],
        cwd=ROOT,
        check=True,
    )
    for arg in ("--help", "--smoke-test"):
        subprocess.run([exe, arg], check=True, timeout=90, cwd=out)
    paths = [
        exe,
        ROOT / "LICENSE",
        ROOT / "README.md",
        ROOT / "src/telelog/static/licenses.txt",
    ]
    archive = out / (name + (".zip" if windows else ".tar.gz"))
    if windows:
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for path in paths:
                bundle.write(path, path.name)
    else:
        with tarfile.open(archive, "w:gz") as bundle:
            for path in paths:
                bundle.add(path, arcname=path.name)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / (archive.name + ".sha256")).write_text(
        f"{digest}  {archive.name}\n", encoding="ascii", newline="\n"
    )
    print(archive)


if __name__ == "__main__":
    build()
