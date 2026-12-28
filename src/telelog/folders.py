from datetime import UTC, datetime

from telethon import types, utils


def category(dialog):
    if dialog.is_group:
        return "groups"
    if dialog.is_channel:
        return "broadcasts"
    if getattr(dialog.entity, "bot", False):
        return "bots"
    return (
        "contacts"
        if getattr(dialog.entity, "contact", False)
        or getattr(dialog.entity, "is_self", False)
        else "non_contacts"
    )


def automatic(rule, d):
    if not getattr(rule, category(d), False):
        return False
    if rule.exclude_archived and d.archived:
        return False
    if rule.exclude_read and not (d.unread_count or d.dialog.unread_mark):
        return False
    until = d.dialog.notify_settings.mute_until
    return not (
        rule.exclude_muted
        and until
        and until > datetime.now(UTC)
        and not d.dialog.unread_mentions_count
    )


def build_folders(filters, dialogs, names, self_id):
    archived = {
        d.id for d in dialogs if d.id != self_id and getattr(d, "archived", False)
    }
    folders = [("Все", [name for key, name in names.items() if key not in archived])]
    for rule in filters:
        if isinstance(rule, types.DialogFilterDefault):
            continue

        def ids(peers):
            return [
                self_id if isinstance(p, types.InputPeerSelf) else utils.get_peer_id(p)
                for p in peers
            ]

        pinned = ids(rule.pinned_peers)
        include = set(ids(rule.include_peers))
        exclude = set(ids(getattr(rule, "exclude_peers", [])))
        members = dict.fromkeys(pinned)
        for d in dialogs:
            if d.id in include or automatic(rule, d):
                members[d.id] = None
        if self_id in include:
            members[self_id] = None
        title = getattr(rule.title, "text", rule.title)
        folders.append(
            (
                " ".join(title.split()),
                [
                    names[i]
                    for i in members
                    if i in names and i not in exclude and i not in archived
                ],
            )
        )
    if archived:
        folders.append(
            ("Архив", [name for key, name in names.items() if key in archived])
        )
    return folders
