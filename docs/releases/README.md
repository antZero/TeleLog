# Building and releasing TeleLog

Use a clean checkout on Linux x86-64 or Windows x86-64. Install uv, then run these commands in the repository root on each target system.

```sh
uv python install 3.12
uv run --python 3.12 --managed-python --locked --group build python scripts/build_binary.py
```

The build runs `--help` and `--smoke-test` before creating the archive and its SHA-256 file under `dist/`. The smoke test uses a temporary home, starts the offline terminal UI, checks the settings assets, translations and sample media, and initializes Tcl. To build the wheel and source distribution, run `uv build`.

## Release checklist

1. Match the version in `pyproject.toml`, README, and `docs/releases/vX.Y.Z.md`. Run the CI workflow on the release branch. Branch pushes and manual runs only produce test artifacts.
2. Extract each native build on its target OS. Start `--demo` in a terminal, change formats, open settings with F12, browse the coffee album, open a file and exit with `:q`. Check Cyrillic text in a narrow terminal. No Telegram login is needed.
3. After review and merge, create an annotated `vX.Y.Z` tag on the tested main commit and push that tag. The tag workflow checks the version, runs the tests, rebuilds both binaries, verifies their checksums and creates a GitHub **draft**.
4. Check the draft notes, two archives, two checksum files, wheel and source distribution. Verify the downloads on both platforms before publishing the draft manually. PyPI publication is separate.
