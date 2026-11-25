"""Season & climate page (app.py `elif page == "Season & climate"`), moved verbatim. Like Streamlit, it reads the full period
and every state (only the category filter applies), because climate effects need the whole panel."""
from __future__ import annotations

from demand import analytics as A
from demand import insights as INS

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, heat_payload, lines_payload
from .shared import demand_for

DIMS = ["category", "curtain_type", "curtain_length"]
BANDS_CAPTION = ("Index 100 = normal for that group. Temperature bands are weekly mean daily-max at each state's main city, net of state size "
                 "and national week effects.")
WS_CAPTION = ("Two-way fixed effects (state + week) on log weekly units across the larger states. |t| ≥ 2.5 moderate, ≥ 4 strong; "
              "standard errors are not clustered, so treat borderline values with caution.")


def _base(store, cats: tuple, dim: str):
    dd = store.d_all.dropna(subset=[dim])                       # climate needs the full period and every state
    if cats:
        dd = dd[dd["category"].isin(cats)]
    big = dd.groupby(dim)["quantity"].sum()
    return dd[dd[dim].isin(big[big >= 700].index)], big


@cached
def climate(store, filt: tuple, dim: str) -> dict:
    if demand_for(store, filt).empty:
        return EMPTY
    d_all = store.d_all
    n_months = d_all["month"].nunique()
    span = f"{d_all['date'].min():%b %Y} to {d_all['date'].max():%b %Y}"
    dd, big = _base(store, filt[2], dim)
    tr = A.temperature_response(dd, store.weather, dim)
    ws = A.weather_sensitivity(dd, store.weather, dim)
    return {
        "empty": False,
        "info": (f"History is {n_months} months ({span}): each calendar month has been seen once, so the seasonal shape is a single observation. "
                 "The weather model below does not have that limit: it compares states with each other inside the same week."),
        "seasonal": heat_payload(A.seasonal_profile(dd, dim), mid=100),
        "seasons": heat_payload(A.season_index(dd, dim), mid=100),
        "temperature": None if tr.empty else heat_payload(tr, mid=100),
        "bands_caption": BANDS_CAPTION,
        "sensitivity": None if ws.empty else to_table(ws.reset_index(), formats={"per_1C_hotter_pct": "signed1"}).model_dump(),
        "sensitivity_caption": None if ws.empty else WS_CAPTION,
        "sensitivity_info": "Not enough weather or volume for a regression on this selection." if ws.empty else None,
        "temperature_info": "Weather not loaded. Run `python -m demand.weather`." if tr.empty else None,
        "explorer_states": list(A.state_table(d_all).index[:20]),
        "explorer_groups": list(big.sort_values(ascending=False).index),
        "key_points": INS.climate(dd, ws, dim),
        "_brief": {"key": "climate",
                   "tables": {"seasonal index by month": A.seasonal_profile(dd, dim), "index by season": A.season_index(dd, dim), "weather sensitivity": ws,
                              "demand index by temperature band": tr},
                   "focus": "Explain how season and weather affect each group, which effects are trustworthy, and what that implies for inventory timing by region."},
    }


@cached
def explorer(store, cats: tuple, dim: str, state: str, group: str) -> dict:
    """The state explorer: weekly units of one group in one state, with that state's weekly max temperature and rain."""
    dd, _ = _base(store, cats, dim)
    sw = A.weekly_matrix(dd[(dd["state"] == state) & (dd[dim] == group)].assign(k="Units"), "k").T.reindex(A.complete_weeks(store.d_all), fill_value=0)
    out = {"units": lines_payload(sw), "weather": None}
    w = store.weather
    if not w.empty:
        wx = w[w["state"] == state].set_index("date").resample("W-MON", label="left", closed="left").agg({"temp_max": "mean", "rain_mm": "sum"})
        wx = wx.reindex(sw.index)
        out["weather"] = lines_payload(wx.rename(columns={"temp_max": "Max temp °C", "rain_mm": "Rain mm"}))
    return out
