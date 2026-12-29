import {
  t,
  languages,
  modes,
  type Snapshot,
  type Settings,
  type Labels,
} from "./api";
import { Field, choices } from "./Fields";
import { Preview } from "./Preview";
const keys: Labels = {
  edit: "edit_message",
  delete: "delete_message",
  unread: "unread_only",
  preview: "gallery",
};
type Props = {
  data: Snapshot;
  v: Settings;
  patch: (changes: Partial<Settings>) => void;
  clear: () => void;
};
export function Shortcuts({ data, v, patch }: Props) {
  return (
    <>
      <p>{t("example")}</p>
      <section id="keys">
        {Object.entries(v.shortcuts).map(([key, value]) => (
          <label key={key}>
            {t(keys[key] ?? key) ?? key}
            <input
              type="text"
              id={"key-" + key}
              spellCheck={false}
              value={value}
              onChange={(e) =>
                patch({ shortcuts: { ...v.shortcuts, [key]: e.target.value } })
              }
            />
          </label>
        ))}
      </section>
      <p>
        <button id="reset" onClick={() => patch({ shortcuts: data.defaults })}>
          {t("reset_keys")}
        </button>
      </p>
    </>
  );
}

export function General({ v, patch, data, clear }: Props) {
  return (
    <>
      <section>
        <Field
          id="language"
          label="language"
          value={v.language}
          change={(value) => patch({ language: value })}
          options={languages}
        />
        <Field
          id="start"
          label="start"
          value={v.start}
          change={(value) => patch({ start: value })}
          options={{
            folders: t("folders"),
            chats: t("all"),
            saved: t("saved"),
          }}
          note="start_note"
        />
        <Field
          id="hide_mode"
          label="hide_mode"
          value={v.hide_mode}
          change={(value) => patch({ hide_mode: value })}
          options={{
            off: t("hide_off"),
            blank: t("hide_blank"),
            logs: t("hide_logs"),
          }}
          note="hide_note"
        />
        <Field
          id="hide_delay"
          label="hide_delay"
          value={v.hide_delay}
          change={(value) => patch({ hide_delay: value })}
          min={0}
          max={60}
        />
        <Field
          id="unread_only"
          label="unread_only"
          value={v.unread_only}
          change={(value) => patch({ unread_only: value })}
        />
        <Field
          id="unread_first"
          label="unread"
          value={v.unread_first}
          change={(value) => patch({ unread_first: value })}
        />
        <Field
          id="remember"
          label="remember"
          value={v.remember}
          change={(value) => patch({ remember: value })}
          note="remember_note"
        />
      </section>
    </>
  );
}
export function Appearance({ v, patch, data, clear }: Props) {
  const colors = { ...data.palettes[v.theme], ...v.colors[v.theme] };
  function reset() {
    const next = { ...v.colors };
    delete next[v.theme];
    patch({ colors: next });
  }
  return (
    <>
      <section>
        <Field
          id="theme"
          label="theme"
          value={v.theme}
          change={(value) => patch({ theme: value })}
          options={choices(Object.keys(data.palettes))}
        />
        <Field
          id="mode"
          label="mode"
          value={v.mode}
          change={(value) => patch({ mode: value })}
          options={choices(modes)}
        />
        {v.mode === "template" && (
          <label id="templateRow">
            {t("template")}
            <textarea
              id="template"
              maxLength={512}
              rows={3}
              value={v.template}
              spellCheck={false}
              onChange={(e) => patch({ template: e.target.value })}
            />
            <small>
              {
                "{time} · {clock} · {chat} · {sender} · {id} · {reply} · {reply_to} · {message}"
              }
            </small>
          </label>
        )}
        <Field
          id="split"
          label="split"
          value={v.split}
          change={(value) => patch({ split: value })}
          note="split_note"
        />
        <Field
          id="show_reactions"
          label="show_reactions"
          value={v.show_reactions}
          change={(value) => patch({ show_reactions: value })}
        />
        <Field
          id="compact"
          label="compact"
          value={v.compact}
          change={(value) => patch({ compact: value })}
          disabled={["json", "yaml"].includes(v.mode)}
        />
        <Field
          id="brand"
          label="brand"
          value={v.brand}
          change={(value) => patch({ brand: value })}
        />
        <Field
          id="hints"
          label="hints"
          value={v.hints}
          change={(value) => patch({ hints: value })}
        />
        <Field
          id="prompt"
          label="prompt"
          value={v.prompt}
          change={(value) => patch({ prompt: value })}
        />
      </section>
      <p>{t("palette")}</p>
      <section id="colors">
        {Object.entries(colors).map(([key, color]) => (
          <label key={key}>
            <span>{t(key === "muted" ? "time" : key)}</span>
            <code>{color}</code>
            <input
              type="color"
              id={"color-" + key}
              value={color}
              onChange={(e) =>
                patch({
                  colors: {
                    ...v.colors,
                    [v.theme]: { ...v.colors[v.theme], [key]: e.target.value },
                  },
                })
              }
            />
          </label>
        ))}
      </section>
      <p>
        <button id="resetColors" onClick={reset}>
          {t("reset_colors")}
        </button>
      </p>
      <p>{t("preview")}</p>
      <Preview v={v} colors={colors} />
    </>
  );
}
export function Diagnostics({ v, patch, data, clear }: Props) {
  return (
    <>
      <section>
        <Field
          id="log_enabled"
          label="logging"
          value={v.log_enabled}
          change={(value) => patch({ log_enabled: value })}
        />
        <Field
          id="log_level"
          label="level"
          value={v.log_level}
          change={(value) => patch({ log_level: value })}
          options={choices(["DEBUG", "INFO", "WARNING", "ERROR"])}
        />
        <Field
          id="log_size_mb"
          label="size"
          value={v.log_size_mb}
          change={(value) => patch({ log_size_mb: value })}
          min={1}
          max={100}
        />
        <Field
          id="log_backups"
          label="backups"
          value={v.log_backups}
          change={(value) => patch({ log_backups: value })}
          min={1}
          max={10}
        />
      </section>
      <p>{t("log_note")}</p>
      <button id="clearLogs" onClick={clear}>
        {t("clear_logs")}
      </button>
    </>
  );
}
