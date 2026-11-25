"""Overview page (app.py `if page == "Overview"`), calculations moved verbatim."""
from __future__ import annotations

import math

import pandas as pd

from demand import analytics as A
from demand import config as cfg
from demand import insights as INS

from ..cache import cached
from ..schemas import Metric
from ..tables import inr
from .common import EMPTY
from .shared import demand_for

CAPTION = ("Shaded bands are detected demand spikes (≥40% above the weekday-adjusted 4-week norm). "
           "Festival labels come from `data/reference/events.csv`.")


def _events() -> pd.DataFrame:
    return pd.read_csv(cfg.EVENTS_CSV, parse_dates=["date", "end_date"]) if cfg.EVENTS_CSV.exists() else pd.DataFrame()


@cached
def overview(store, filt: tuple) -> dict:
    D = demand_for(store, filt)
    if D.empty:
        return EMPTY
    s = A.summary(D.assign(all="all"), "all").iloc[0]
    days = D["date"].nunique()
    growth = s.get("growth_4w_pct", float("nan"))
    metrics = [
        Metric(label="Units", value=f"{s.units:,.0f}"),
        Metric(label="Revenue", value=inr(s.revenue)),
        Metric(label="Orders", value=f"{s.orders:,.0f}"),
        Metric(label="Avg selling price", value=f"₹{s.asp:,.0f}"),
        Metric(label="Units / day", value=f"{s.units / days:,.0f}"),
        Metric(label="Last 4 wks vs prior 4", value=f"{growth:+.1f}%"),
    ]
    daily = A.daily_series(D)
    avg7 = daily["units"].rolling(7, center=True).mean()
    ev = A.demand_events(D)
    spikes = [] if ev.empty else [{"start": f"{e['start']:%Y-%m-%d}", "end": f"{e['end']:%Y-%m-%d}"} for _, e in ev[ev["type"] == "Spike"].iterrows()]
    evs = _events()
    shown = [] if evs.empty else [{"date": f"{e['date']:%Y-%m-%d}", "event": str(e["event"])} for _, e in evs.iterrows()
                                  if daily.index.min() <= e["date"] <= daily.index.max()]
    cat = A.summary(D, "category")
    reg = A.summary(D[D["region"] != "Unknown"], "region")
    return {
        "empty": False,
        "metrics": [m.model_dump() for m in metrics],
        "daily": {"dates": [f"{d:%Y-%m-%d}" for d in daily.index], "units": [float(v) for v in daily["units"]],
                  "avg7": [None if math.isnan(v) else round(float(v), 3) for v in avg7]},
        "spikes": spikes,
        "events": shown,
        "caption": CAPTION,
        "by_category": {"labels": list(cat.index), "units": [float(v) for v in cat["units"]]},
        "by_region": {"labels": list(reg.index), "units": [float(v) for v in reg["units"]]},
        "key_points": INS.overview(D),
        "_brief": {"key": "overview", "focus": "Give an executive read-out of demand for the selected period.",
                   "tables": {"category summary": cat, "state summary (top 12)": A.state_table(D).head(12), "demand spikes and slumps": ev,
                              "category seasonal index by month (100 = own average)": A.seasonal_profile(D)}},
    }
