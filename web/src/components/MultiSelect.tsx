import { useEffect, useMemo, useRef, useState } from "react";
import clsx from "clsx";

/** A compact multi-select with search (st.multiselect). Empty selection = "all", shown with the placeholder. */
export function MultiSelect({ label, options, value, onChange, placeholder, help, width = 200 }: {
  label: string; options: string[]; value: string[]; onChange: (v: string[]) => void; placeholder: string; help?: string; width?: number;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const shown = useMemo(() => options.filter((o) => o.toLowerCase().includes(q.toLowerCase())).slice(0, 400), [options, q]);
  const summary = value.length === 0 ? placeholder : value.length === 1 ? value[0] : `${value.length} selected`;
  const toggle = (o: string) => onChange(value.includes(o) ? value.filter((v) => v !== o) : [...value, o]);

  return (
    <div ref={box} className="relative" style={{ width }}>
      <label className="mb-0.5 block text-[0.72rem] text-muted" title={help}>{label}</label>
      <button
        type="button"
        onClick={() => setOpen((x) => !x)}
        aria-haspopup="listbox"
        aria-expanded={open}
        className={clsx("flex w-full items-center justify-between rounded-md border bg-panel px-2.5 py-1.5 text-left text-[0.84rem]",
          value.length ? "border-accent text-ink" : "border-line text-muted")}
      >
        <span className="truncate">{summary}</span>
        <span className="ml-1 text-muted">▾</span>
      </button>
      {open && (
        <div className="absolute z-50 mt-1 w-[max(100%,260px)] rounded-lg border border-line bg-panel p-2 shadow-lg">
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search"
            className="mb-2 w-full rounded-md border border-line bg-panel px-2 py-1 text-[0.84rem] outline-none focus:border-accent" />
          <div className="max-h-64 overflow-auto" role="listbox" aria-multiselectable>
            {shown.map((o) => (
              <label key={o} className="flex cursor-pointer items-center gap-2 rounded px-1.5 py-1 text-[0.84rem] hover:bg-panel-2">
                <input type="checkbox" checked={value.includes(o)} onChange={() => toggle(o)} className="accent-[var(--accent)]" />
                <span className="truncate">{o}</span>
              </label>
            ))}
            {shown.length === 0 && <div className="px-1.5 py-1 text-[0.82rem] text-muted">No match</div>}
          </div>
          {value.length > 0 && (
            <button type="button" onClick={() => onChange([])} className="mt-2 text-[0.8rem] text-accent hover:underline">Clear</button>
          )}
        </div>
      )}
    </div>
  );
}
