# TeleLog

[![CI](https://github.com/antZero/TeleLog/actions/workflows/ci.yml/badge.svg)](https://github.com/antZero/TeleLog/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-0.1.0-blue)](docs/releases/v0.1.0.md)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

> TeleLog — Just checking the logs.

TeleLog is an unofficial Telegram client for the terminal. Read channels and chat with friends in a Docker Compose-style log stream, switch to a minimal view, or display each message as JSON. You can change formats without leaving the chat.

![TeleLog offline demo showing feeds, format switching and replies](docs/demo/telelog.gif)

## Run a standalone build

Choose the x86-64 archive for your system from [GitHub Releases](https://github.com/antZero/TeleLog/releases). Download its matching `.sha256` file into the same directory. The builds include Python and the settings UI.

**Linux** (Ubuntu 22.04 or newer recommended)

```sh
sha256sum -c telelog-0.1.0-linux-x86_64.tar.gz.sha256
mkdir -p telelog-app
tar -xzf telelog-0.1.0-linux-x86_64.tar.gz -C telelog-app
./telelog-app/telelog --demo
```

**Windows** (PowerShell in Windows Terminal)

```powershell
$zip = "telelog-0.1.0-windows-x86_64.zip"
if ((Get-FileHash $zip).Hash -ne ((Get-Content "$zip.sha256") -split ' ')[0]) { throw "Checksum mismatch" }
Expand-Archive $zip -DestinationPath telelog-app
.\telelog-app\telelog.exe --demo
```

Exit with `:q`. Replace `--demo` with `--live` to [sign in](#connect-your-telegram-account). In the examples below, replace `uv run telelog` with the path to your executable. See the [build guide](docs/releases/README.md) for local builds.

## Try the offline demo

Run these commands from the project directory with [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer.

```bash
uv run telelog --demo
```

Explore five folders, ten fictional chats and three ready-made feeds without a Telegram account. Messages, drafts and read receipts reset on exit. The demo saves its own preferences, aliases and feeds in `~/.config/telelog/demo.json`. It never sends messages to Telegram.

| Try this | What to look for |
| --- | --- |
| Open **All → Morning Brief** and press F7 | A compact feed with a long field report and a repeated announcement marked `(+1)`. Select it and press F9 to see both sources |
| `:use backend` | Scroll up through 115 messages or run `:find archive checkpoint` to search beyond the first page |
| ↑ then Ctrl+R | Reply to a selected message. Enter sends locally |
| F1 then F11 | Filter the list to unread chats and feeds |
| `:use coffee` then F10 | Browse a two-image album with the arrow keys |
| `:use screening` then Ctrl+O | Play a silent four-second clip in a local player. The previous message contains a low-volume audio test |
| `:use files` then `:download` | Open a sample text file in the system viewer |
| F12 | Change the demo theme, shortcuts, language and feeds |

Type `:demo next` to simulate one incoming message or `:demo auto` to receive one every eight seconds. Use `:demo stop` to pause and `:demo sync` to exercise the refresh after a simulated reconnect. For incoming messages, choose a chat other than Saved Messages or a feed with sources.

![Morning Brief in compact mode with a grouped post and a photo](docs/demo/feed.svg)

<details>
<summary>Chat list and reproducible screenshots</summary>

![TeleLog in Docker mode with an unread divider and a reply draft](docs/demo/chat.svg)

![Demo chats and feed with unread counts](docs/demo/chats.svg)

Run `uv run python scripts/demo_screenshots.py` to regenerate these SVGs in `docs/demo/`. The script runs the terminal UI with fixed sample data and English defaults. It does not capture your desktop or use your account. To regenerate the GIF, run `uv run --with playwright playwright install chromium` followed by `uv run --with playwright python scripts/demo_gif.py`.

</details>

The default format is `docker`. Press **F2** or **F3** to cycle through `docker`, `minimal`, `json`, `spring`, `k8s`, `nginx`, `sql`, `yaml`, and `template`. Switching formats keeps your draft and reading position. Use `:mode nginx` in a chat, preview formats in **F12 → Appearance**, or choose one at startup.

The `k8s` format prefixes messages with a pod and container name. The `nginx` format resembles an error log with the post ID as the request number. The `sql` format displays INSERT statements for readability only. TeleLog never executes them.

```bash
uv run telelog --demo --mode spring
```

### YAML and custom templates

Use `:mode yaml` or start with `--mode yaml` to display a YAML sequence. Each post includes `time`, `chat`, `sender`, `message` and an optional `reply_to`. Quoted strings preserve line breaks and values such as “true”. YAML and JSON always display full posts.

Select **F12 → Appearance → Message format → template** for a multi-line editor and a live preview. Save to apply. To save and activate a single-line template from the terminal, enter for example

```text
:template [{clock}] {chat} | {sender}{reply}: {message}
```

Use `:template` to inspect the current template, `:template reset` to restore the default and `:mode template` to return to your saved layout. Demo and live settings each store one template.

| Field | Value |
| --- | --- |
| `{time}` / `{clock}` | ISO timestamp / HH:MM:SS |
| `{chat}` / `{sender}` | Displayed chat or feed source / sender |
| `{id}` / `{reply_to}` | Message ID / original message ID if replying |
| `{reply}` | A reply marker with the original ID, otherwise empty |
| `{message}` | Message body including attachment labels |

Include `{message}` exactly once. Templates accept up to 512 characters. Use `{{` and `}}` for literal braces. Fields are substituted once, with no code execution or markup interpretation.

## Hiding the terminal

Press **Ctrl+L** to hide the entire TeleLog terminal, including open dialogs. Press it again to return to the same screen. You can also type `:hide`. Reassign the shortcut under **F12 → Keyboard**. If it is unbound, Esc restores a hidden screen.

Configure automatic hiding under **F12 → General** or use the following commands.

| Command | Effect |
| --- | --- |
| `:set hide off` | Disable automatic hiding (default). Manual hiding still blanks the terminal. |
| `:set hide blank` | Clear the terminal when it loses focus. |
| `:set hide logs` | Show simulated service logs that update every two seconds. These contain no chat or diagnostic data. |
| `:set hide_delay 3` | Wait three seconds before hiding. Accepts whole seconds from 0 (immediate, default) to 60. |

Returning focus cancels a pending timer or restores an automatically hidden screen. A manual cover stays in place until you toggle it again. While hidden, TeleLog ignores ordinary keyboard, paste and mouse input and skips new read acknowledgments.

Automatic hiding requires a terminal that forwards focus events. Test it with `--demo` in your terminal or multiplexer. This is a visual cover only. It does not lock the session, erase scrollback, or hide separate browser or media player windows.

## Two-pane layout

Press **Ctrl+B**, use `:set split on` or enable **F12 → Appearance → Two panes**. The default is a single pane. TeleLog remembers the choice and temporarily hides the sidebar below 90 columns.

- **F1** or **←** with an empty input moves focus to the chat list. Press again to browse folders. The current conversation stays on the right.
- Type to filter the list, use **↑/↓** or the mouse wheel to move, and press **Enter** or click a row to open it. The dot marks the open chat and the arrow marks the list selection.
- **Esc** returns to the open conversation and restores its draft. Use **Ctrl+B** or `:set split off` to hide the sidebar. Reassign the toggle under **F12 → Keyboard** or with `:bind split ctrl+y`.

## Connect your Telegram account

1. Get your own `api_id` and `api_hash` from [Telegram API development tools](https://my.telegram.org/apps).
2. Run `uv run telelog --live`.
3. Enter your API credentials, phone number in international format, Telegram login code, and two-step verification password if prompted. Hidden input fields show no characters as you type.
4. Choose a folder with the arrow keys and press Enter. Select a chat and press Enter again. To try sending a message to yourself, type `:use saved`.

## Choose a startup screen

Both modes open the folder list by default. TeleLog waits until you open a chat before requesting its message history. Before you open your first chat, Esc returns to the folder list.

| In-app command | Screen on future launches of this mode |
| --- | --- |
| `:start folders` | Folder list (default) |
| `:start chats` | All chats |
| `:start saved` | Saved Messages |

The live setting is stored in `~/.config/telelog/config.json`. Override it for one launch with `uv run telelog --live --start chats`. Demo startup preferences are stored separately in `demo.json`.

**In live mode, pressing Enter in a chat sends your message to Telegram.** Check the recipient in the top bar before sending.

## Keyboard and commands

| Key or command | Action |
| --- | --- |
| F1 or ← (when the input is empty) | Open the chat list, then toggle between chats and folders |
| ↑ / ↓ or PgUp / PgDn in a list | Move by one item or one page |
| Type in a list | Filter names as you type, ignoring case. Chat searches stay within the current folder |
| Enter in a list | Open the highlighted chat or folder |
| Esc | Close the list and return to your draft |
| F2 / F3 | Switch to the previous or next display format |
| Shift+F4 | Open the previous chat in the current folder |
| F4 | Open the next chat in the current folder |
| F5 / F6 | Switch to the previous or next folder |
| `:folders` | List folders |
| `:folder 1` | Open the first custom folder |
| `:folder 0` | Show all chats, including archived chats |
| `:ls` | List chats in the current folder |
| `:use 1` / `:use alex` | Open a numbered live chat or the demo chat named alex |
| `:back` | Return to the current conversation |
| PgUp / PgDn | Scroll through message history |
| `:more` | Load up to 50 older messages in live mode |
| `:mode json` | Switch to JSON output |
| Enter | Send a message or run a command |
| `::example` | Send a message starting with a literal colon |
| `:help` / `:q` | Show help or quit |

## Replies

Select a post with the arrow keys or open it in the F9 reader. Press **Ctrl+R** or enter `:reply`. The line above the input shows the sender and a preview. Type your reply and press **Enter** to send. Press **Esc** or use `:cancel` to clear the reply target. Esc keeps the text in the input.

Each chat keeps its own draft and reply target for the current session. Moving the selection or receiving a new message does not change the target. If sending fails, the reply stays ready to retry. Replies show a ↩ marker with the original message ID, or a `reply_to` field in JSON mode.

To send a text reply from a feed, use `:source` to open the original chat. Telegram chat permissions still apply. Reassign the shortcut under **F12 → Keyboard** or with `:bind reply ctrl+y`.

## Editing and deleting messages

Select one of your outgoing messages with the arrow keys or open it in the F9 reader. In a feed, use `:source` to open the original chat first. Albums are excluded.

- **Ctrl+G** or `:edit` opens a separate editor. **Enter** adds a line. **Ctrl+S** saves the text as plain text, removing any original formatting. An unsuccessful save keeps your edit available for retry.
- **Ctrl+D** or `:delete` shows the chat, message ID and content. **Ctrl+Y** confirms permanent deletion for everyone. Enter does not confirm deletion.
- **Esc** cancels either dialog. Your chat draft stays in place. Deleting a message also clears any pending reply to it.

Telegram permissions and time limits apply. Try both actions locally with `uv run telelog --demo --start saved`. Reassign the opening shortcuts under **F12 → Keyboard**.

## Reactions

Select a post or open it in the F9 reader. Press **Ctrl+E** or enter `:react`. The picker shows the target chat and a short excerpt. Choose an emoji with the arrows and press **Enter** to set it. **Delete** removes your reaction and **Esc** cancels. Reassign the shortcut in **F12 → Keyboard**.

Use `:react 🔥` to send immediately or `:react clear` to remove your reaction. The picker offers twelve standard emoji. Telegram may restrict the available reactions in a chat. TeleLog supports a single standard reaction per user and leaves existing multiple or custom selections intact.

Counts appear below posts, with ✓ beside your own reaction. JSON and YAML include a `reactions` field when available. In a feed the reaction goes to the displayed source only. For an album it goes to the first message. Demo reactions stay local and reset on exit.

## Search and unread chats

Press **Ctrl+F** in a chat or feed, type a query and press **Enter**. You can also use `:find release notes`. Live mode searches Telegram history beyond the loaded messages. A feed searches each source and merges matches from newest to oldest. Demo mode searches all local messages, including older history.

- **F3** moves to an older match. **Shift+F3** returns to a newer one.
- **PgUp / PgDn** scroll through the original chat around the match (up to 10 messages on either side). Literal matches are highlighted without regard to case.
- **Esc** cancels search and returns to the previous position and draft. Searching does not send read receipts.

Press **F11** in a chat list to show only chats and feeds with unread messages. The filter works alongside name search and persists across launches. Toggle it in **F12 → General → Unread only** or with `:set unread_only on` and `:set unread_only off`. If your terminal captures F11, use `:bind unread ctrl+u`. The search shortcut can be changed with `:bind find ctrl+y`.

## Custom feeds

Select a folder with the arrow keys or open it, press **F12**, and choose **Ленты**. Enter a name, check the source chats and save the feed. The tab requests eligible chat names, IDs and folder memberships when opened. To edit another folder, switch folders in TeleLog and reload the tab. Feed definitions stay in your local configuration.

In **F12 → Feeds**, browse sources as a single list or by folder. Search and switch views without losing selections. A chat in multiple folders counts once. The selected folder determines where the feed appears.

Archived Telegram chats appear only in **Archive** (`:archive`) and are excluded from ordinary feeds. Restart TeleLog after archiving or restoring chats in Telegram.

In the folder list, ≡ indicates the number of feeds. Feeds appear above regular chats with a ≡ marker. Open one with Enter. Posts from the selected chats share a chronological timeline with live updates, history loading, compact view, the reader and attachments. The unread total comes from the source chats. By default, reading a feed leaves those counts alone. To opt in for one feed, select it under **F12 → Ленты**, enable **Отмечать открытые посты прочитанными** and save. Selecting a post with ↑ / ↓, jumping to the latest post, opening a post in the reader (including moving between posts there) or expanding a compact post marks that post and all earlier messages in its source chat as read in Telegram. Scrolling and receiving new posts do not send receipts. Sending messages from a feed is disabled.

| Command | Action |
|---|---|
| `:feed new Morning News` | Create an empty feed in the current folder |
| `:feed add Morning News` | Add the currently open chat |
| `:feed remove Morning News` | Remove the currently open chat |
| `:feed list` | Show the folder with its feeds at the top |
| `:feed open Morning News` | Open a feed by name |
| `:feed dedup on` / `:feed dedup off` | Group repeated posts in the open feed or show every copy |
| `:source 2` | Open the second source listed in the reader |
| `:source` | Jump to the selected post in its original chat. Normal read receipts apply there |
| `:feed read on` / `:feed read off` | Enable or disable read receipts for the open feed |
| `:feed delete Morning News` | Delete the local feed and keep the original chats |

### Group repeated posts

Enable **F12 → Feeds → Group duplicate posts** for an individual feed. This is off by default. TeleLog compares loaded text posts from different chats within 24 hours of the first publication. The text must match exactly after collapsing whitespace and contain at least 80 characters. Replies stay separate.

Enable **Group duplicates with attachments** independently in the same tab or use `:feed media on` / `:feed media off`. This option defaults to off. The same caption length and time limits apply. All photos and videos must have matching Telegram media IDs in the same order. Reuploads with new IDs, unknown IDs and other file types stay separate. TeleLog does not download files for comparison.

The first publication stays in the timeline. A label like `News (+2)` means two other chats posted the same text. Press **F9** to see the numbered sources, then use `:source 2` to open a particular copy. Unread totals and search results still cover all originals. If feed read receipts are enabled, opening a group marks messages only in the first source.

## Interface language

Use `:lang en` for English or `:lang ru` for Russian (default). You can also open **F12 → Основные → Язык интерфейса** or **F12 → General → Interface language** and save. Changes apply immediately and persist across sessions. Refresh any other open settings tabs to see the new language. Commands, keyboard bindings, messages, and user-defined names stay unchanged.

To add a translation, copy `src/telelog/locales/en.json` to a new language file such as `de.json`. Translate the values, keeping the keys, placeholders, spacing and command syntax intact. Register the code and native name in `LANGUAGES` in `src/telelog/i18n.py`. Run `uv run pytest -q tests/test_i18n.py` to check keys and placeholders.

## Browser settings

Press **F12** or enter `:settings` to open the local settings page in your default browser. Use the General, Appearance and Keyboard tabs to change startup, unread sorting, themes, formats, compact view, interface elements and key bindings. The preview uses sample messages. Chat aliases remain available through `:alias` and `:unalias` in the terminal.

Save to apply changes immediately. The startup screen applies on the next launch of the current mode. If settings changed in the terminal while the page was open, reload the settings before editing again. Existing `theme` and `start` files are imported into `config.json` on the next save.

The page runs on 127.0.0.1 with a random port and session token. Keep the link private. The server stops when TeleLog exits or after 30 minutes without a settings request. Open `:settings` again to reconnect. To reassign F12, use a command such as `:bind settings ctrl+n`.

## Custom keyboard shortcuts

Run `:keys` to see the current assignments. Changes take effect immediately and are saved under `shortcuts` in `~/.config/telelog/config.json`.

| Command | Effect |
| --- | --- |
| `:bind next_chat ctrl+n,f11` | Replace F4 with two alternatives, Ctrl+N and F11 |
| `:bind prev_chat ctrl+b` | Replace Shift+F4 with Ctrl+B |
| `:bind reader ctrl+y` | Open or close the single-post reader with Ctrl+Y |
| `:unbind compact` | Remove the shortcut for compact view. The command `:compact` still works |
| `:resetkeys` | Restore all default shortcuts without changing other settings |

Actions include `browse`, `back`, `up`, `down`, `page_up`, `page_down`, `prev_mode`, `next_mode`, `prev_chat`, `next_chat`, `prev_folder`, `next_folder`, `compact`, `expand` `reader`, `preview` and `open`.

Use F1–F24, arrows, PageUp, PageDown, Home, End or Escape. Combine keys with `ctrl+`, `shift+` or `alt+`. Letters and digits require Ctrl or Alt. Enter stays reserved for input and selection. Left and Right move the cursor when the input contains text. Custom combinations may override text editing shortcuts. Some terminals intercept combinations or send identical codes for different keys.

Unbind an occupied key before reassigning it. Separate alternate keys with commas and no spaces. To edit the file directly, close TeleLog and add a field such as `"shortcuts": {"next_chat": "ctrl+n,f11", "prev_chat": "ctrl+b"}`. An empty string disables an action's shortcuts.

## Display preferences

Use these commands in TeleLog. Replace `on` with `off` or vice versa to reverse a setting.

| Command | Effect |
| --- | --- |
| `:set brand on` | Restore the TeleLog and LIVE labels in the header |
| `:set hints off` | Hide the keyboard shortcut row. Use `:help` to see commands |
| `:set prompt off` | Replace the default ❯ with a descriptive placeholder |
| `:set unread_first on` | Show unread chats first in every folder. Order within each group and chat numbers stay unchanged. Use `:set unread_first off` to restore the default order. F4 still follows the original folder order. |
| `:set remember off` | Start with the default format and full posts instead of restoring your last view |
| `:alias backend` | Give the open chat a local display name. Search for the alias in the chat list |
| `:unalias` | Restore the original name of the open chat |

TeleLog saves these settings in `~/.config/telelog/config.json`. By default, changes made with F2, F3, F7, `:mode` and `:compact` persist across launches. The `--mode` flag overrides the saved format for one launch. Live aliases follow Telegram peer IDs across changes in chat order. They do not change message text or the names of individual group participants.

## Color themes

In **F12 → Оформление**, select a theme and use its color swatches to preview a selected post and list row. Save to apply. Each theme has its own overrides. The palette reset button affects only the selected theme.

In the terminal, use `:color post #34495E` to change the selected post background in the active theme. Other keys are `selection` (list selection), `accent`, `sender`, `info` and `muted` (timestamps). Use `:color reset` to restore the active palette.

Type `:theme` to see the active theme. Change it from any chat or list.

| Command | Appearance |
| --- | --- |
| `:theme terminal` | Black background, muted accents and gray controls (default) |
| `:theme mono` | Grayscale text and selection on black |
| `:theme classic` | Original dark blue interface with bright accents |

TeleLog remembers your choice in `~/.config/telelog/config.json`. For a one-time override, run `uv run telelog --live --theme mono`. Themes work independently of message formats and compact reading.

## Sending files and photos

Open the destination chat and press **Ctrl+T**. Enter a local path, then press **Enter** to review the file. You can also start with a path, including spaces.

```text
:file ~/Documents/Release notes.pdf
:photo ~/Pictures/sunset.jpg
```

- **Ctrl+T** inside the dialog switches between a file and a photo. JPEG and PNG can be sent as photos. Choose file mode to keep the original bytes.
- Check the recipient, path and size. Add an optional caption and press **Ctrl+S** to send one attachment. **Esc** cancels before upload. Enter alone never sends.
- To reply with a file, press **Ctrl+R** on the original message first. The caption is separate from your draft. In a feed, open the source chat with `:source` first.
- Demo mode copies attachments into temporary local storage until exit. Nothing is sent to Telegram. Reassign the opening shortcut under **F12 → Keyboard**.

## Photos and attachments

Use **Ctrl+↑ / Ctrl+↓** to scroll one line at a time without collapsing the selected post. When new messages arrive while you are reading older posts, click the notification or press **Ctrl+End** to jump to the latest post.

Drag over message text and press **Ctrl+C** to copy. Local Linux sessions can use `wl-copy` or `xclip`. Otherwise clipboard access depends on terminal support for OSC 52.

Hide reaction counts in the timeline with **F12 → Appearance** or `:set show_reactions off`. Restore them with `:set show_reactions on`.

Select a post with ↑ or ↓. The feed shows short labels such as `[IMG]`, `[IMG×3]`, `[VIDEO]` and `[FILE]` alongside captions. TeleLog groups album items into a single post.

| Key | Action |
| --- | --- |
| F10 or `:preview` | Open the gallery. Photos use colored Unicode half blocks |
| Enter in the gallery | Download the original photo and view it in a separate TeleLog window. Use ← / → for album items and Esc to return to the terminal. Requires Tk and a graphical desktop |
| ← / → | Browse album items |
| Ctrl+O or `:open` | Stream a video or open the original attachment. Photo albums open with ← / → navigation. Mixed albums open the first item |
| Esc | Return to the previous view |

Try the offline gallery with `uv run telelog --demo`, then type `:use coffee` and press F10. If your terminal intercepts F10, use `:preview` or rebind `preview` and `open`.

Use `:download cancel` to stop the current external attachment request. File downloads time out after 60 seconds without new bytes. Retry with Ctrl+O. The log records the first bytes received and the byte count on timeout.

Photo previews request a smaller Telegram image when available. Some previews require downloading the full image. When opening an original, the transfer status shows downloaded megabytes and a percentage when the total is known. For full downloads, the external app starts after the download finishes. Downloads are cached in a private temporary directory until normal exit. External opening uses xdg-open on Linux, the default file association on Windows or open on macOS for supported images, audio, video, PDF and plain text. Only open files you trust.

## Video streaming

Select a video and press **Ctrl+O** or type `:open`. TeleLog tries mpv, VLC, Celluloid or gst-play-1.0 on Linux. If a player is unavailable, TeleLog downloads the video before opening it. Type `:download` in the feed to force a full temporary download and open it with the default desktop app.

The player reads from a temporary HTTP address on 127.0.0.1. TeleLog requests Telegram data in 128 KiB blocks and supports HTTP byte ranges for seeking. Playback may buffer on slow connections. If no video data reaches the player within 20 seconds of launch, the stream closes. The gst-play fallback uses a basic video window without interactive keyboard controls. Closing the player stops its requests. The address stays valid until another stream starts or you quit TeleLog. Keep the client running during playback.

## Diagnostics

Open **Settings → Diagnostics** (F12) to enable or disable logging, set the minimum level, adjust the file size (1–100 MiB) and keep 1–10 backups. Changes apply as soon as you save. The defaults are INFO, 1 MiB and two backups.

| Command | Action |
| --- | --- |
| `:logs` | Show the latest 200 events in this session. Press Esc to return. |
| `:logs error` | Show errors only. You can also filter by minimum level with `:logs warning`, `:logs info` or `:logs debug`. |
| `:debug on` | Enable logging and save DEBUG as the minimum level. |
| `:debug off` | Save INFO as the minimum level. |
| `:logs clear` | Immediately delete the current mode's log and backups and clear the in-memory history. |

For a slow action, enable DEBUG **before** reproducing it. Look for `elapsed_ms` on navigation, history, search, feed and download events. DEBUG records action names without the typed text or command arguments. Stack traces contain filenames, line numbers and function names without exception messages or local variables.

After Ctrl+O, look for the player launch, byte range requests, first bytes sent, fallback downloads and the player exit code. Sending bytes does not confirm that a frame appeared. TeleLog records recognized player errors by category and omits raw player output, media URLs and message text.

To follow the persistent log in another terminal, run `tail -f ~/.local/state/telelog/telelog.log`. Demo mode uses a separate `demo.log` in the same directory. If the file is unavailable, the in-app log still works.

## Single-post reader

Press **F9** in either view or **Enter** with an empty input in full view to read the selected post by itself. Use **↑** and **↓** to move between loaded posts and **PgUp** and **PgDn** to scroll through a long post. Press **Esc** or **←** (with empty input) to return to the original selection and scroll position. Incoming messages do not interrupt reading. Enter with text in the input still sends the message.

## Compact reading

Press **F7** or type `:compact` in a chat to limit each post to three terminal lines. An ellipsis marks a truncated post. The newest post is selected initially.

Use **↑** and **↓** to select a post. Press **F8** or **Enter** with an empty input to expand or collapse it in place. Moving to another post collapses the previous one. Press **F7** again to return to the full view. JSON always shows the complete message.

## Reading and scrolling

**Opening a live chat marks messages as read in Telegram through the newest loaded message.** This can clear more unread messages than the 50 shown on the first page. Browsing folders or the chat list does not mark messages as read.

An unread divider shows where new messages began when you opened the chat. JSON output omits the divider. While you read older posts, incoming messages stay unread until you return to the bottom. TeleLog listens for reads on other devices and refreshes counters after a reconnect.

Scroll up with the mouse wheel or PgUp to load older messages in batches of 50. Use ↑ and ↓ to jump between posts in both full and compact views. Press ↓ again on the last post to return to the bottom. TeleLog keeps your place when it inserts older posts. Use `:more` to request a page manually.

## Live mode limitations

TeleLog loads chats and folders at startup. Restart the client to see new chats or changes to folder membership. Unsupported attachments appear as placeholders. Album counts reflect the items currently loaded.

## Credentials and sessions

After you sign in, TeleLog stores API credentials in plain text in `~/.local/share/telelog/api` with file permissions `0600` on Unix. Windows uses your profile directory permissions. To supply credentials without writing that file, set both `TELELOG_API_ID` and `TELELOG_API_HASH` before starting TeleLog.

The same directory contains `account.session`. **Keep this file private.** Anyone with a copy may be able to access your account. Quitting with `:q` keeps you signed in.

## Optional routing with Throne on Linux

To route TeleLog separately in TUN mode, close the client and run the following command from the project directory after creating the virtual environment or upgrading Python.

```bash
cp -L .venv/bin/python .venv/bin/telelog-python
```

Add `processName:telelog-python` to the **Proxy** section of your Throne routing profile and apply the profile. In live mode, TeleLog uses this interpreter copy when available. If the copy is missing, TeleLog uses the regular Python interpreter and the dedicated routing rule will not match.

## Project

[Roadmap (Russian)](ROADMAP.md) · [Development guidelines (Russian)](AGENTS.md) · [MIT license](LICENSE)

## Developing the settings UI

The wheel ships the local React bundle, styles and dependency notices. Running TeleLog requires neither Node.js nor an external web server. The preview uses the same Python renderer as the terminal and sends only sample formatting options to the loopback server.

To change the UI, use Node.js 24, npm and uv. From the repository root run

```sh
cd frontend
npm ci
npm run build
npm test
npx playwright install chromium
npm run e2e
```

The browser tests launch an isolated demo with a temporary home directory. Set `CHROMIUM_PATH` to use an existing Chromium executable. Commit the generated files under `src/telelog/static/` alongside the TypeScript changes. Restart TeleLog after rebuilding because each process keeps a matching copy of the assets and translations in memory.
