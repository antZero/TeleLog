import { t, type Labels } from "./api";
type FieldProps = {
  id: string;
  label?: string;
  note?: string;
  disabled?: boolean;
  min?: number;
  max?: number;
} & (
  | { value: string; options: Labels; change: (value: string) => void }
  | { value: boolean; options?: never; change: (value: boolean) => void }
  | { value: number; options?: never; change: (value: number) => void }
);
export function Field({
  id,
  label = id,
  value,
  change,
  note,
  disabled,
  options,
  min,
  max,
}: FieldProps) {
  return (
    <label>
      <span>
        {t(label)}
        {note && <small>{t(note)}</small>}
      </span>
      {options ? (
        <select
          id={id}
          value={String(value)}
          onChange={(e) => change(e.target.value)}
        >
          {Object.entries(options).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      ) : typeof value === "boolean" ? (
        <input
          id={id}
          type="checkbox"
          disabled={disabled}
          checked={value}
          onChange={(e) => change(e.target.checked)}
        />
      ) : (
        <input
          type="number"
          id={id}
          min={min}
          max={max}
          value={Number.isNaN(value) ? "" : Number(value)}
          onChange={(e) => change(e.target.valueAsNumber)}
        />
      )}
    </label>
  );
}
export const choices = (values: string[]) =>
  Object.fromEntries(values.map((v) => [v, v]));
