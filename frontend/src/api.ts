export type Labels = Record<string, string>;
export interface Settings {
  language: string;
  start: string;
  hide_mode: string;
  hide_delay: number;
  unread_only: boolean;
  unread_first: boolean;
  remember: boolean;
  theme: string;
  mode: string;
  template: string;
  split: boolean;
  show_reactions: boolean;
  compact: boolean;
  brand: boolean;
  hints: boolean;
  prompt: boolean;
  colors: Record<string, Labels>;
  shortcuts: Labels;
  log_enabled: boolean;
  log_level: string;
  log_size_mb: number;
  log_backups: number;
}
export interface Snapshot {
  values: Settings;
  defaults: Labels;
  palettes: Record<string, Labels>;
}
export interface FeedData {
  folder: string;
  index: number;
  title: string;
  chats: Labels;
  groups: { title: string; ids: string[] }[];
  feeds: Record<string, string[]>;
  dedup: string[];
  media_dedup: string[];
  receipts: string[];
}
export const {
  labels,
  languages,
  modes,
}: { labels: Labels; languages: Labels; modes: string[] } = JSON.parse(
  document.getElementById("translations")!.textContent!,
);
export const t = (name: string) => labels["web_" + name];
const token = location.hash.slice(1);
export async function request<T>(
  path: string,
  body?: unknown,
  method = body ? "PUT" : "GET",
): Promise<T> {
  const response = await fetch("/" + path, {
    method,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!response.ok)
    throw Error(response.status === 403 ? t("reopen") : await response.text());
  return response.status === 204 ? (undefined as T) : response.json();
}
