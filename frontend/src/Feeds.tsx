import { useState } from "react";
import { t, type FeedData } from "./api";
import { selectFeed, type Draft } from "./feeds";
import { Field } from "./Fields";
export function Feeds({
  data,
  draft,
  change,
  remove,
}: {
  data: FeedData;
  draft: Draft;
  change: (draft: Draft) => void;
  remove: () => void;
}) {
  const [query, search] = useState("");
  const [view, setView] = useState("all");
  const term = query.trim().toLowerCase();
  const all = Object.keys(data.chats);
  const grouped = new Set(data.groups.flatMap((g) => g.ids));
  const groups = [
    ...data.groups,
    { title: t("ungrouped"), ids: all.filter((id) => !grouped.has(id)) },
  ];
  function toggle(id: string) {
    const ids = new Set(draft.ids);
    if (ids.has(id)) ids.delete(id);
    else ids.add(id);
    change({ ...draft, ids });
  }
  const sources = (ids: string[]) =>
    ids
      .filter((id) => data.chats[id].toLowerCase().includes(term))
      .map((id) => (
        <label key={id}>
          {data.chats[id]}
          <input
            type="checkbox"
            value={id}
            checked={draft.ids.has(id)}
            onChange={() => toggle(id)}
          />
        </label>
      ));
  return (
    <div id="feedPanel">
      <p id="folderName">
        {t("folder") + data.title + " · :folder " + data.index + t("readonly")}
      </p>
      <section>
        <Field
          id="feedChoice"
          label="feed"
          options={{
            "": t("new"),
            ...Object.fromEntries(Object.keys(data.feeds).map((k) => [k, k])),
          }}
          value={draft.old}
          change={(old) => {
            search("");
            change(selectFeed(data, old));
          }}
        />
        <label>
          {t("name")}
          <input
            type="text"
            id="feedTitle"
            maxLength={80}
            placeholder={t("news")}
            value={draft.title}
            onChange={(e) => change({ ...draft, title: e.target.value })}
          />
        </label>
        <Field
          id="feedDedup"
          label="dedup"
          note="dedup_note"
          value={draft.dedup}
          change={(dedup) => change({ ...draft, dedup })}
        />
        <Field
          id="feedMediaDedup"
          label="media_dedup"
          note="media_dedup_note"
          value={draft.media_dedup}
          change={(media_dedup) => change({ ...draft, media_dedup })}
        />
        <Field
          id="feedReceipts"
          label="read"
          note="read_note"
          value={draft.receipts}
          change={(receipts) => change({ ...draft, receipts })}
        />
        <Field
          id="sourceView"
          label="source_view"
          options={{ all: t("all_sources"), groups: t("group_sources") }}
          value={view}
          change={setView}
        />
        <label>
          {t("search")}
          <input
            type="search"
            id="findChat"
            placeholder={t("chat")}
            value={query}
            onChange={(e) => search(e.target.value)}
          />
        </label>
      </section>
      <p id="feedCount">{t("selected") + draft.ids.size}</p>
      <section id="sources">
        {view === "all"
          ? sources(all)
          : groups.map((group, i) => {
              const rows = sources(group.ids);
              return (
                rows.length > 0 && (
                  <details key={i} open={!!term || group.title === data.title}>
                    <summary>
                      {group.title} · {group.ids.length}
                    </summary>
                    {rows}
                  </details>
                )
              );
            })}
      </section>
      {draft.old && (
        <p>
          <button
            id="deleteFeed"
            onClick={() => confirm(t("confirm")) && remove()}
          >
            {t("delete")}
          </button>
        </p>
      )}
    </div>
  );
}
