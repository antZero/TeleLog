# TeleLog refactoring

Work on `refactor/architecture`. Preserve commands, configuration, localized labels, drafts and navigation. Keep the demo offline. Each stage should remain usable from an installed wheel.

1. Build the five settings tabs in React and TypeScript. Keep the loopback API and session token. Ship local production assets so Python users do not need Node.
2. Verify the browser against an isolated demo using Playwright. Check feed editing, stale saves, translations, diagnostics and preview. Remove the old form only after verification.
3. Characterize command routing, including escaped colons and input in lists and the reader. Extract message submission and command handling incrementally.
4. Separate attachment transfer and cancellation from Textual notifications.
5. Consolidate navigation, history, read receipts and feed settings in small steps. Preserve scroll position, selection and drafts.
6. Separate demo fixtures, review package boundaries and update developer documentation.

Run Ruff and pytest for Python changes. For browser changes run type checking, unit and browser tests, rebuild assets and inspect the wheel.

## Module boundaries

- `cli.py` handles Typer, authentication and executable selection. Existing imports of `TeleLog` from `telelog.cli` still work.
- `app.py` composes the Textual interface and owns the running session.
- `commands/router.py` decides whether input selects a list entry, operates on a reader, sends text or invokes a command. Handlers return false for unrecognized commands. Keep the original text for templates, paths and escaped colons.
- `settings.py` validates and persists changes. `settings_page.py` delivers local assets and renders sample messages. `frontend/src` contains the five React tabs.
- `transfers.py` manages temporary files, progress, stream fallback and cancellation for one session. The app supplies the worker and notification callbacks.
- `navigation.py` stores the selected post, reader return point and expansion state. `sync.py` handles history pagination and serializes read receipts for each chat.
- `ui/widgets.py` defines the terminal controls and CSS. `ui/presentation.py` formats lists, reader contents and feed labels without mutating source messages.
- `preferences.py` maps feed options to the existing configuration keys. The general preferences form excludes feed settings and aliases.
- `demo_data.py` creates fresh sample data for each instance of the client in `demo.py`.

## Verification

From the project root run `uv run ruff format --check`, `uv run ruff check` and `uv run pytest -q`. Follow the [browser development instructions](README.md#developing-the-settings-ui) to rebuild and test the frontend. Run `uv build --wheel` after rebuilding. Install the wheel into a fresh environment outside the repository to check that the packaged demo opens all five settings tabs.

## Terminal responsibilities after the second pass

- `directory.py` resolves chat and folder IDs, aliases, archived sources and unread counts for the terminal and the browser. It reads the current preferences after each settings change.
- `conversation.py` applies edits, deletions, reactions and history merges to local data. Reply targets are scoped to their chat.
- `commands/session.py` handles demo and diagnostic commands. `ui/dialogs.py` opens search, reaction, upload, edit and preview dialogs and restores the underlying view.
- `ui/chat_list.py` renders the folder and chat lists. `ui/timeline.py` renders the timeline and reader and restores the scroll position after a format change.
- `app.py` owns Textual lifecycle events, key actions and session coordination. Resolve the selected post once per attachment action so opening a file does not require repeated timeline construction.
