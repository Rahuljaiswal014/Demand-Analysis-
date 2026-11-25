import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import clsx from "clsx";

/** A page control kept in the URL (?key=value), so a view can be shared and survives reloads. Empty = the default. */
export function usePageParam(key: string, fallback: string): [string, (v: string | null) => void] {
  const [sp, setSp] = useSearchParams();
  const value = sp.get(key) ?? fallback;
  const set = useCallback(
    (v: string | null) =>
      setSp((prev) => {
        const next = new URLSearchParams(prev);
        if (v === null || v === fallback) next.delete(key);
        else next.set(key, v);
        return next;
      }, { replace: true }),
    [key, fallback, setSp],
  );
  return [value, set];
}

/** A row of exclusive choices (st.segmented_control). */
export function Segmented<T extends string>({ label, options, value, onChange, format }: {
  label?: string; options: readonly T[]; value: T; onChange: (v: T) => void; format?: (v: T) => string;
}) {
  return (
    <div>
      {label && <div className="mb-0.5 text-[0.72rem] text-muted">{label}</div>}
      <div className="inline-flex flex-wrap rounded-lg border border-line bg-panel p-0.5" role="radiogroup" aria-label={label}>
        {options.map((o) => (
          <button key={o} type="button" role="radio" aria-checked={o === value} onClick={() => onChange(o)}
            className={clsx("rounded-md px-2.5 py-1 text-[0.82rem]", o === value ? "bg-accent text-white" : "text-ink-2 hover:bg-panel-2")}>
            {format ? format(o) : o}
          </button>
        ))}
      </div>
    </div>
  );
}

/** A dropdown (st.selectbox). Options are values with optional display labels. */
export function Select({ label, options, value, onChange, width = 220, help }: {
  label: string; options: { value: string; label?: string }[]; value: string; onChange: (v: string) => void; width?: number; help?: string;
}) {
  return (
    <div style={{ width }}>
      <label className="mb-0.5 block text-[0.72rem] text-muted" title={help}>{label}</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}
        className="w-full truncate rounded-md border border-line bg-panel px-2 py-1.5 text-[0.84rem] outline-none focus:border-accent">
        {options.map((o) => (
          <option key={o.value} value={o.value}>{o.label ?? o.value}</option>
        ))}
      </select>
    </div>
  );
}

/** A bounded whole number (st.number_input). Applies on blur or Enter, so typing does not trigger a recompute per keystroke. */
export function NumberField({ label, value, min, max, step = 1, onChange, width = 160 }: {
  label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; width?: number;
}) {
  const apply = (raw: string) => {
    const v = Math.round(Number(raw));
    if (Number.isFinite(v)) onChange(Math.min(max, Math.max(min, v)));
  };
  return (
    <div style={{ width }}>
      <label className="mb-0.5 block text-[0.72rem] text-muted">{label}</label>
      <input type="number" defaultValue={value} key={value} min={min} max={max} step={step}
        onBlur={(e) => apply(e.target.value)} onKeyDown={(e) => e.key === "Enter" && apply((e.target as HTMLInputElement).value)}
        className="w-full rounded-md border border-line bg-panel px-2 py-1.5 text-[0.84rem] outline-none focus:border-accent" />
    </div>
  );
}

export function Warning({ children }: { children: React.ReactNode }) {
  return <div className="rounded-lg border border-warn/50 bg-warn/10 px-4 py-2.5 text-[0.86rem]">⚠️ {children}</div>;
}

/** A bounded slider (st.slider). Shows the value live; applies it when released, so dragging does not recompute at every step. */
export function Slider({ label, value, min, max, step = 1, onChange, width = 260, help, suffix = "" }: {
  label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; width?: number; help?: string; suffix?: string;
}) {
  const [live, setLive] = useState(value);
  useEffect(() => { setLive(value); }, [value]);
  const commit = () => live !== value && onChange(live);
  return (
    <div style={{ width }}>
      <label className="mb-0.5 flex justify-between text-[0.72rem] text-muted" title={help}>
        <span>{label}</span>
        <span className="tabular font-medium text-ink">{live}{suffix}</span>
      </label>
      <input type="range" min={min} max={max} step={step} value={live} title={help} aria-label={label}
        onChange={(e) => setLive(Number(e.target.value))} onMouseUp={commit} onKeyUp={commit} onTouchEnd={commit} onBlur={commit}
        className="w-full accent-[var(--accent)]" />
    </div>
  );
}

/** Tabs inside a page (st.tabs). Only the open tab is rendered. */
export function Tabs({ tabs, value, onChange }: { tabs: readonly string[]; value: string; onChange: (v: string) => void }) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-line" role="tablist">
      {tabs.map((t) => (
        <button key={t} type="button" role="tab" aria-selected={t === value} onClick={() => onChange(t)}
          className={clsx("-mb-px shrink-0 whitespace-nowrap border-b-2 px-2.5 py-2 text-[0.84rem]", t === value ? "border-accent font-medium text-accent" : "border-transparent text-ink-2 hover:text-ink")}>
          {t}
        </button>
      ))}
    </div>
  );
}
