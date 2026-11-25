"""Claude features (app.py `ai_brief`, the Forecast page's 12-week plan, page "AI suggestions", page "AI analyst").

The Claude calls themselves are demand/ai.py, unchanged. What moves here is the evidence each call gets, built exactly as app.py
builds it, and the bookkeeping Streamlit kept in session state (the analyst conversation, the latest brief)."""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict

import pandas as pd

from demand import analytics as A
from demand import config as cfg
from demand import forecast as F
from demand import insights as INS
from demand import plays

from ..tables import to_table
from .shared import demand_for, forecasts, lifecycle, ml_predict_state

log = logging.getLogger("api.ai")


def ai():
    from demand import ai as module      # imported on first use: it loads the Anthropic SDK and DuckDB
    return module


def backend_label() -> str:
    return ai().backend_label()


def friendly(e: Exception) -> str:
    """app.py shows ai.friendly_error(e); anything that is not a Claude / API problem gets a plain message (details in the log)."""
    try:
        return "⚠️ " + ai().friendly_error(e)
    except Exception:
        log.exception("Claude call failed")
        return "⚠️ Something went wrong while asking Claude. The details are in the server log."


# ------------------------------------------------------------------ "Go deeper with Claude" (page briefs)
class Briefs:
    """The evidence behind each page view a user has open: page results carry `_brief`; the page gets only an id."""

    def __init__(self, keep: int = 300):
        self._items: OrderedDict[str, dict] = OrderedDict()
        self._lock = threading.Lock()
        self._keep = keep

    def register(self, brief: dict) -> str:
        bid = f"{brief['key']}-{id(brief):x}"            # the brief dict lives in the result cache, so its id is stable while it is held here
        with self._lock:
            self._items[bid] = brief
            self._items.move_to_end(bid)
            while len(self._items) > self._keep:
                self._items.popitem(last=False)
        return bid

    def get(self, bid: str) -> dict | None:
        with self._lock:
            return self._items.get(bid)


briefs = Briefs()


def public(result: dict) -> dict:
    """A page result for the browser: the private evidence replaced by an id the brief button sends back."""
    if not isinstance(result, dict) or "_brief" not in result:
        return result
    out = {k: v for k, v in result.items() if not k.startswith("_")}
    out["brief_id"] = briefs.register(result["_brief"])
    return out


def run_brief(tables: dict, focus: str) -> str:
    try:
        return ai().brief(tables, focus)
    except Exception as e:
        return friendly(e)


# ------------------------------------------------------------------ Forecast page: "Ask Claude for a 12-week plan"
PLAN_COLS = ["main_sku", "title", "category", "stage", "units_last_4w", "growth_vs_category_pct_wk", "recent_vs_peak_share", "stockout_suspected", "longest_gap_days"]


def forecast_plan_tables(store, filt: tuple) -> dict:
    D, D_ALL = demand_for(store, filt), store.d_all
    lc = lifecycle(store)
    return {
        "forecast by category (12-week totals)": F.forecast(D, "category").groupby("group")[["baseline", "festive_scenario"]].sum(),
        "forecast by region (12-week totals)": F.forecast(D, "region").groupby("group")[["baseline", "festive_scenario"]].sum(),
        "category: last 8 weeks direction": A.trend_table(D, "category"),
        "growth-stage products": lc[lc["stage"] == "Growth"].nlargest(20, "units_last_4w")[PLAN_COLS],
        "largest declining products": lc[lc["stage"] == "Decline"].nlargest(20, "units_total")[PLAN_COLS],
        "category over-index by region (100 = national rate)": A.category_index_by_state(D.assign(state=D["region"]), "category", 0),
        "category index by season (100 = own average)": A.season_index(D_ALL),
        "weather sensitivity by category": A.weather_sensitivity(D_ALL, store.weather),
        "SKU peaks (top 30)": A.item_peaks(D, "main_sku", 300).head(30),
    }


def run_suggestions(tables: dict) -> str:
    try:
        return ai().suggestions(tables)
    except Exception as e:
        return friendly(e)


# ------------------------------------------------------------------ AI suggestions page
PLANS = [  # (kind, tab, button)
    ("weekly", "This week's priorities", "✨ Write this week's priorities"),
    ("festive", "Festive season plan", "✨ Write the festive plan"),
    ("place", "Plan for a place", "✨ Write the plan for this place"),
    ("product", "Check a product", "✨ Check this product"),
    ("fabric", "Fabric purchase plan", "✨ Write the fabric purchase plan"),
    ("outsource", "Outsourced stock plan", "✨ Write the outsourced stock plan"),
]
PLACE_LEVELS = ["State", "Region", "District"]


def _by_units(col, frame):
    return [x for x in frame.groupby(col)["quantity"].sum().sort_values(ascending=False).index if x.upper() != "UNKNOWN"]


def suggestions_page(store, filt: tuple) -> dict:
    D_ALL = store.d_all
    top_skus = D_ALL.groupby("main_sku")["quantity"].sum().sort_values(ascending=False).head(600).index
    return {
        "caption": (f"Each plan is written by Claude from a curated set of evidence tables (shown under the plan), in a fixed format so plans can be "
                    f"compared week to week. Plans are saved, so they are still here when you come back. Runs through: {backend_label()}."),
        "tabs": [{"kind": k, "title": t, "button": b} for k, t, b in PLANS],
        "places": {"State": _by_units("state", D_ALL), "Region": _by_units("region", D_ALL)},
        "skus": [{"value": k, "label": f"{k} · {str(store.sku_title.get(k, ''))[:80]}"} for k in top_skus],
        "fabric_loaded": cfg.FABRIC_PARQUET.exists(), "outsource_loaded": cfg.OUTSOURCE_PARQUET.exists(),
        "actions": INS.actions(D_ALL, lifecycle(store), forecasts(store, filt, "category", 12)),
    }


def districts(store, state: str) -> list[str]:
    return _by_units("district", store.d_all[store.d_all["state"] == state])


def plan_spec(store, kind: str, level: str | None = None, place: str | None = None, sku: str | None = None):
    """(note key, heading, build) for one plan, as app.py's show_plan calls. build() -> (tables, goal). None when not possible."""
    D_ALL, P = store.d_all, store.products
    lc_all = lifecycle(store)
    if kind == "weekly":
        return "weekly_priorities", "What to act on this week", lambda: plays.weekly_priorities(D_ALL, lc_all, P)
    if kind == "festive":
        return "festive_plan", "Festive stock plan (Diwali 8 Nov 2026)", lambda: plays.festive_plan(D_ALL, lc_all, P)
    if kind == "place" and level in PLACE_LEVELS and place:
        return (f"place_{level.lower()}_{place}", f"Plan for {place.title() if level != 'District' else place}",
                lambda: plays.place_plan(D_ALL, lc_all, P, ml_predict_state(store), level.lower(), place))
    if kind == "product" and sku:
        return f"product_{sku}", f"Verdict on {sku}", lambda: plays.product_check(D_ALL, lc_all, P, sku)
    if kind == "fabric" and cfg.FABRIC_PARQUET.exists():
        return "fabric_plan", "Fabric to buy for the next 12 weeks", lambda: plays.fabric_plan(D_ALL, lc_all, P)
    if kind == "outsource" and cfg.OUTSOURCE_PARQUET.exists():
        return "outsource_plan", "Outsourced range: what to reorder, run down and clear", lambda: plays.outsource_plan(D_ALL, lc_all, P)
    return None


def plan_view(store, spec) -> dict:
    """The saved plan (if any) and the evidence Claude is given."""
    key, label, build = spec
    saved = ai().load_note(key)
    tables = build()[0] if saved else None
    return {"key": key, "label": label, "text": saved[0] if saved else None, "generated": saved[1] if saved else None,
            "evidence": [{"name": n, "table": to_table(df.reset_index() if _named_index(df) else df).model_dump()} for n, df in tables.items()] if tables else []}


def _named_index(df: pd.DataFrame) -> bool:
    return df.index.name is not None or isinstance(df.index, pd.MultiIndex)


def run_plan(spec) -> dict:
    key, label, build = spec
    tables, goal = build()
    ai().plan(tables, goal, key)                 # saved as a note; failures raise and become the job's error message
    return {"key": key}


# ------------------------------------------------------------------ AI analyst
class AnalystSessions:
    """One demand.ai.Analyst per conversation (Streamlit kept it in session state), rebuilt when the store changes."""

    def __init__(self, keep: int = 20):
        self._items: OrderedDict[str, tuple[str, object]] = OrderedDict()
        self._lock = threading.Lock()
        self._keep = keep

    def get(self, session: str, version: str):
        with self._lock:
            hit = self._items.get(session)
            if hit and hit[0] == version:
                self._items.move_to_end(session)
                return hit[1]
        analyst = ai().Analyst()                 # outside the lock: building the database takes a few seconds
        with self._lock:
            self._items[session] = (version, analyst)
            while len(self._items) > self._keep:
                self._items.popitem(last=False)
        return analyst

    def drop(self, session: str) -> None:
        with self._lock:
            self._items.pop(session, None)


sessions = AnalystSessions()


def view_scope(store, f) -> tuple[list[str], bool]:
    """app.py: the sidebar view told to Claude when 'Scope questions to my sidebar filters' is on."""
    start, end = f.period(store)
    lo, hi = store.d_all["date"].min().date(), store.d_all["date"].max().date()
    view = [f"period {start} to {end}"] + ([f"categories {', '.join(f.categories)}"] if f.categories else []) \
        + ([f"regions {', '.join(f.regions)}"] if f.regions else []) + ([f"states {', '.join(f.states)}"] if f.states else []) \
        + ([f"districts {', '.join(f.districts)}"] if f.districts else [])
    filtered = bool(f.categories or f.regions or f.states or f.districts or (start, end) != (lo, hi))
    return view, filtered


def analyst_info(store, f) -> dict:
    view, filtered = view_scope(store, f)
    return {"caption": (f"Ask in plain language. Claude queries your cleaned data (sales, products, lifecycle, weather, forecast, prediction) and shows "
                        f"every query it ran. Runs through: {backend_label()}."),
            "starters": [{"label": k, "question": v} for k, v in ai().STARTERS.items()], "filtered": filtered, "view": "; ".join(view)}


def ask(store, session: str, question: str, scoped: bool, f, job) -> dict:
    analyst = sessions.get(session, store.version)
    view, filtered = view_scope(store, f)
    asked = (f"[User's current view: {'; '.join(view)}]\n" if scoped and filtered else "") + question
    queries: list[str] = []

    def on_query(sql):
        queries.append(sql)
        job.progress.append(sql)

    try:
        answer = analyst.ask(asked, on_query)
    except Exception as e:
        answer = friendly(e)
    text, followups = ai().split_followups(answer)
    rows = None
    if queries:
        frame = ai().query_frame(queries[-1])
        if frame is not None and len(frame):
            rows = to_table(frame).model_dump()
    return {"text": text, "followups": followups, "queries": queries, "rows": rows}
