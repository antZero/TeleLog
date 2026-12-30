from dataclasses import replace
from types import SimpleNamespace

from telelog.directory import ChatDirectory
from telelog.feeds import Feed
from telelog.preferences import Preferences


def test_archived_sources_and_new_preferences_are_consistent():
    active, hidden = "1 · News", "2 · Archive"
    remote = SimpleNamespace(
        names={1: active, 2: hidden},
        folder_ids=[0, "archive"],
        archived={hidden},
        unread={active: 2, hidden: 7},
    )
    folders = [("All", [active]), ("Archive", [hidden])]
    prefs = Preferences(feeds={"live:saved:0": {"Watch": ["1", "2"]}})
    directory = ChatDirectory(
        remote, folders, [active, hidden], demo=False, preferences=lambda: prefs
    )
    feed = Feed(directory.folder_id(0), "Watch")
    assert directory.sources(feed) == [active]
    assert directory.list_rows(0, False)[1][0] == (feed, "Watch", 2)
    assert directory.feed_data(0)["feeds"] == {"Watch": ["1"]}
    assert directory.feed_data(1)["chats"] == {"2": "Archive"}
    prefs = replace(prefs, aliases={"1": "Local"}, language="en")
    assert directory.list_rows(0, False)[1][1] == (active, "Local", 2)
    assert directory.feed_data(0)["chats"] == {"1": "Local"}
