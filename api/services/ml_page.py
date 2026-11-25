"""Future years (ML) page (app.py `elif page == "Future years (ML)"`), moved verbatim. Like Streamlit, only the category and
region filters apply (the model predicts the whole business by region x category x month)."""
from __future__ import annotations

import pandas as pd

from demand import analytics as A
from demand import predict as ML

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, heat_payload
from .shared import demand_for, lifecycle, ml_drivers, ml_predict, ml_validation

REGIONS_CAPTION = ("Solid = actual, dotted = predicted. The model works from weather and the festival calendar, not from 'same month last year': "
                   "September 2025 held the opening of the festive sale, September 2026 will not (Diwali moves from 20 Oct to 8 Nov), "
                   "so the two Septembers are predicted to differ.")
DRIVER_CAPTIONS = {
    "temperature": "Demand index of each category as the weekly mean daily-max temperature changes, other things typical (100 = the category's average over this range).",
    "rain": "Index versus a dry week.",
    "diwali": ("Index versus an ordinary week, from the single festive season in the data (Diwali 20 Oct 2025): the lift starts four weeks before Diwali week, "
               "when the Amazon festive sale opened on 22 Sep, peaks one to two weeks before Diwali, and demand dips right after. Future Diwali dates come from `events.csv`: 8 Nov 2026, 29 Oct 2027, 17 Oct 2028."),
}
WARNING = ("One year cannot separate 'sells in the heat' from 'was launched or advertised in summer'. Mattress Protector and Sofa/Chair Cover took off "
           "in May-July 2026, so the model reads them as strongly heat- and rain-driven. That may be true (waterproof protectors in the monsoon) or an "
           "artefact of timing; believe it only after a second summer. The curtain, bedsheet, comforter and duvet-cover responses agree with the "
           "separate state-versus-state regression on the Season & climate page and are better founded.")
VALIDATION_NOTE = ("Figures are WAPE: total absolute error as a % of actual units (lower is better). Read together: the model explains part of the "
                   "seasonal movement (test 1) but adds nothing over a plain average when pushed into unseen conditions (test 2). "
                   "Treat months beyond the first half-year as a reasoned scenario, not a measured forecast.")
GROWTH_HELP = ("Year-on-year growth cannot be measured until a month repeats (September 2026 will be the first), so it is your input, "
               "not the model's. One hint from the data: ordinary days in Sep 2025 and in Aug 2026 both ran at about 1,100 units. "
               "0 = the business repeats its 2025-26 level under normal weather and the festival calendar.")


def prediction(store, cats: tuple, regions: tuple, until: str, growth: float) -> pd.DataFrame:
    pred = ml_predict(store, until, "revert", float(growth))
    if cats:
        pred = pred[pred["category"].isin(cats)]
    if regions:
        pred = pred[pred["region"].isin(regions)]
    return pred[pred["region"] != "Unknown"]


@cached
def ml_page(store, filt: tuple, until: str, growth: int) -> dict:
    if demand_for(store, filt).empty:
        return EMPTY
    w = store.weather
    if w.empty:
        return {"empty": True, "message": "No weather loaded. Run `python -m demand.weather` once (needs internet), then reload."}
    d_all = store.d_all
    weather_note = ML.load_normals(w)[1]
    pred = prediction(store, filt[2], filt[3], until, growth)
    hist = d_all[(d_all["region"] != "Unknown") & d_all["category"].isin(pred["category"].unique()) & d_all["region"].isin(pred["region"].unique())]
    hist_m = hist.groupby(["region", "month"])["quantity"].sum().unstack("region")
    pred_m = pred.groupby(["region", "month"])["units"].sum().unstack("region")
    regions = hist_m.sum().sort_values(ascending=False).index.tolist()
    region_color = {r: i for i, r in enumerate(sorted(d_all["region"].unique()))}
    months = list(hist_m.index) + list(pred_m.index)
    n_h = len(hist_m)

    yearly = pred.assign(period=pred["month"].str[:4]).groupby(["region", "period"]).agg(units=("units", "sum"), revenue=("revenue", "sum"))
    months_in = pred.groupby(pred["month"].str[:4])["month"].nunique()
    yu = yearly["units"].unstack("period").round(0)
    yu.columns = [f"{p} ({months_in[p]} mo)" for p in yu.columns]
    yu.loc["ALL"] = yu.sum()
    full = [p for p, n in months_in.items() if n == 12]
    shape = None
    if full:
        fy = pred[pred["month"].str[:4] == full[0]].groupby(["region", "month"])["units"].sum().unstack("month")
        fy.columns = [pd.Period(m).strftime("%b") for m in fy.columns]
        shape = heat_payload((fy.div(fy.mean(axis=1), axis=0) * 100).loc[[r for r in regions if r in fy.index]], mid=100)
    detail = pred.pivot_table(index=["region", "category"], columns="month", values="units", aggfunc="sum").round(0)
    dr = ml_drivers(store)
    return {
        "empty": False, "growth_help": GROWTH_HELP,
        "total": {"x": months, "actual": [float(v) for v in hist_m.sum(axis=1)] + [None] * len(pred_m),
                  "predicted": [None] * n_h + [float(v) for v in pred_m.sum(axis=1)], "start": pred_m.index[0]},
        "regions": [{"name": r, "color": region_color.get(r, 0),
                     "actual": [None if pd.isna(v) else float(v) for v in hist_m[r]] + [None] * len(pred_m),
                     "predicted": [None] * n_h + [None if pd.isna(v) else float(v) for v in pred_m.get(r, pd.Series(index=pred_m.index, dtype=float))]}
                    for r in regions],
        "regions_caption": REGIONS_CAPTION,
        "yearly": to_table(yu, labels={c: c for c in yu.columns} | {"region": "Region"}, formats={c: "int" for c in yu.columns}, index=True).model_dump(),
        "yearly_caption": f"For scale: the {d_all['month'].nunique()} months of history total {hist['quantity'].sum():,.0f} units for this selection.",
        "shape": shape, "shape_caption": "Index 100 = that region's average month. Shows which months each region runs hot or cold.",
        "detail": to_table(detail, labels={c: pd.Period(c).strftime("%b %y") for c in detail.columns}, formats={c: "int" for c in detail.columns},
                           index=True).model_dump(),
        "drivers": {k: heat_payload(dr[k], mid=100) for k in ("temperature", "rain", "diwali")}, "driver_captions": DRIVER_CAPTIONS,
        "warning": WARNING, "validation_note": VALIDATION_NOTE,
        "outlook": ML.outlook_text(pred, hist, growth, weather_note),
        "_brief": {"key": "outlook",
                   "tables": {"predicted units by region and year": yu, "predicted units by region and month": pred_m.round(0),
                              "predicted units by category and year": pred.assign(y=pred["month"].str[:4]).pivot_table(index="category", columns="y", values="units", aggfunc="sum").round(0),
                              "actual units by region and month (history)": hist_m, "learned temperature response (index)": dr["temperature"],
                              "learned Diwali response (index)": dr["diwali"], "lifecycle stage summary": A.stage_summary(lifecycle(store))},
                   "focus": (f"Write the theoretical demand outlook for the coming years, region by region. Assumptions in force: underlying growth {growth:+d}% "
                             f"a year, future weather = {weather_note} Festive uplift as seen in the two weeks before Diwali 2025. Explain the "
                             "reasoning behind each region's seasonal shape (climate and festival timing, including Diwali moving from November 2026 to October "
                             "in 2027 and 2028), what it means for production and inventory timing, and be explicit about which statements are well supported "
                             f"and which are theoretical given only {d_all['month'].nunique()} months of history (no month has repeated yet).")},
    }


@cached
def validation(store) -> dict:
    blocked, tail = ml_validation(store)
    return {"blocked": to_table(blocked, index=True).model_dump(), "holdout": tail["holdout"],
            "tail": to_table(tail["wape"], index=True).model_dump()}
