// Number and date display. The Streamlit app formats numbers with Python's "{:,}" (1,234,567), so the same grouping is used here.

const nf = (min: number, max: number) => new Intl.NumberFormat("en-US", { minimumFractionDigits: min, maximumFractionDigits: max });
const INT = nf(0, 0);
const DEC1 = nf(1, 1);
const DEC2 = nf(2, 2);

export function formatValue(v: unknown, type: string, format?: string | null): string {
  if (v === null || v === undefined || v === "") return "";
  if (type === "number" && typeof v === "number") {
    switch (format) {
      case "int":
      case "localized":
        return INT.format(v);
      case "dec1":
        return DEC1.format(v);
      case "dec2":
        return DEC2.format(v);
      case "pct1":
        return `${DEC1.format(v)}%`;
      case "signed1":
        return `${v > 0 ? "+" : ""}${DEC1.format(v)}`;
      case "signed0":
        return `${v > 0 ? "+" : ""}${INT.format(v)}`;
      case "inr":
        return inr(v);
      case "raw":
        return String(v);
      default:
        return Number.isInteger(v) ? INT.format(v) : formatFloat(v);
    }
  }
  if (type === "bool") return v ? "Yes" : "No";
  if (format === "dmy" && typeof v === "string" && /^\d{4}-\d{2}-\d{2}/.test(v)) return dmy(v);
  return String(v);
}

// Streamlit's dataframe shows floats with up to 4 significant decimals, trimming trailing zeros
function formatFloat(v: number): string {
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 }).format(v);
}

/** app.py inr(): ₹1.23 Cr, ₹4.5 L, ₹999. */
export function inr(v: number): string {
  if (v >= 1e7) return `₹${DEC2.format(v / 1e7)} Cr`;
  if (v >= 1e5) return `₹${DEC1.format(v / 1e5)} L`;
  return `₹${INT.format(v)}`;
}

export const fmtInt = (v: number) => INT.format(v);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** st.column_config.DateColumn(format="DD MMM YYYY"): the calendar date of an ISO date or date-time, no time-zone shift. */
export function dmy(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d} ${MONTHS[Number(m) - 1]} ${y}`;
}

/** Save text as a file in the browser (a generated download; nothing leaves the computer). */
export function downloadText(text: string, filename: string, type = "text/markdown") {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
