# TeleLog

> TeleLog — Just checking the logs.

TeleLog is an unofficial Telegram client for the terminal. Read channels and chat with friends in a Docker Compose-style log stream, switch to a minimal view, or display each message as JSON. You can change formats without leaving the chat.

## Try the offline demo

Run these commands from the project directory with [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer.

```bash
uv run telelog --demo
```

The demo uses fictional conversations. Messages and drafts disappear when you quit.

The default format is `docker`. Press **F2** or **F3** to cycle through `docker`, `minimal`, `json`, and `spring`. You can also choose a format at startup.

```bash
uv run telelog --demo --mode spring
```

## Connect your Telegram account

1. Get your own `api_id` and `api_hash` from [Telegram API development tools](https://my.telegram.org/apps).
2. Run `uv run telelog --live`.
3. Enter your API credentials, phone number in international format, Telegram login code, and two-step verification password if prompted. Hidden input fields show no characters as you type.
4. TeleLog opens **Saved Messages** first. Try sending a message to yourself, then type `:ls` and use `:use 1` to open the first numbered chat. Use `:use saved` to return.

**In live mode, pressing Enter in a chat sends your message to Telegram.** Check the recipient in the top bar before sending.

## Keyboard and commands

| Key or command | Action |
| --- | --- |
| F1 | Open the chat list, then toggle between chats and folders |
| ↑ / ↓ or PgUp / PgDn in a list | Move by one item or one page |
| Type in a list | Filter names as you type, ignoring case. Chat searches stay within the current folder |
| Enter in a list | Open the highlighted chat or folder |
| Esc | Close the list and return to your draft |
| F2 / F3 | Switch to the previous or next display format |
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

## Live mode limitations

TeleLog loads chats and folders at startup. Restart the client to see new chats or changes to folder membership. Unread counts are approximate. Opening a chat does not mark messages as read. Attachments without captions appear as placeholders.

## Credentials and sessions

After you sign in, TeleLog stores API credentials in plain text in `~/.local/share/telelog/api` with file permissions `0600`. To supply credentials without writing that file, set both `TELELOG_API_ID` and `TELELOG_API_HASH` before starting TeleLog.

The same directory contains `account.session`. **Keep this file private.** Anyone with a copy may be able to access your account. Quitting with `:q` keeps you signed in.

## Optional routing with Throne on Linux

To route TeleLog separately in TUN mode, close the client and run the following command from the project directory after creating the virtual environment or upgrading Python.

```bash
cp -L .venv/bin/python .venv/bin/telelog-python
```

Add `processName:telelog-python` to the **Proxy** section of your Throne routing profile and apply the profile. In live mode, TeleLog uses this interpreter copy when available. If the copy is missing, TeleLog uses the regular Python interpreter and the dedicated routing rule will not match.

## Project

[Roadmap (Russian)](ROADMAP.md) · [Development guidelines (Russian)](AGENTS.md) · [MIT license](LICENSE)
