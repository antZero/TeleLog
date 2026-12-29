from dataclasses import replace
from datetime import datetime

from telelog.model import Message
from telelog.navigation import ReadingPosition


def test_reader_returns_to_original_when_new_posts_arrive():
    rows = [Message(datetime.now(), "alex", "message", id=i) for i in range(3)]
    position = ReadingPosition()
    position.open_reader(rows, 17)
    assert position.step_reader(rows, -1)
    assert position.reading == rows[1]
    rows.append(replace(rows[-1], id=4))
    assert position.close_reader(rows) == 17
    assert position.post == rows[2] and position.reading is None
    position.toggle(rows[-1])
    assert position.expanded
    assert position.move(rows, 2, 1, True) == 3
    assert not position.expanded and position.post is None


def test_reader_and_return_position_follow_regrouped_copies():
    copy = Message(datetime.now(), "alex", "news", id=1, source="A")
    position = ReadingPosition(post=copy)
    position.open_reader([copy], 9)
    original = replace(copy, source="B", copies=(copy,))
    position.regroup([original])
    assert position.post == position.origin == position.reading == original
    position.reset()
    assert position == ReadingPosition()
