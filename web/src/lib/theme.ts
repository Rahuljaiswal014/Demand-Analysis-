import { useCallback, useEffect, useSyncExternalStore } from "react";

// Chart palettes: the Streamlit app's LIGHT / DARK (app.py). Categorical hues follow the entity, never its rank.
export const PALETTE = {
  light: {
    series: ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"],
    ink: "#0b0b0b", ink2: "#52514e", muted: "#898781", grid: "#e1e0d9", axis: "#c3c2b7", mid: "#f0efec",
    seq: ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"],
  },
  dark: {
    series: ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"],
    ink: "#ffffff", ink2: "#c3c2b7", muted: "#898781", grid: "#2c2c2a", axis: "#383835", mid: "#383835",
    seq: ["#0d366b", "#1c5cab", "#3987e5", "#86b6ef", "#cde2fb"],
  },
} as const;

export type Mode = "light" | "dark";
type Choice = Mode | "system";
const KEY = "hm-theme";

function readChoice(): Choice {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

const listeners = new Set<() => void>();
let choice: Choice = readChoice();
const media = typeof window !== "undefined" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
media?.addEventListener("change", () => listeners.forEach((l) => l()));

function resolved(): Mode {
  return choice === "system" ? (media?.matches ? "dark" : "light") : choice;
}

export function useTheme() {
  const mode = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    resolved,
    () => "light" as Mode,
  );
  useEffect(() => {
    document.documentElement.classList.toggle("dark", mode === "dark");
  }, [mode]);
  const toggle = useCallback(() => {
    choice = resolved() === "dark" ? "light" : "dark";
    try {
      localStorage.setItem(KEY, choice);
    } catch {
      /* storage unavailable: the choice lasts for this tab */
    }
    listeners.forEach((l) => l());
  }, []);
  return { mode, palette: PALETTE[mode], toggle };
}
