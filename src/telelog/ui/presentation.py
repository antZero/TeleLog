"""Render terminal labels without changing source messages or selection."""

from dataclasses import replace

from rich.text import Text

from ..feeds import Feed


def render_list(
    rows, *, overview, selection, numbers, palette, width, feed_count, heading, empty
):
    lines = Text.assemble(Text(heading, style="dim"))
    for index, (key, label, count) in enumerate(rows):
        selected = index == selection
        number = "≡" if isinstance(key, Feed) else key if overview else numbers[key]
        line = Text(f"{'›' if selected else ' '} {number:>3}  ", palette.accent)
        line.append(f"{count:>7}   ", palette.sender)
        line.append(label, "bold" if count else "default")
        if overview:
            count_feeds = feed_count(key)
            if count_feeds:
                line.append(f"   ≡ {count_feeds}", palette.accent)
        line.truncate(max(1, width - 5), overflow="ellipsis")
        if selected:
            line.stylize(f"bold on {palette.selection}")
        lines.append(line)
        lines.append("\n")
    if not rows:
        lines.append(empty, "dim")
    return lines


def display_posts(rows, title, source_label, *, alias, peer, chat, show_reactions):
    posts = []
    for message in rows:
        if (
            alias
            and not message.mine
            and (
                str(message.sender_id) == peer
                or message.sender == chat.partition(" · ")[2]
            )
        ):
            message = replace(message, sender=alias)
        source = title
        if message.source:
            label = source_label(message.source)
            source = label + (f" (+{len(message.copies)})" if message.copies else "")
            sender = (
                source if message.sender == label else f"{source} · {message.sender}"
            )
            message = replace(message, sender=sender)
        if message.reactions and not show_reactions:
            message = replace(message, reactions=())
        posts.append((message, source))
    return posts


def render_reader(post, source_label, palette):
    body = Text(post.display_body())
    if post.reactions:
        body.append("\n" + post.reaction_summary(), palette.accent)
    if post.copies:
        sources = "   ".join(
            f"{i} · {source_label(item.source)}"
            for i, item in enumerate((post, *post.copies), 1)
        )
        body = Text(f":source N   {sources}\n\n", palette.accent) + body
    return body
