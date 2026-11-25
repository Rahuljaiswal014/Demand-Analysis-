"""Trends page (app.py `elif page == "Trends"`), moved verbatim."""
from __future__ import annotations

from demand import analytics as A
from demand import config as cfg
from demand import insights as INS

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, category_color_index, lines_payload, top_n_plus_other
from .shared import demand_for

DIMS = ["category", "region", "curtain_type", "curtain_length"]
CAPTION = "Only complete Monday–Sunday weeks. Use the indexed view to compare the shape of small and large groups on one axis."


@cached
def trends(store, filt: tuple, dim: str, indexed: bool) -> dict:
    D = demand_for(store, filt)
    if D.empty:
        return EMPTY
    wk = top_n_plus_other(D.dropna(subset=[dim]), dim)
    # colour: categories keep theirs (app.py CAT_COLOR); "Other ..." muted; other groups by position
    colors = {}
    for i, c in enumerate(wk.columns):
        ci = category_color_index(store, c) if dim == "category" else None
        colors[c] = "muted" if str(c).startswith("Other ") or (dim == "category" and ci is None) else f"series{ci if ci is not None else i % 8}"
    plot = wk / wk.mean() * 100 if indexed else wk
    wd = A.weekday_profile(D)
    tr = A.trend_table(D.dropna(subset=[dim]), dim)
    ev = A.demand_events(D)
    if not ev.empty:
        ev = ev.assign(start=ev["start"].dt.strftime("%d %b %Y"), end=ev["end"].dt.strftime("%d %b %Y"))
    return {
        "empty": False,
        "weekly": lines_payload(plot, colors), "caption": CAPTION,
        "weekday": to_table(wd.rename("day_index").rename_axis("day").reset_index(), {"day": "Day", "day_index": "Index (avg day = 100)"},
                            {"day_index": "int"}).model_dump(),
        "trend_weeks": cfg.TREND_WEEKS,
        "direction": to_table(tr.reset_index(), {"growth_pct_per_week": "% / week"}, {"growth_pct_per_week": "signed1"}).model_dump(),
        "events": None if ev.empty else to_table(ev).model_dump(),
        "key_points": INS.trends(D, dim),
        "_brief": {"key": "trends", "tables": {"weekly units": wk.tail(16), "recent direction": tr, "events": ev, "weekday index": wd.to_frame("index")},
                   "focus": "Explain what is rising, what is falling, and whether the moves look seasonal, event-driven or structural."},
    }
