"""Products page (app.py `elif page == "Products"`), moved verbatim."""
from __future__ import annotations

import pandas as pd

from demand import analytics as A
from demand import config as cfg

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, lines_payload
from .shared import demand_for, lifecycle

LEVELS = {"Product (ASIN)": "asin", "Design family": "family", "Category": "category", "Curtain type": "curtain_type",
          "Curtain length": "curtain_length", "Pack size": "pack_size"}
LABELS = {"revenue": "revenue ₹", "unit_share_pct": "unit share %", "growth_4w_pct": "4w growth %", "growth_pct_per_week": "% / week"}
FORMATS = {"revenue": "int", "units": "int", "unit_share_pct": "dec2", "growth_4w_pct": "signed1", "growth_pct_per_week": "signed1"}


@cached
def products(store, filt: tuple, level: str) -> dict:
    D = demand_for(store, filt)
    if D.empty:
        return EMPTY
    by = LEVELS[level]
    if by == "asin":
        ptab = A.product_table(D, store.products)
        view = ptab[["asin", "title", "category", "family", "units", "revenue", "asp", "unit_share_pct", "last_4w", "prev_4w", "growth_4w_pct"]]
    else:
        ptab = A.summary(D.dropna(subset=[by]), by).reset_index()
        view = ptab
    pa = A.pareto(D)
    n80 = int((pa["cum_share_pct"] < 80).sum() + 1)
    pareto_caption = (f"**{n80:,}** of {len(pa):,} products make 80% of units; "
                      f"{int((D.groupby('asin')['quantity'].sum() < 10).sum()):,} sold fewer than 10.")
    tr = A.trend_table(D, by if by != "asin" else "asin", min_units=80)
    movers = None
    if not tr.empty:
        if by == "asin":
            tr = tr.join(store.products.set_index("asin")["title"])
        movers = to_table(pd.concat([tr[tr["direction"] == "Rising"].head(8), tr[tr["direction"] == "Falling"].tail(8)]).reset_index(),
                          LABELS, FORMATS).model_dump()
    opts = A.product_table(D, store.products).head(500)
    return {
        "empty": False,
        "table": to_table(view, LABELS, FORMATS).model_dump(),
        "pareto": {"rank": pa["rank"].tolist(), "cum_share_pct": [round(float(v), 3) for v in pa["cum_share_pct"]]},
        "pareto_caption": pareto_caption,
        "trend_weeks": cfg.TREND_WEEKS,
        "movers": movers,
        "products": [{"asin": a, "title": t} for a, t in zip(opts["asin"], opts["title"])],
    }


@cached
def product_drill(store, filt: tuple, asin: str) -> dict:
    """The drill-down for one product: weekly units, top 8 states, stage caption."""
    D = demand_for(store, filt)
    dp = D[D["asin"] == asin]
    w = A.weekly_matrix(dp.assign(k="Units"), "k").T
    w = w.reindex(A.complete_weeks(D), fill_value=0)
    states = dp.groupby("state")["quantity"].sum().sort_values(ascending=False).head(8)
    lc = lifecycle(store).set_index("asin")
    caption = None
    if asin in lc.index:
        lc_row = lc.loc[asin]
        caption = (f"Stage **{lc_row['stage']}** · SKUs: {store.products.set_index('asin').at[asin, 'skus']} · "
                   f"median price ₹{dp['unit_price'].median():,.0f} · "
                   f"{'⚠️ possible stock-out gap of ' + str(int(lc_row['longest_gap_days'])) + ' days' if lc_row['stockout_suspected'] else 'no long sales gaps'}")
    return {"weekly": lines_payload(w), "states": to_table(states.rename("units").reset_index(), formats={"units": "int"}).model_dump(),
            "caption": caption}
