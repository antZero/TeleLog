import { test, expect } from "vitest";
import { selectFeed, updateFeed } from "./feeds";
const data = {
  folder: "demo",
  title: "Folder",
  index: 0,
  feeds: { a: ["1"], b: [] },
  groups: [],
  chats: { "1": "Alex" },
  dedup: ["a"],
  media_dedup: [],
  receipts: ["b"],
};
test("rename preserves options without changing the conflict snapshot", () => {
  const draft = selectFeed(data, "a");
  draft.title = " c ";
  expect(updateFeed(data, draft)).toMatchObject({
    dedup: ["c"],
    feeds: { c: ["1"] },
    receipts: ["b"],
  });
  expect(data.dedup).toEqual(["a"]);
  draft.title = "b";
  expect(updateFeed(data, draft)).toBeNull();
  expect(updateFeed(data, draft, true)?.dedup).toEqual([]);
});
