# TeleLog refactoring

Work on `refactor/architecture`. Preserve commands, configuration, localized labels, drafts and navigation. Keep the demo offline. Each stage should remain usable from an installed wheel.

1. Build the five settings tabs in React and TypeScript. Keep the loopback API and session token. Ship local production assets so Python users do not need Node.
2. Verify the browser against an isolated demo using Playwright. Check feed editing, stale saves, translations, diagnostics and preview. Remove the old form only after verification.
3. Characterize command routing, including escaped colons and input in lists and the reader. Extract message submission and command handling incrementally.
4. Separate attachment transfer and cancellation from Textual notifications.
5. Consolidate navigation, history, read receipts and feed settings in small steps. Preserve scroll position, selection and drafts.
6. Separate demo fixtures, review package boundaries and update developer documentation.

Run Ruff and pytest for Python changes. For browser changes run type checking, unit and browser tests, rebuild assets and inspect the wheel.
