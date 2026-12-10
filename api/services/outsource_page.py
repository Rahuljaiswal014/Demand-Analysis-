"""Outsourced stock page (app.py `elif page == "Outsourced stock"`), moved verbatim.

Stock does not depend on the period or place filters (only on category); the In-house vs outsourced tab follows every sidebar
filter (it reads D). The AI brief button comes with the other Claude features in phase 7."""
from __future__ import annotations

import numpy as np
import pandas as pd

from demand import analytics as A
from demand import config as cfg
from demand import insights as INS
from demand import sourcing as SRC

from ..cache import cached
from ..schemas import Metric
from ..tables import to_table
from .common import lines_payload
from .shared import filters_from_key, stock_cover

SHOW_ALL = ["sku", "category", "status", "ready", "virtual", "sold_since_snapshot", "available", "units_8w", "weekly_rate", "fc_12w_baseline", "fc_12w_festive", "cover_weeks",
            "stockout_date", "reorder_baseline", "reorder_festive", "demand_basis", "stage", "title"]
LABELS = {"cover_weeks": "Cover (weeks)", "stockout_date": "Runs out", "fc_12w_baseline": "Forecast 12 wk", "fc_12w_festive": "Forecast 12 wk (festive)",
          "units_8w": "Sold last 8 wk", "weekly_rate": "Forecast / week", "reorder_baseline": "Reorder", "reorder_festive": "Reorder (festive)",
          "title": "Title", "last_sale": "Last sale", "sold_since_snapshot": "Sold since snapshot", "available": "Available (est. now)"}
FORMATS = {"cover_weeks": "dec1", "weekly_rate": "dec1", "cover_weeks_ready_only": "dec1", "stockout_date": "dmy", "last_sale": "dmy"}
UNAVAILABLE = {"empty": True, "message": "No outsource sheet loaded. Put `Outsource*.xlsx` in the project folder and run `python -m demand.ingest`."}


def _sc(store, cats: tuple) -> pd.DataFrame:
    sc = stock_cover(store)
    return sc[sc["category"].isin(cats)] if cats else sc


def _show(sc):
    return [c for c in SHOW_ALL if c in sc.columns]


def _stock_table(frame: pd.DataFrame, cols):
    """app.py stock_table: status as text, title cut to 70 characters."""
    x = frame[cols].copy()
    if "status" in x:
        x["status"] = x["status"].astype(str)
    if "title" in x:
        x["title"] = x["title"].astype(str).str[:70].replace("nan", "")
    return to_table(x, LABELS, FORMATS).model_dump()


@cached
def page(store, filt: tuple) -> dict:
    if not cfg.OUTSOURCE_PARQUET.exists():
        return UNAVAILABLE
    cats = filt[2]
    om, ps = store.outsource_matched, store.product_sourcing
    sc = _sc(store, cats)
    if sc.empty:
        return {"empty": True, "message": "No outsourced SKUs in the selected categories."}
    D = filters_from_key(filt).demand(store)
    D_ALL = store.d_all
    snap = pd.Timestamp(sc["snapshot"].iloc[0])
    share = SRC.sourcing_summary(D, ps)
    at_risk = sc[sc["status"].isin(["Out of stock", "Critical", "Reorder now"])]
    slow = sc[sc["status"].isin(["Overstock", "Idle stock"])]
    SHOW = _show(sc)

    metrics = [
        Metric(label="SKUs on the sheet", value=f"{len(sc):,}"),
        Metric(label="Ready stock", value=f"{sc['ready'].sum():,.0f}"),
        Metric(label="Virtual quantity", value=f"{sc['virtual'].sum():,.0f}"),
        *([Metric(label="Sold since the snapshot", value=f"{sc['sold_since_snapshot'].sum():,.0f}",
                  help=(f"Amazon units these SKUs sold after {snap:%d %b %Y}. Taken off the sheet's stock: {sc['available_sheet'].sum():,.0f} available "
                        f"on the sheet -> {sc['available'].sum():,.0f} estimated now."))] if sc["sold_since_snapshot"].sum() > 0 else []),
        Metric(label="SKUs at risk", value=f"{len(at_risk):,}", help="Selling SKUs that are out of stock, under 2 weeks of cover, or run out within the lead time + 2 weeks."),
        Metric(label="Demand, 12 wks", value=f"{sc['fc_12w_festive'].sum():,.0f}", help=f"Festive scenario; baseline {sc['fc_12w_baseline'].sum():,.0f} units."),
        Metric(label="Units to reorder", value=f"{sc['reorder_festive'].sum():,.0f}", help=f"Festive scenario; baseline {sc['reorder_baseline'].sum():,.0f} units."),
    ]
    end = D_ALL["date"].max()
    stale = (f"**The sheet is {(end - snap).days} days older than the sales data** (sales run to {end:%d %b %Y}): the "
             f"{sc['sold_since_snapshot'].sum():,.0f} Amazon units these SKUs sold after the snapshot are taken off its stock (floored at 0), so "
             "**Available** and everything measured on it are estimates as of the last sales date. Restocking since the snapshot is not known and "
             "sales on the other marketplaces are not taken off; update `Outsource.xlsx` for exact figures. ") if snap < end else ""
    caption = (f"Stock snapshot of **{snap:%d %b %Y}** against demand. **Ready** = finished stock in hand; **virtual** = quantity kept available to sell "
               f"(it can exceed ready when the maker holds or can supply more); cover is measured on the larger of the two. " + stale +
               f"Demand from {max(snap, end):%d %b %Y} on is the product-level forecast. Stock already at Amazon fulfilment "
               f"centres is not on the sheet. Lead time assumed: {cfg.OUTSOURCE_LEAD_WEEKS} weeks; reorder covers lead time + {cfg.OUTSOURCE_REVIEW_WEEKS} weeks. "
               + ("Category filter applied. " if cats else "") + "Place and period filters do not apply to stock.")

    # Stock health
    ss = SRC.status_summary(sc)
    health = {"status": to_table(ss.reset_index().astype({"status": str}), {"fc_12w_festive": "Forecast 12 wk (festive)", "units_8w": "Sold last 8 wk"}).model_dump(),
              "category": to_table(SRC.by_category(sc).reset_index(), LABELS, FORMATS).model_dump()}

    # Reorder list
    reorder = {"title": f"Selling SKUs short of cover ({len(at_risk)})", "success": None, "metrics": [], "table": None,
               "caption": (f"Reorder = forecast demand over the lead time ({cfg.OUTSOURCE_LEAD_WEEKS} weeks) plus {cfg.OUTSOURCE_REVIEW_WEEKS} weeks, minus what is "
                           "available. Per-product forecasts are rough (about 70% weekly error in backtests), so read the quantities as order-of-magnitude "
                           "and the ranking as the message. Where sales stopped before the data ends while the SKU was still selling, the forecast reads "
                           "that as no demand, so the rate of its last selling weeks is used instead (see *Demand basis*). An 'Out of stock' SKU may still "
                           "have units at Amazon.")}
    if at_risk.empty:
        reorder["success"] = "Every selling SKU is covered beyond the lead time."
    else:
        reorder["metrics"] = [m.model_dump() for m in (
            Metric(label="Demand at risk, next 12 wks", value=f"{at_risk['fc_12w_festive'].sum():,.0f} units"),
            Metric(label="Available for it", value=f"{at_risk['available'].sum():,.0f} units"),
            Metric(label="To reorder (festive / baseline)", value=f"{at_risk['reorder_festive'].sum():,.0f} / {at_risk['reorder_baseline'].sum():,.0f}"))]
        reorder["table"] = _stock_table(at_risk.sort_values(["status", "fc_12w_festive"], ascending=[True, False]), SHOW)

    # Overstock & idle
    idle = {"title": f"Stock that is not moving ({len(slow)} SKUs, {slow['available'].sum():,.0f} units)", "success": None, "overstock": None, "idle": None, "table": None,
            "caption": ("Overstock is judged against the forecast, which for a slow product is small and uncertain: a SKU that sells 2 a week with 80 in "
                        "hand shows 40 weeks of cover. Idle SKUs with a listing are candidates to reprice, bundle or relist; those with no sales at all "
                        "in the data may simply not be listed on Amazon.")}
    if slow.empty:
        idle["success"] = "No overstocked or idle SKUs."
    else:
        for key, status in (("overstock", "Overstock"), ("idle", "Idle stock")):
            g = sc[sc["status"] == status].groupby("category")["available"].sum().sort_values(ascending=False)
            idle[key] = to_table(g.reset_index(), {"available": "Units available"}, {"available": "int"}).model_dump() if len(g) else None
        idle["table"] = _stock_table(slow.sort_values("available", ascending=False),
                                     [c for c in SHOW if not c.startswith("reorder") and c != "stockout_date"] + ["last_sale"])

    # Ready vs virtual
    rel = np.select([(sc["ready"] == 0) & (sc["virtual"] == 0), sc["ready"] == sc["virtual"], (sc["ready"] == 0) & (sc["virtual"] > 0),
                     (sc["virtual"] == 0) & (sc["ready"] > 0), sc["virtual"] > sc["ready"]],
                    ["Both zero", "Virtual = ready", "Virtual only (nothing in hand)", "Ready only (virtual is 0)", "Virtual above ready"], "Virtual below ready")
    rt = sc.assign(relation=rel).groupby("relation").agg(skus=("sku", "size"), ready=("ready", "sum"), virtual=("virtual", "sum"),
                                                         units_8w=("units_8w", "sum"), fc_12w_festive=("fc_12w_festive", "sum")).sort_values("skus", ascending=False)
    dep = sc[(sc["virtual"] > sc["ready"]) & (sc["fc_12w_festive"] > sc["ready"])].copy()
    dep["demand_beyond_ready"] = (dep[["fc_12w_festive", "virtual"]].min(axis=1) - dep["ready"]).clip(lower=0).round(0)
    unl = sc[(sc["virtual"] == 0) & (sc["ready"] > 0)]
    ready_virtual = {
        "relation": to_table(rt.reset_index(), {"fc_12w_festive": "Forecast 12 wk (festive)", "units_8w": "Sold last 8 wk"}).model_dump(),
        "dep_title": f"Demand that depends on the maker ({len(dep)} SKUs, {dep['demand_beyond_ready'].sum():,.0f} units)",
        "dep": _stock_table(dep.sort_values("demand_beyond_ready", ascending=False),
                            ["sku", "category", "ready", "virtual", "demand_beyond_ready", "fc_12w_festive", "cover_weeks_ready_only", "cover_weeks", "status", "title"]),
        "unl_title": f"Stock in hand that is not offered ({len(unl)} SKUs, {unl['ready'].sum():,.0f} units)",
        "unl": _stock_table(unl.sort_values("ready", ascending=False), ["sku", "category", "ready", "virtual", "units_8w", "units_year", "last_sale", "match", "title"]),
        "caption": ("Reading used here: ready is physical finished stock, virtual is the quantity the business keeps available to sell. If virtual is "
                    "instead *extra* stock on top of ready, set `OUTSOURCE_AVAILABLE=sum` in `.env` and cover will be measured on ready + virtual."),
    }

    # In-house vs outsourced (follows every sidebar filter)
    wk = A.weekly_matrix(D, "sourcing").T
    order = [x for x in (SRC.IN_HOUSE, SRC.OUTSOURCED, SRC.UNCLASSIFIED, SRC.BOTH) if x in wk.columns]
    colors = dict(zip(order, ["series0", "series1", "muted", "series3"]))
    mo = D.pivot_table(index="sourcing", columns="month", values="quantity", aggfunc="sum", fill_value=0)
    mo.columns = [pd.Period(c).strftime("%b %y") for c in mo.columns]
    sourcing = {
        "lines": lines_payload(wk[order], colors),
        "share": to_table(share.reset_index(), {"outsourced_%": "Outsourced %"}, {"outsourced_%": "dec1"}).model_dump(),
        "months": to_table(mo.reset_index(), {c: c for c in mo.columns}, {c: "int" for c in mo.columns}).model_dump(),
        "caption": ("Use the **Sourcing** filter in the sidebar to see any other page (geography, season, lifecycle, forecast) for outsourced or "
                    "in-house products only. This tab follows all sidebar filters."),
    }

    # Mapping & sheet
    mt = om["match"].value_counts().rename("skus").to_frame()
    mt["ready"], mt["virtual"] = om.groupby("match")["ready"].sum(), om.groupby("match")["virtual"].sum()
    pc = ps.assign(units=ps["asin"].map(D_ALL.groupby("asin")["quantity"].sum()).fillna(0))
    pc["basis"] = pc["sourcing_basis"].str.replace(r" \(SKU prefix .*\)", "", regex=True)
    loose = om[om["match"] == "same SKU, different punctuation"]
    nos = om[om["asin"].isna()]
    both = ps[ps["sourcing"] == SRC.BOTH]
    dis = ps[ps["sheet_sourcing"].notna() & (ps["sheet_sourcing"] != ps["sourcing"])] if "sheet_sourcing" in ps.columns else ps.iloc[0:0]
    dis = dis.assign(units_year=dis["asin"].map(D_ALL.groupby("asin")["quantity"].sum()).fillna(0)).sort_values("units_year", ascending=False)
    unc = ps[ps["sourcing"] == SRC.UNCLASSIFIED].assign(units_year=lambda t: t["asin"].map(D_ALL.groupby("asin")["quantity"].sum()).fillna(0))
    unc = unc.groupby("prefix").agg(products=("asin", "size"), units_year=("units_year", "sum"), category=("category", lambda x: x.mode().iloc[0]),
                                    example=("main_sku", "first")).sort_values("units_year", ascending=False)
    hist = SRC.load_history()
    ch = SRC.stock_changes(hist)
    mapping = {
        "match": to_table(mt.reset_index()).model_dump(),
        "classified": to_table(pc.groupby(["sourcing", "basis"]).agg(products=("asin", "size"), units_year=("units", "sum")).reset_index()).model_dump(),
        "loose_title": f"Matched after ignoring punctuation ({len(loose)}) - worth aligning the sheet's spelling with Seller Central",
        "loose": to_table(loose[["sku", "sold_as", "asin", "ready", "virtual"]].rename(columns={"sku": "sku_in_sheet", "sold_as": "sku_on_amazon"})).model_dump() if len(loose) else None,
        "nos_title": f"Sheet SKUs with no sales in the data ({len(nos)}, {SRC.available(nos).sum():,.0f} units available)",
        "nos": to_table(nos[["sku", "prefix", "ready", "virtual"]].sort_values("virtual", ascending=False)).model_dump(),
        "both_title": f"On both sheets ({len(both)}) - made in-house or bought in?",
        "both": to_table(both[["main_sku", "asin", "category"]]).model_dump() if len(both) else None,
        "dis_title": (f"Sheets and SKU master disagree ({len(dis)} products, {dis['units_year'].sum():,.0f} units): the SKU master's Sourcing "
                      "column is used; worth correcting the sheet") if len(dis) else None,
        "dis": to_table(dis[["main_sku", "asin", "category", "sheet_sourcing", "sourcing", "units_year"]],
                        {"sheet_sourcing": "Sheets say", "sourcing": "SKU master says (used)"}).model_dump() if len(dis) else None,
        "unc_title": f"Ranges on neither sheet ({int(unc['products'].sum())} products, {unc['units_year'].sum():,.0f} units in the year)",
        "unc": to_table(unc.reset_index().rename(columns={"prefix": "sku_range"})).model_dump(),
        "changes_title": (f"Stock change since the previous snapshot ({pd.Timestamp(ch.attrs['from']):%d %b} to {pd.Timestamp(ch.attrs['to']):%d %b %Y})"
                          if len(ch) else None),
        "changes": to_table(ch.reset_index()).model_dump() if len(ch) else None,
        "caption": (f"Snapshots kept: {hist['snapshot'].nunique()}. Each time the workbook is updated and `python -m demand.ingest` is run, the new "
                    "stock is added to the history, so stock movement and sell-through build up over time."),
    }
    return {"empty": False, "metrics": [m.model_dump() for m in metrics], "caption": caption,
            "key_points": INS.outsource(sc, share, cfg.OUTSOURCE_LEAD_WEEKS),
            "health": health, "reorder": reorder, "idle": idle, "ready_virtual": ready_virtual, "sourcing": sourcing, "mapping": mapping,
            "_brief": {"key": "outsource",
                       "tables": {"stock by status": SRC.status_summary(sc), "stock by category": SRC.by_category(sc),
                                  "at-risk SKUs (top 25 by forecast)": at_risk.sort_values("fc_12w_festive", ascending=False)[SHOW[:-1]].head(25).astype({"status": str}),
                                  "overstock and idle (top 20 by stock)": slow.sort_values("available", ascending=False)[SHOW[:-1]].head(20).astype({"status": str}),
                                  "units by category and sourcing": share},
                       "focus": ("Explain the outsourced stock position: what will run out and when, what is over-bought, what to reorder first, and how much of "
                                 "the conclusion rests on the forecast and on the reading of 'virtual quantity'.")}}


def reorder_csv(store, cats: tuple) -> pd.DataFrame:
    sc = _sc(store, cats)
    at_risk = sc[sc["status"].isin(["Out of stock", "Critical", "Reorder now"])]
    return at_risk[_show(sc)]


def stock_csv(store, cats: tuple) -> pd.DataFrame:
    return _sc(store, cats).astype({"status": str})
