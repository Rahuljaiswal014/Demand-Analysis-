"""Forecast & suggestions page (app.py `elif page == "Forecast & suggestions"`), moved verbatim. The "Ask Claude for a 12-week
plan" button comes with the other AI features (phase 7)."""
from __future__ import annotations

from demand import analytics as A
from demand import insights as INS

from ..cache import cached
from ..schemas import Metric
from ..tables import to_table
from .common import EMPTY, with_title
from .shared import backtests, demand_for, forecasts, lifecycle

LEVELS = {"Total": None, "Category": "category", "Region": "region", "Curtain type": "curtain_type", "SKU (aliases merged)": "main_sku"}
CAPTION = ("Baseline = damped-trend smoothing of recent weeks with an 80% band. The festive scenario applies the uplift seen at the same "
           "distance from Diwali in 2025 (Diwali 2026: 8 Nov, from `events.csv`), including the sale opening four weeks before Diwali week. "
           "It rests on one observation of one festive season. Treat it as the upside case, not a prediction.")
BACKTEST_NOTE = ("The model is run as of four past dates and scored on the 8 weeks that followed. **wape_pct** is the week-by-week error, "
                 "**period_total_error_pct** the error on the 8-week total, **bias_pct** above 0 means it over-forecast. "
                 "At SKU level most items sell a handful of units a week, so weekly error is large: plan SKUs on multi-week totals, and "
                 "trust the top sellers' forecasts far more than the tail's.")


def _hist(D, by):
    return A.weekly_matrix(D.assign(_all="All") if by is None else D.dropna(subset=[by]), by or "_all")


@cached
def forecast_page(store, filt: tuple, level: str, horizon: int, group: str | None) -> dict:
    from demand import ai
    D = demand_for(store, filt)
    if D.empty:
        return EMPTY
    by = LEVELS[level]
    try:
        fc = forecasts(store, filt, by, horizon)
    except ValueError as e:
        return {"empty": True, "message": str(e)}
    hist = _hist(D, by)
    order = hist.iloc[:, -8:].sum(axis=1).sort_values(ascending=False).index
    have = set(fc["group"])
    groups = [g for g in order if g in have]
    grp = (group if group in groups else groups[0]) if by else "All"
    one, h = fc[fc["group"] == grp].set_index("week"), hist.loc[grp].iloc[-30:]
    last_actual = hist.loc[grp].iloc[-horizon:].sum()
    weeks = list(h.index) + list(one.index)
    chart = {
        "x": [f"{w:%Y-%m-%d}" for w in weeks],
        "actual": [float(v) for v in h.values] + [None] * len(one),
        "baseline": [None] * len(h) + [float(v) for v in one["baseline"]],
        "low": [None] * len(h) + [float(v) for v in one["low"]],
        "high": [None] * len(h) + [float(v) for v in one["high"]],
        "festive": ([None] * len(h) + [float(v) for v in one["festive_scenario"]]) if (one["festive_multiplier"] != 1).any() else None,
    }
    metrics = [
        Metric(label=f"Baseline, next {horizon} wks", value=f"{one['baseline'].sum():,.0f}"),
        Metric(label="Festive scenario", value=f"{one['festive_scenario'].sum():,.0f}"),
        Metric(label=f"Last {horizon} wks actual", value=f"{last_actual:,.0f}"),
        Metric(label="Method", value=one["method"].iloc[0]),
    ]
    table = None
    if by:
        tot = fc.groupby("group").agg(baseline=("baseline", "sum"), low=("low", "sum"), high=("high", "sum"),
                                      festive_scenario=("festive_scenario", "sum"), method=("method", "first"))
        tot[f"last_{horizon}w_actual"] = hist.iloc[:, -horizon:].sum(axis=1)
        tot["change_pct"] = ((tot["baseline"] / tot[f"last_{horizon}w_actual"].clip(lower=1) - 1) * 100).round(1)
        tot = tot.round(0).sort_values("baseline", ascending=False).reset_index().rename(columns={"group": by})
        table = to_table(with_title(store, tot, by), formats={"change_pct": "signed1"}).model_dump()
    sku_titles = {g: str(store.sku_title.get(g, ""))[:70] for g in groups} if by == "main_sku" else {}
    return {
        "empty": False,
        "groups": [{"value": str(g), "label": f"{g} · {sku_titles[g]}" if by == "main_sku" else str(g)} for g in groups] if by else [],
        "group": str(grp), "chart": chart, "metrics": [m.model_dump() for m in metrics],
        "key_points": INS.forecast(one.reset_index(), float(last_actual), horizon), "caption": CAPTION,
        "table_title": f"All {level.lower()} forecasts · next {horizon} weeks" if by else None, "table": table,
        "backtest_note": BACKTEST_NOTE,
        "actions": INS.actions(D, lifecycle(store), forecasts(store, filt, "category", 12)),
        "actions_caption": ("Above: rule-based, free and instant. Below: Claude reads the forecast, lifecycle, regional over-index and climate "
                            f"sensitivity and writes a reasoned plan. Runs through: {ai.backend_label()}."),
    }


@cached
def backtest(store, filt: tuple, level: str) -> dict:
    return to_table(backtests(store, filt, LEVELS[level])).model_dump()
