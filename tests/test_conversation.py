from datetime import datetime
from unittest.mock import Mock

from telelog.app import TeleLog
from telelog.conversation import ConversationStore
from telelog.feeds import Feed
from telelog.model import Attachment, Message


def test_media_open_resolves_feed_and_source_once(monkeypatch):
    app = TeleLog()
    app.current = Feed("demo:0", "news")
    item = Attachment(6, "VIDEO", ".mp4")
    post = Message(
        datetime.now(), "user", "first", id=6, attachments=(item,), source="alex"
    )
    rows = Mock(return_value=[post])
    launch = Mock()
    monkeypatch.setattr(app, "posts", rows)
    monkeypatch.setattr(app.transfers, "open", launch)
    app.action_external()
    launch.assert_called_once_with("alex", item, stream=True)
    rows.assert_called_once()
    app.position.post = post
    app.action_external()
    rows.assert_called_once()


def test_reply_targets_are_scoped_to_conversations():
    msg = Message(datetime.now(), "me", "before", id=1)
    store = ConversationStore({"a": [msg], "b": [msg]}, replies={"a": msg, "b": msg})
    store.edit("a", 1, "after")
    assert store.replies["a"].body == "after"
    store.edit("a", 1, None)
    assert store.replies == {"b": msg}
    assert store.chats == {"a": [], "b": [msg]}
