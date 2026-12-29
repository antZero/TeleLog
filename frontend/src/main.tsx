import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  request,
  t,
  labels,
  type FeedData,
  type Snapshot,
  type Settings,
} from "./api";
import { General, Appearance, Shortcuts, Diagnostics } from "./Preferences";
import { Feeds } from "./Feeds";
import { selectFeed, updateFeed, type Draft } from "./feeds";
import "./style.css";

const tabs = {
  general: General,
  appearance: Appearance,
  controls: Shortcuts,
  feeds: null,
  diagnostics: Diagnostics,
};
type Tab = keyof typeof tabs;
function App() {
  const [tab, setTab] = useState<Tab>("general");
  const [data, setData] = useState<Snapshot>();
  const [values, setValues] = useState<Settings>();
  const [feeds, setFeeds] = useState<FeedData>();
  const [draft, setDraft] = useState<Draft>();
  const [busy, setBusy] = useState(true);
  const [status, setStatus] = useState({ text: t("connecting"), error: false });
  const report = (text: string, error = false) => setStatus({ text, error });
  const editing = tab === "feeds";
  const Page = tabs[tab];
  async function run(action: () => Promise<void>) {
    setBusy(true);
    try {
      await action();
    } catch (e) {
      report(
        e instanceof TypeError ? t("offline") : (e as Error).message,
        true,
      );
    } finally {
      setBusy(false);
    }
  }
  const settings = (save = false) =>
    run(async () => {
      const body =
        save && data && values
          ? {
              base: data.values,
              values: {
                ...values,
                shortcuts: Object.fromEntries(
                  Object.entries(values.shortcuts).map(([k, v]) => [
                    k,
                    v.trim(),
                  ]),
                ),
              },
            }
          : undefined;
      const result = await request<Snapshot>("settings", body);
      if (result.values.language !== document.documentElement.lang) {
        location.reload();
        return;
      }
      setData(result);
      setValues(result.values);
      report(t(save ? "applied" : "connected"));
    });
  useEffect(() => {
    void settings();
  }, []);
  const loadFeeds = (save = false, remove = false) =>
    run(async () => {
      const body =
        save && draft && feeds ? updateFeed(feeds, draft, remove) : undefined;
      if (body === null) {
        report(t("unique"), true);
        return;
      }
      const result = await request<FeedData>("feeds", body);
      setFeeds(result);
      setDraft(selectFeed(result, save && !remove ? draft?.title.trim() : ""));
      report(
        save
          ? t("updated") + result.title + " · :folder " + result.index
          : t("choose"),
      );
    });
  function choose(next: Tab) {
    if (next === tab) return;
    setTab(next);
    report("");
    if (next === "feeds") {
      setFeeds(undefined);
      setDraft(undefined);
      void loadFeeds();
    }
  }
  function clear() {
    if (confirm(t("confirm_clear")))
      void run(async () => {
        try {
          await request("logs", undefined, "DELETE");
          report(labels.log_cleared);
        } catch {
          report(labels.log_clear_error, true);
        }
      });
  }
  return (
    <main>
      <header>
        <b>&gt;_</b> TeleLog <span>Configure your logging infrastructure.</span>
      </header>
      <h1>{t("settings")}</h1>
      <nav aria-label={t("sections")}>
        {(Object.keys(tabs) as Tab[]).map((key) => (
          <button
            key={key}
            disabled={busy}
            aria-pressed={key === tab}
            onClick={() => choose(key)}
          >
            {t(key)}
          </button>
        ))}
      </nav>
      <div inert={busy}>
        {Page && values && data && (
          <Page
            v={values}
            data={data}
            patch={(patch) => {
              setValues({ ...values, ...patch });
              report(t("dirty"));
            }}
            clear={clear}
          />
        )}
        {editing && feeds && draft && (
          <Feeds
            data={feeds}
            draft={draft}
            change={setDraft}
            remove={() => loadFeeds(true, true)}
          />
        )}
      </div>
      <footer>
        <output id="status" className={status.error ? "error" : ""}>
          {status.text}
        </output>
        <button
          id="reload"
          disabled={busy}
          onClick={() => (editing ? loadFeeds() : settings())}
        >
          {t("reload")}
        </button>
        <button
          id="save"
          disabled={busy || !(editing ? feeds : data)}
          onClick={() => (editing ? loadFeeds(true) : settings(true))}
        >
          {t(editing ? "save_feed" : "save")}
        </button>
      </footer>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
