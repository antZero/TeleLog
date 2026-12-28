import asyncio
from datetime import datetime

from textual.widgets import Input

from telelog.cli import History, TeleLog
from telelog.history import Messages
from telelog.model import Message
from telelog.modes import Mode, render


def test_log_formats():
    post = Message(
        datetime(2026, 12, 28, 10, 12, 5),
        "O'Neil",
        "[red]don't\nstop",
        id=42,
        reply_to=7,
    )
    for mode, prefix in [
        (Mode.k8s, "[pod/api-0/app] 2026-12-28T10:12:05 INFO "),
        (Mode.nginx, "2026/12/28 10:12:05 [info] 1#1: *42 api "),
    ]:
        assert render(post, "api", mode).plain == prefix + "O'Neil ↩ #7: " + post.body
    sql = render(post, "a'b", Mode.sql).plain
    assert sql.startswith("INSERT INTO logs ")
    assert sql.endswith("'a''b', 'O''Neil', 7, '[red]don''t\nstop');")


def test_format_scroll_anchor():
    async def run():
        app = TeleLog(Mode.spring)
        app.chats["backend"] = [
            Message(datetime.now(), "max", f"post {i} " + "long " * 12, id=i)
            for i in range(40)
        ]
        async with app.run_test(size=(60, 15)) as pilot:
            field = app.query_one(Input)
            field.value = "unsent"
            history = app.query_one(History)
            posts = app.query_one(Messages)
            history.scroll_to(y=posts.offsets[12], animate=False)
            await pilot.pause()
            for mode in (
                Mode.k8s,
                Mode.nginx,
                Mode.sql,
                Mode.yaml,
                Mode.template,
                Mode.docker,
            ):
                await pilot.press("f3")
                assert app.style_mode == mode
                assert history.scroll_y == posts.offsets[12]
                assert field.value == "unsent"
            await pilot.press("up")
            selected = app.post
            await pilot.press("f2", "f7")
            assert app.post == selected and selected is not None
            assert field.value == "unsent"

    asyncio.run(run())


def test_yaml_quotes_and_replies():
    msg = Message(
        datetime(2026, 12, 28, 8, 0),
        "true",
        '[red] "yes"\n- key: #1\u2028next',
        reply_to=5,
    )
    assert render(msg, "001", Mode.yaml).plain == (
        '- time: "2026-12-28T08:00:00"\n'
        '  chat: "001"\n'
        '  sender: "true"\n'
        r'  message: "[red] \"yes\"\n- key: #1\u2028next"' + "\n"
        "  reply_to: 5"
    )


def test_template_fields():
    import pytest

    from telelog.preferences import Preferences

    msg = Message(datetime(2026, 12, 28, 8, 0), "[bold]", "{chat}", id=8, reply_to=5)
    pattern = "{{{clock}}} {id} {sender}{reply}\n{message}"
    assert (
        render(msg, "api", Mode.template, template=pattern).plain
        == "{08:00:00} 8 [bold] ↩ #5\n{chat}"
    )
    for bad in (
        "{sender}",
        "{message}{message}",
        "{message.__class__}",
        "{message}{bad}",
        "{message}{",
        "a" * 512 + "{message}",
    ):
        with pytest.raises(ValueError):
            Preferences.from_dict({"template": bad})


def test_template_commands():
    from telelog.modes import DEFAULT_TEMPLATE
    from telelog.preferences import Preferences

    async def run():
        app = TeleLog()
        async with app.run_test() as pilot:
            field = app.query_one(Input)
            history = app.query_one(Messages)

            async def submit(value):
                field.value = value
                await pilot.press("enter")

            await submit(":template ONE {message}")
            assert history.content.plain.startswith("ONE ")
            await submit(":template TWO {message}")
            assert history.content.plain.startswith("TWO ")
            await submit(":template {unknown}")
            assert field.value == ":template {unknown}"
            assert Preferences.load().template == "TWO {message}"
            await submit(":template reset")
            assert Preferences.load().template == DEFAULT_TEMPLATE
            await submit(":mode yaml")
            await pilot.press("f7")
            assert not app.compact_view and history.content.plain.startswith("- time:")

    asyncio.run(run())
