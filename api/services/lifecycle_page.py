"""Lifecycle page (app.py `elif page == "Lifecycle"`), moved verbatim. Stages are computed on the whole history; only the
category filter applies, as in Streamlit."""
from __future__ import annotations

from demand import analytics as A
from demand import config as cfg
from demand import insights as INS

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, lines_payload
from .shared import demand_for, lifecycle

COLS = ["asin", "title", "category", "stage", "units_last_4w", "units_total", "growth_vs_category_pct_wk", "growth_pct_wk", "trend_t_stat",
        "recent_vs_peak_share", "age_days", "launch_date_known", "days_since_sale", "stockout_suspected", "longest_gap_days"]
LABELS = {"growth_vs_category_pct_wk": "vs category %/wk", "growth_pct_wk": "units %/wk"}
FORMATS = {"growth_vs_category_pct_wk": "signed1", "growth_pct_wk": "signed1"}


def how_stages() -> str:
    return f"""
- **Dormant** – no sale in the last {cfg.DORMANT_DAYS} days.  **Launch** – first sale within the last {cfg.LAUNCH_DAYS} days.
- **Sporadic** – under {cfg.SPORADIC_UNITS_26W} units in 26 weeks; too little signal for a trend.
- **Growth / Decline** – the product's *share of its category* moved by ≥ {cfg.GROWTH_PCT_WK:g}% per week over the last {cfg.TREND_WEEKS} weeks
  (and the slope is statistically distinguishable from noise), or it now sells under 40% of its peak share. Using share keeps a
  category-wide seasonal dip from marking every product as declining.  **Mature** – everything else.
- Products already on sale when the data begins have an unknown true age (`launch_date_known = False`).
- ⚠️ *Stock-out suspected* marks steady sellers with a ≥{cfg.STOCKOUT_GAP_DAYS}-day zero-sales gap that later resumed. Until FBA inventory is
  loaded, a "Decline" on such a product may be supply, not demand. Thresholds live in `demand/config.py`."""


def _lc(store, cats: tuple):
    lc = lifecycle(store)
    return lc[lc["category"].isin(cats)] if cats else lc


@cached
def lifecycle_page(store, filt: tuple, stage: str) -> dict:
    if demand_for(store, filt).empty:
        return EMPTY
    lc = _lc(store, filt[2])
    ss = A.stage_summary(lc)
    rows = lc[lc["stage"] == stage].sort_values("units_total" if stage == "Dormant" else "units_last_4w", ascending=False)
    return {
        "empty": False,
        "stages": A.STAGES,
        "summary": to_table(ss.reset_index(), formats={"share_of_recent_units_pct": "dec1"}).model_dump(),
        "how": how_stages(),
        "rows": to_table(rows[COLS], LABELS, FORMATS).model_dump(),
        "curve_options": [{"asin": a, "title": t} for a, t in zip(rows["asin"].head(300), rows["title"].head(300))],
        "key_points": INS.lifecycle(lc),
        "_brief": {"key": "lifecycle",
                   "tables": {"stage summary": ss, "top growth products": lc[lc["stage"] == "Growth"].nlargest(15, "units_last_4w")[COLS],
                              "largest declining products": lc[lc["stage"] == "Decline"].nlargest(15, "units_total")[COLS],
                              "recent launches": lc[lc["stage"] == "Launch"].nlargest(10, "units_last_4w")[COLS]},
                   "focus": "Assess the health of the product portfolio by lifecycle stage and recommend actions per stage."},
    }


@cached
def curve(store, asin: str) -> dict:
    d_all = store.d_all
    w = A.weekly_matrix(d_all[d_all["asin"] == asin].assign(k="Units"), "k").T.reindex(A.complete_weeks(d_all), fill_value=0)
    return lines_payload(w)
