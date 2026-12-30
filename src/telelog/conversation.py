"""Local message mutations shared by Telegram updates and message dialogs."""

from dataclasses import dataclass, field, replace

from .model import Message


@dataclass
class ConversationStore:
    chats: dict[str, list[Message]]
    replies: dict[str, Message] = field(default_factory=dict)

    def merge(self, name, messages):
        indexed = {m.id: m for m in self.chats[name]}
        indexed.update({m.id: m for m in messages})
        self.chats[name] = sorted(indexed.values(), key=lambda m: m.id)

    def update_reactions(self, name, message_id, reactions, partial=False) -> bool:
        rows = self.chats.get(name, [])
        for i, msg in enumerate(rows):
            if msg.id != message_id:
                continue
            if partial:
                mine = {r.emoji for r in msg.reactions if r.mine}
                reactions = tuple(replace(r, mine=r.emoji in mine) for r in reactions)
            if msg.reactions == reactions:
                return False
            rows[i] = replace(msg, reactions=reactions)
            return True
        return False

    def edit(self, name, message_id, body):
        messages = self.chats[name]
        for index, msg in enumerate(messages):
            if msg.id != message_id:
                continue
            if body is None:
                messages.pop(index)
                updated = None
            else:
                updated = messages[index] = replace(msg, body=body)
            reply = self.replies.get(name)
            if reply and reply.id == message_id:
                if updated is None:
                    self.replies.pop(name)
                else:
                    self.replies[name] = updated
            return index, updated
        return None
