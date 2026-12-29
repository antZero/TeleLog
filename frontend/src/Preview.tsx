import styles from "./Preview.module.css";
import { useEffect, useState } from "react";
import { request, t, type Labels, type Settings } from "./api";
type Segment = { text: string; color?: string };
export function Preview({ v, colors }: { v: Settings; colors: Labels }) {
  const [rows, setRows] = useState<Segment[][]>([]);
  const [error, setError] = useState("");
  const body = JSON.stringify({
    theme: v.theme,
    mode: v.mode,
    compact: v.compact,
    template: v.template,
    colors,
  });
  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const result = await request<Segment[][]>(
          "preview",
          JSON.parse(body),
          "POST",
        );
        if (active) {
          setRows(result);
          setError("");
        }
      } catch (e) {
        if (active) setError(String(e));
      }
    }, 100);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [body]);
  return (
    <pre
      className={
        v.theme === "classic"
          ? styles.preview + " " + styles.classic
          : styles.preview
      }
      id="preview"
    >
      {error ||
        rows.map((row, i) => (
          <span key={i}>
            <span style={{ background: i ? colors.post : undefined }}>
              {row.map(({ text, color }, j) => (
                <span key={j} style={{ color }}>
                  {text}
                </span>
              ))}
            </span>
            {"\n\n"}
          </span>
        ))}
      <span style={{ color: colors.accent, background: colors.selection }}>
        {"›   1     3   backend"}
      </span>
      <span style={{ color: "#929292" }}>
        {v.hints &&
          "\n\n" +
            v.shortcuts.browse.toUpperCase() +
            t("chats_hint") +
            v.shortcuts.compact.toUpperCase() +
            t("compact_hint")}
        {"\n" + (v.prompt ? "❯" : t("message"))}
      </span>
    </pre>
  );
}
