"""Demand calendar page (app.py `elif page == "Demand calendar"`), moved verbatim. Like Streamlit it reads the whole history
(only the category filter applies) and the state-level ML prediction."""
from __future__ import annotations

import pandas as pd

from demand import insights as INS
from demand import predict as ML

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, heat_payload, lines_payload
from .shared import demand_for, ml_predict_state


def _by_units(col, frame):
    return frame.groupby(col)["quantity"].sum().sort_values(ascending=False).index.tolist()


@cached
def options(store) -> dict:
    """Place choices, largest first (app.py's selectboxes)."""
    d = store.d_all
    return {
        "levels": list(ML.PLACE_LEVELS),
        "regions": [x for x in _by_units("region", d) if x.upper() != "UNKNOWN"],
        "states": [x for x in _by_units("state", d) if x != "UNKNOWN"],
        "districts_by_state": {s: [x for x in _by_units("district", d[d["state"] == s]) if x != "UNKNOWN"] for s in d["state"].unique() if s != "UNKNOWN"},
    }


@cached
def calendar(store, filt: tuple, level_label: str, place: str | None, item_label: str, top: int) -> dict:
    if demand_for(store, filt).empty:
        return EMPTY
    if store.weather.empty:
        return {"empty": True, "message": "No weather loaded, so future months cannot be predicted. Run `python -m demand.weather` once."}
    level = ML.PLACE_LEVELS[level_label]
    if level is None:
        place = None
    item = "category" if item_label == "Category" else "main_sku"
    cats = filt[2]
    d_all = store.d_all
    base = d_all[d_all["category"].isin(cats)] if cats else d_all
    pred_state = ml_predict_state(store)
    if cats:
        pred_state = pred_state[pred_state["category"].isin(cats)]
    cal = ML.demand_calendar(base, pred_state, level, place, item, int(top))
    if cal.empty:
        return {"empty": True, "message": "No sales for this place."}
    n_months = d_all["month"].nunique()
    span = f"{d_all['date'].min():%b %Y} to {d_all['date'].max():%b %Y}"
    where = place or "All India"
    here_units = (base if level is None else base[base[level] == place])["quantity"].sum()
    caption = (f"**{where}** · {here_units:,.0f} units in the {n_months} months of history ({span})"
               + (" · district location from PIN code via the India Post directory" if level == "district" else ""))

    def grid(kind):
        g = cal[cal["kind"] == kind]
        label = g["item"].map(lambda v: f"{v} · {str(store.sku_title.get(v, ''))[:38]}" if item == "main_sku" else v)
        cell = label + "  (" + g["units"].map("{:,.0f}".format) + ")"
        t = g.assign(cell=cell).pivot(index="rank", columns="month", values="cell")
        t.columns = [pd.Period(m).strftime("%b %y") for m in t.columns]
        return t

    notes = ["Future months come from the ML model (weather normals + festival calendar, 0% growth assumed); units in brackets."]
    if level == "district":
        notes.append("The model predicts at state level; a district gets its historical share of its state, category by category.")
    if item == "main_sku":
        notes.append("SKUs are the category prediction split by each SKU's share over the last 12 weeks (only SKUs sold in the last 28 days), "
                     "so the *order* of SKUs inside a category stays as it is today; what changes month to month is the category mix. "
                     "New launches and stock-outs will change it.")
    pm = ML.place_monthly(base, pred_state, level, place)
    cats_present = [c for c in store.categories if c in pm.columns]
    tot = pm[cats_present].sum(axis=1)
    a, p_ = tot[pm["kind"] == "actual"], tot[pm["kind"] == "predicted"].iloc[:16]
    keep = [c for c in cats_present if pm[c].sum() >= max(60, 0.004 * pm[cats_present].sum().sum())]
    yr = pm.loc[pm.index[:n_months + 12], keep]
    idx = (yr.div(yr.mean()) * 100).T
    idx.columns = [pd.Period(m).strftime("%b %y") for m in idx.columns]
    months = pd.Index(list(a.index) + list(p_.index))
    return {
        "empty": False, "where": where, "caption": caption,
        "actual": to_table(grid("actual"), index=True).model_dump(),
        "predicted": to_table(grid("predicted").iloc[:, :16], index=True).model_dump(),
        "notes": " ".join(notes),
        "monthly": lines_payload(pd.DataFrame({"Actual": a.reindex(months), "Predicted": p_.reindex(months)}, index=months)),
        "forecast_start": str(p_.index[0]) if len(p_) else None,
        "heat": heat_payload(idx, mid=100),
        "heat_caption": f"Heatmap: index 100 = that category's average month in this place; the first {n_months} columns are actual, the rest predicted.",
        "key_points": INS.calendar(pm, where),
        "_brief": {"key": "calendar",
                   "tables": {f"top {item_label} per month, actual and predicted ({where})": cal,
                              f"units by month and category ({where})": pm.iloc[:n_months + 12]},
                   "focus": (f"For {where}: say which products are in demand in which months, what to stock and when (production lead time about 6-8 weeks), "
                             "which months need the most and the least inventory, and what is uncertain. Treat 'predicted' rows as model estimates.")},
    }
