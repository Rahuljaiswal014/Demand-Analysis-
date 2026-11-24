"""Capture the Streamlit app's output as the reference ("golden") for the migration.

Runs each Streamlit page headlessly (streamlit.testing AppTest) under a fixed set of filter combinations and saves every
metric, table and text element to tests/parity/golden/<page>/<combo>.json. Each React page is then checked against these
files (tests/parity/compare.py). The files hold confidential business figures: the folder is gitignored and stays on this
computer.

Usage:  python -m tests.parity.capture                       (every page, every combination)
        python -m tests.parity.capture --pages Overview Data --combos default curtain
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
APP = str(ROOT / "app.py")
GOLDEN = Path(__file__).resolve().parent / "golden"

PAGES = ["Overview", "AI suggestions", "AI analyst", "Demand calendar", "Most & least ordered", "Products", "Geography", "Trends",
         "Season & climate", "Lifecycle", "Forecast & suggestions", "Future years (ML)", "Fabric consumption", "Outsourced stock",
         "Monthly reports", "Data"]

# filter combinations: sidebar values (labels as in the app) plus optional session-state values for page widgets
COMBOS: dict[str, dict] = {
    "default": {},
    "curtain": {"Category": ["Curtain"]},
    "maharashtra": {"State": ["MAHARASHTRA"]},
    "q3_2026": {"Period": (dt.date(2026, 7, 1), dt.date(2026, 9, 30))},
    "west_bedsheet": {"Region": ["West"], "Category": ["Bedsheet"]},
    "outsourced": {"Sourcing": ["Outsourced"]},
}
# extra combinations that only make sense on some pages (page -> combos)
PAGE_COMBOS: dict[str, dict[str, dict]] = {
    "Fabric consumption": {f"mkt_{m.lower()}": {"_state": {"fab_mkts": [m]}} for m in ["Amazon", "Flipkart", "Myntra", "Website", "Ajio", "Blinkit"]},
}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def frame_json(df: pd.DataFrame) -> dict:
    """A displayed dataframe, exactly: index, columns and values (as pandas serialises them)."""
    df = df.copy()
    df.columns = [" | ".join(map(str, c)) if isinstance(c, tuple) else str(c) for c in df.columns]
    return json.loads(df.to_json(orient="split", date_format="iso", default_handler=str))


def run_page(page: str, combo: dict):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=2400)
    at.query_params["page"] = page
    for k, v in combo.get("_state", {}).items():
        at.session_state[k] = v
    if any(k != "_state" for k in combo):
        at.run()                                   # first run draws the sidebar, then the filters are set and the page re-runs
        for label, value in combo.items():
            if label == "_state":
                continue
            if label == "Period":
                at.date_input[0].set_value(value)
            else:
                # the sidebar's filter, never a page widget with the same label (the Fabric page has its own "Category" picker)
                widget = next(w for w in at.sidebar.multiselect if w.label == label)
                widget.set_value(value)
    at.run()
    return at


def capture(at) -> dict:
    out = {
        "exceptions": [str(e.value) for e in at.exception],
        "titles": [t.value for t in at.title],
        "metrics": [{"label": m.label, "value": m.value, "help": getattr(m, "help", None)} for m in at.metric],
        "subheaders": [s.value for s in at.subheader],
        "captions": [c.value for c in at.caption],
        "markdown": [m.value for m in at.markdown],
        "info": [i.value for i in at.info],
        "warnings": [w.value for w in at.warning],
        "tabs": [t.label for t in at.tabs],
        "dataframes": [],
    }
    for d in at.dataframe:
        try:
            out["dataframes"].append(frame_json(d.value))
        except Exception as e:                     # a styled frame or an unusual value: keep a note rather than fail the capture
            out["dataframes"].append({"error": f"{type(e).__name__}: {e}"})
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pages", nargs="*", default=PAGES)
    ap.add_argument("--combos", nargs="*", default=None)
    args = ap.parse_args()
    GOLDEN.mkdir(parents=True, exist_ok=True)
    for page in args.pages:
        combos = COMBOS | PAGE_COMBOS.get(page, {})
        for name, combo in combos.items():
            if args.combos and name not in args.combos:
                continue
            t0 = time.time()
            try:
                result = capture(run_page(page, combo))
            except Exception as e:
                result = {"capture_error": f"{type(e).__name__}: {e}"}
            result["_meta"] = {"page": page, "combo": name, "filters": {k: (list(map(str, v)) if isinstance(v, (list, tuple)) else v)
                                                                       for k, v in combo.items() if k != "_state"},
                               "state": combo.get("_state", {}), "captured": dt.datetime.now().isoformat(timespec="seconds")}
            target = GOLDEN / slug(page) / f"{name}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, default=str), encoding="utf-8")
            print(f"{page:24s} {name:16s} {time.time() - t0:6.1f}s  metrics={len(result.get('metrics', []))} "
                  f"tables={len(result.get('dataframes', []))} exceptions={len(result.get('exceptions', []))}"
                  + (f"  ERROR {result['capture_error']}" if "capture_error" in result else ""), flush=True)


if __name__ == "__main__":
    main()
