"""Most & least ordered page (app.py `elif page == "Most & least ordered"`), moved verbatim."""
from __future__ import annotations

from demand import analytics as A

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, with_title
from .shared import demand_for, ranked

ITEM_LEVELS = {"SKU (aliases merged)": "main_sku", "SKU (raw, as in report)": "sku", "Design family": "family", "Category": "category"}
CONTEXTS = {"Month": "month", "Week": "week", "Date": "date", "Season": "season", "Temperature band": "temp_band", "Rain": "rain_band"}
SCOPES = {"All India": None, "Region": "region", "State": "state", "District": "district"}
EX_CAPTION = ("An item only competes in periods between its first and last sale, so unlaunched or discontinued items are not counted as "
              "'least ordered'. Ties at the bottom go to the bigger product. `zero_sellers` = competing items that sold nothing in that cell.")
PEAK_CAPTION = ("Best / weakest month are by units within the item's selling life. Over-indexed region / season / temperature band show where it sells "
                "disproportionately (lift 150 = 50% more than its overall share would predict).")
RAW_SKU_WARNING = "Raw SKUs split one listing across aliases (%-OOS, -NEW, %-8EYT): a SKU can look like it died when sales just moved to its alias."
DATE_SCOPE_INFO = ("Date x State / District is too fine to be meaningful (most cells are 0-2 units). Use Region, or Month x State / District.")


@cached
def ranking(store, filt: tuple, level: str, ctx: str, scope_label: str, rank_by: str, min_units: int | None, n: int, cell: str | None) -> dict:
    D = demand_for(store, filt)
    if D.empty:
        return EMPTY
    item, context = ITEM_LEVELS[level], CONTEXTS[ctx]
    scope = SCOPES[scope_label]
    metric = "lift" if rank_by.startswith("Over") and ctx != "Date" else "units"
    min_units = min_units if min_units is not None else (300 if metric == "lift" else 50)
    out = {"empty": False, "min_units": min_units, "metric": metric, "warning": RAW_SKU_WARNING if item == "sku" else None}
    if context == "date" and scope in ("state", "district"):
        return out | {"info": DATE_SCOPE_INFO}
    rk = ranked(store, filt, item, context, scope, int(n), int(min_units), metric)
    if rk.empty:
        return out | {"nothing": "Nothing qualifies. Lower the minimum units."}
    ex = A.extremes(rk, item)
    keys = [k for k in (scope, context) if k]
    labels = rk[keys].astype(str).agg(" · ".join, axis=1)
    cells = labels.drop_duplicates().tolist()
    pick = cell if cell in cells else cells[-1]
    sel = rk[labels == pick]
    side = lambda s: to_table(with_title(store, sel[sel["side"] == s][["rank", item, "units", "lift", "item_total_units"]], item)).model_dump()
    pk = A.item_peaks(D, item, int(min_units))
    return out | {
        "title": f"Winner and laggard per {ctx.lower()}" + (f" and {scope_label.lower()}" if scope else ""),
        "extremes": to_table(with_title(store, with_title(store, ex, item, f"most_{item}"), item, f"least_{item}")).model_dump(),
        "extremes_caption": EX_CAPTION,
        "cells": cells, "cell": pick, "most": side("Most"), "least": side("Least"),
        "peaks": to_table(with_title(store, pk, item)).model_dump(), "peaks_caption": PEAK_CAPTION,
        "_brief": {"key": "ranks", "tables": {"winner and laggard per cell": ex.tail(60), "item peaks (top 40)": pk.head(40)},
                   "focus": f"Explain which {level} are most and least ordered by {ctx.lower()}" + (f" within each {scope_label.lower()}" if scope else "") +
                            ", what pattern that shows, and what to do about the laggards."},
    }
