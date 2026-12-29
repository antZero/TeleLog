import type { FeedData } from "./api";
export function selectFeed(data: FeedData, old = "") {
  return {
    old,
    title: old,
    ids: new Set(data.feeds[old] ?? []),
    dedup: data.dedup.includes(old),
    media_dedup: data.media_dedup.includes(old),
    receipts: data.receipts.includes(old),
  };
}
export type Draft = ReturnType<typeof selectFeed>;
export function updateFeed(base: FeedData, draft: Draft, remove = false) {
  const title = draft.title.trim();
  const feeds = new Map(Object.entries(base.feeds));
  feeds.delete(draft.old);
  if (!remove) {
    if (!title || feeds.has(title)) return null;
    feeds.set(title, [...draft.ids]);
  }
  function options(key: "receipts" | "dedup" | "media_dedup") {
    const result = base[key].filter((name) => name !== draft.old);
    if (!remove && draft[key]) result.push(title);
    return result;
  }
  return {
    base,
    feeds: Object.fromEntries(feeds),
    receipts: options("receipts"),
    dedup: options("dedup"),
    media_dedup: options("media_dedup"),
  };
}
