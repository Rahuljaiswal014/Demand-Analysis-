"""Fabric consumption page (app.py `elif page == "Fabric consumption"`), every tab moved verbatim.

The shared base (`base`) is app.py's page preamble: the marketplaces picked (MK), the stacked demand of Amazon and the other
marketplaces in the period and filters (D_F), metres per line (dm), coverage (cov) and the lines with metres (known). Each tab
function reads it and returns what that tab shows; cached per (filters, marketplaces, tab settings).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from demand import analytics as A
from demand import config as cfg
from demand import fabric as FB
from demand import insights as INS
from demand import marketplace as MP

from ..cache import cached
from ..schemas import Metric
from ..tables import to_table
from .common import EMPTY, heat_payload, lines_payload
from .monthly import NO_CODE, month_name, month_tag, monthly_datasets
from .shared import fabric_demand, fabric_map, fabric_requirement, filters_from_key, missing_skus, ml_predict

TABS = ["By fabric code", "By marketplace", "By type & family", "Over time", "Requirement (next 12 weeks)", "Long range (ML)", "By place",
        "Coverage & sheet", "SKUs without fabric data", "By month"]
NONE_CODES = [FB.UNKNOWN, "(none)"]


def marketplaces_picked(store, picked: list[str] | None) -> tuple:
    """app.py MK: the marketplaces picked, in the order of MKTS; all of them when nothing is passed."""
    if len(store.marketplaces) <= 1:
        return (MP.AMAZON,)
    if picked is None:
        return tuple(store.marketplaces)
    return tuple(m for m in store.marketplaces if m in picked)


@cached
def base(store, filt: tuple, mk: tuple) -> dict:
    f = filters_from_key(filt)
    D = f.demand(store)
    pf = fabric_map(store)
    MP_M = f.marketplace_all_months(store)
    start, end = filt[0], filt[1]
    MP_F = MP_M[MP_M["date"].between(pd.Timestamp(start), pd.Timestamp(end))] if len(MP_M) else MP_M
    D_F = fabric_demand(D, MP_F, mk)
    dm = FB.with_metres(D_F, pf)
    cov = FB.coverage(D_F, pf)
    known = dm.dropna(subset=["metres"])
    return {"D": D, "pf": pf, "dm": dm, "cov": cov, "known": known}


def _guard(store, filt: tuple, mk: tuple) -> dict | None:
    """The page's own stops, in app.py's order: no data at all, no fabric sheet, no marketplace picked, nothing with metres."""
    if filters_from_key(filt).demand(store).empty:
        return EMPTY
    if not cfg.FABRIC_PARQUET.exists():
        return {"empty": True, "message": "No fabric sheet loaded. Put `Fabric Consumption*.xlsx` in the project folder and run `python -m demand.ingest`."}
    if not mk:
        return {"empty": True, "message": "Pick at least one marketplace."}
    b = base(store, filt, mk)
    if b["known"].empty:
        dm = b["dm"]
        nosku_u = int(dm.loc[dm["asin"].astype(str).str.startswith(MP.NOSKU_KEY), "quantity"].sum()) if len(dm) else 0
        if nosku_u:
            return {"empty": True, "message": (f"{nosku_u:,} units in this selection are items the report knows by item id only, and none of them has a size and pieces (or a base SKU) in "
                                               f"`{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}` yet, so there are no metres. Fill that table in and run `python -m demand.ingest`, "
                                               "or add another marketplace to the picker.")}
        return {"empty": True, "message": "The products in this view consume no in-house fabric (outsourced, or not on the fabric sheet). Change the filters to see fabric consumption."}
    return None


@cached
def summary(store, filt: tuple, mk: tuple) -> dict:
    stop = _guard(store, filt, mk)
    if stop:
        return stop | {"marketplaces": list(store.marketplaces), "picked": list(mk)}
    b = base(store, filt, mk)
    known, cov = b["known"], b["cov"]
    total_m = known["metres"].sum()
    inferred_m = known.loc[known["fabric_source"].isin(FB.INFERRED), "metres"].sum()
    old_m = known.loc[known["fabric_source"] == FB.OLD_RULE, "metres"].sum()
    master_m = known.loc[known["fabric_source"] == FB.MASTER_RULE, "metres"].sum()
    metrics = [
        Metric(label="Fabric consumed", value=f"{total_m:,.0f} m", help="On " + ", ".join(mk) + ("" if len(mk) == 1 else
               ". The 'By marketplace' tab splits it; the sales pages of this tool stay Amazon.in.")),
        Metric(label="From the sheet", value=f"{total_m - inferred_m - old_m - master_m:,.0f} m",
               help=f"Plus {master_m:,.0f} m for products whose fabric code comes from the SKU master and {old_m:,.0f} m for products on the old SKU list: "
                    "code from that list, metres by the sheet's size rule. Those metres are booked under their fabric code in every table below."),
        Metric(label="By size rule (code unknown)", value=f"{inferred_m:,.0f} m"),
        Metric(label="Units with a fabric figure", value=f"{cov.loc['ALL', 'known_%']:.1f}%"),
        Metric(label="Fabric codes in use", value=f"{known.loc[~known['fabric_code'].isin(NONE_CODES), 'fabric_code'].nunique()}"),
    ]
    caption = ("Metres = units sold x the sheet's metres per unit (metres per piece x pieces per SKU). Products the sheet does not list get metres "
               "from its own size rule (curtain metres depend only on length; cushion, pillow and bolster covers on cover size) and are shown "
               "separately as **code unknown**; where the SKU master (or the old fabric SKU list) names their code, they count under that code. "
               "Outsourced products (see *Outsourced stock*) are bought in finished and consume no in-house fabric."
               + (" Lines from Flipkart, Myntra, the website, Ajio and Blinkit are tied to the Amazon listing of the same product through the SKU Master "
                  "sheet, so a product consumes the same metres whichever marketplace sold it." if len(store.marketplaces) > 1 else ""))
    tabs = [t for t in TABS if t != "By marketplace" or len(store.marketplaces) > 1]
    from .monthly import ALL_MONTHS, months
    return {"empty": False, "marketplaces": list(store.marketplaces), "picked": list(mk), "metrics": [m.model_dump() for m in metrics],
            "caption": caption, "key_points": INS.fabric(b["dm"], fabric_requirement(store, filt, 12, mk), cov), "tabs": tabs,
            "months": [ALL_MONTHS] + months(store, filt[2:])[::-1],
            "_brief": {"key": "fabric",
                       "tables": {"12-week fabric requirement": fabric_requirement(store, filt, 12, mk).head(25), "top fabric codes": FB.by_fabric(b["dm"]).head(20),
                                  "metres by fabric type": FB.by_fabric(b["dm"], "fabric_type"), "coverage": cov}
                                 | ({"metres by marketplace": known.groupby("marketplace")["metres"].sum().round(0).to_frame()} if len(mk) > 1 else {}),
                       "focus": ("Explain the fabric consumption picture: which fabrics matter most, what is rising or falling, what to buy for the next 12 weeks, "
                                 "and how much of the picture is missing because products are not in the sheet.")}}


# ------------------------------------------------------------------ By fabric code
@cached
def by_code(store, filt: tuple, mk: tuple) -> dict:
    b = base(store, filt, mk)
    bf = FB.by_fabric(b["dm"])
    if bf.empty:
        total_m = b["known"]["metres"].sum()
        return {"info": (f"No fabric code in this selection: all {total_m:,.0f} m are size-rule estimates (fabric code unknown). "
                         + ("Blinkit items are known by item id only; give an item a `base_sku` in the item table to book its metres under a fabric code. " if "Blinkit" in mk else "")
                         + "The *By marketplace* and *By month* tabs show these metres."), "table": None, "codes": []}
    return {"info": None, "table": to_table(bf.reset_index(), {"metres": "metres", "growth_4w_%": "4 wk growth %"},
                                            {"metres": "int", "growth_4w_%": "signed1"}).model_dump(), "codes": bf.index.tolist()}


@cached
def code_lookup(store, filt: tuple, mk: tuple, code: str) -> dict:
    b = base(store, filt, mk)
    known, D = b["known"], b["D"]
    x = known[known["fabric_code"] == code]
    if x.empty:
        return {"weekly": None, "products": None, "caption": None}
    w = A.weekly_matrix(x.assign(quantity=x["metres"], k="m"), "k").T.reindex(A.complete_weeks(D), fill_value=0)
    prods = x.groupby(["main_sku"]).agg(units=("quantity", "sum"), metres=("metres", "sum")).sort_values("metres", ascending=False).round(0)
    prods["title"] = prods.index.map(store.sku_title).astype(str).str[:60]
    caption = (f"{code}: {x['fabric_type'].iloc[0]} · {x['fabric_family'].iloc[0]} · colours: {', '.join(sorted(x['colour'].dropna().unique()))} · "
               f"{x['asin'].nunique()} products" + (f" · by marketplace: " + ", ".join(f"{m} {v:,.0f} m" for m, v in x.groupby("marketplace")["metres"].sum()
                                                                                    .sort_values(ascending=False).items()) if len(mk) > 1 else ""))
    return {"weekly": lines_payload(w.rename(columns={"m": "metres / week"})), "products": to_table(prods.reset_index()).model_dump(), "caption": caption}


# ------------------------------------------------------------------ By marketplace
def _bm(b, mk):
    known, dm = b["known"], b["dm"]
    bm = known.groupby("marketplace").agg(metres=("metres", "sum"), units_with_figure=("quantity", "sum"), products=("asin", "nunique"),
                                          fabric_codes=("fabric_code", lambda s_: s_[~s_.isin(NONE_CODES)].nunique()))
    bm = bm.reindex([m for m in mk if m in set(dm["marketplace"])]).fillna(0)
    bm["units_sold"] = dm.groupby("marketplace")["quantity"].sum().reindex(bm.index).fillna(0).astype(int)
    bm["covered_%"] = (bm["units_with_figure"] / bm["units_sold"].replace(0, np.nan) * 100).round(1)
    bm["share_of_metres_%"] = (bm["metres"] / bm["metres"].sum() * 100).round(1)
    bm["metres_per_unit"] = (bm["metres"] / bm["units_with_figure"].replace(0, np.nan)).round(2)
    return bm


@cached
def _sk_cached(store, filt: tuple, mk: tuple) -> pd.DataFrame:
    return _sk(store, base(store, filt, mk))


def _sk(store, b):
    """One row per SKU and marketplace (the downloads). pandas' "first" = the first non-blank value of the group, which is what
    app.py's `_first` lambda takes, done natively (20x faster; verified identical on every row, CSV byte for byte)."""
    dm = b["dm"]
    sk = dm.groupby(["marketplace", "main_sku"]).agg(units=("quantity", "sum"), metres=("metres", "sum"), category=("category", "first"),
                                                      fabric_code=("fabric_code", "first"), fabric_type=("fabric_type", "first"), fabric_family=("fabric_family", "first"),
                                                      colour=("colour", "first"), size=("size", "first"), metres_per_unit=("metres_per_unit", "first"),
                                                      fabric_source=("fabric_source", "first"), asin=("asin", "first")).reset_index()
    sk["metres"] = sk["metres"].round(1)
    sk["title"] = sk["asin"].map(store.titles).astype(str).str[:80]
    return sk.sort_values(["marketplace", "metres", "units"], ascending=[True, False, False])


def _items(b):
    dm = b["dm"]
    nosku = dm[dm["asin"].str.startswith(MP.NOSKU_KEY, na=False)]
    if not len(nosku):
        return None
    it = MP.items_table()
    u = nosku.groupby("asin").agg(units=("quantity", "sum"), metres=("metres", "sum"), fabric_source=("fabric_source", "first"),
                                  metres_per_unit=("metres_per_unit", "first"))
    it = it.merge(u, left_on="asin", right_index=True, how="inner").sort_values("units", ascending=False)
    it["metres"] = it["metres"].round(0)
    return it


def _pall(b, mk):
    kc = b["known"][~b["known"]["fabric_code"].isin(NONE_CODES)]
    pall = kc.pivot_table(index="fabric_code", columns="marketplace", values="metres", aggfunc="sum", fill_value=0).round(0)
    pall = pall.reindex(columns=[m for m in mk if m in pall.columns])
    pall.insert(0, "total_metres", pall.sum(axis=1))
    first = kc.drop_duplicates("fabric_code").set_index("fabric_code")
    pall.insert(0, "fabric_family", first["fabric_family"].reindex(pall.index))
    pall.insert(0, "fabric_type", first["fabric_type"].reindex(pall.index))
    return pall.sort_values("total_metres", ascending=False)


def _mapping(store, filt, mk, b):
    mp_all = store.mp_all
    scope = mp_all[mp_all["marketplace"].isin(mk) & mp_all["date"].between(pd.Timestamp(filt[0]), pd.Timestamp(filt[1]))]
    return MP.mapping_summary(scope, b["pf"]).reset_index() if len(scope) else None


ITEM_COLS = ["marketplace", "item_id", "upc", "product_name", "category", "fabric_product", "size", "pieces", "metres_per_unit", "units", "metres", "status", "basis", "base_sku"]


@cached
def by_marketplace(store, filt: tuple, mk: tuple) -> dict:
    b = base(store, filt, mk)
    known, dm = b["known"], b["dm"]
    bm = _bm(b, mk)
    sk = _sk_cached(store, filt, mk)
    it = _items(b)
    items = None
    if it is not None:
        done = it[it["metres_per_unit"].notna()]
        items = {"title": (f"Items sold without a SKU on the report · {len(it)} items, {it['units'].sum():,} units · {done['metres'].sum():,.0f} m from "
                           f"{len(done)} items with a size rule, {len(it) - len(done)} items still without metres"),
                 "table": to_table(it[ITEM_COLS], {"item_id": "Item id", "upc": "UPC", "product_name": "Item as named on the report", "fabric_product": "Sheet product",
                                                   "metres_per_unit": "m / unit", "base_sku": "Base SKU (optional)"},
                                   {"metres_per_unit": "dec2", "units": "int", "metres": "int"}).model_dump(),
                 "note": ("These lines name the item but carry no SKU the Master or fabric sheet knows, so they are read through the item table "
                          f"`{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}` instead. The tool pre-fills a size and pieces only where the item name "
                          "states them unambiguously; a name that gives two lengths (e.g. *7 Ft* and a code ending *4.5FT*) is left blank. Metres = the fabric sheet's "
                          "metres per piece for that product and size × pieces, shown as **item: size rule** with the fabric code unknown. *Size not on the fabric "
                          "sheet* means the sheet has no rule for that size. To fix any row, write the size the sheet uses (e.g. `7 Feet`, `78 x 72 Inch`) and the "
                          "pieces, or better a `base_sku`, which ties the item to that SKU's exact fabric code and metres; then run `python -m demand.ingest`.")}
    kc = known[~known["fabric_code"].isin(NONE_CODES)]
    pc = kc.pivot_table(index="fabric_code", columns="marketplace", values="metres", aggfunc="sum", fill_value=0)
    pc = pc.reindex(columns=[m for m in mk if m in pc.columns])
    pc = pc.loc[pc.sum(axis=1).sort_values(ascending=False).index[:20]]
    pt = known.pivot_table(index="marketplace", columns="fabric_type", values="metres", aggfunc="sum", fill_value=0)
    pt = pt.reindex([m for m in mk if m in pt.index])
    pcat = known.pivot_table(index="category", columns="marketplace", values="metres", aggfunc="sum", fill_value=0)
    pcat = pcat.reindex(columns=[m for m in mk if m in pcat.columns])
    pcat = (pcat.div(pcat.sum(axis=0), axis=1) * 100).round(0)
    pm = known.pivot_table(index="month", columns="marketplace", values="metres", aggfunc="sum", fill_value=0).round(0)
    pm = pm.reindex(columns=[m for m in mk if m in pm.columns])
    pm.insert(0, "total_metres", pm.sum(axis=1))
    span = dm.groupby("marketplace")["date"].agg(["min", "max"])
    ms_ = _mapping(store, filt, mk, b)
    items_info = MP.info().get("items_without_sku")
    tag = f"{filt[0]}_to_{filt[1]}"
    per = [{"marketplace": m, "skus": int((sk["marketplace"] == m).sum()), "units": float(sk.loc[sk["marketplace"] == m, "units"].sum()),
            "metres": float(sk.loc[sk["marketplace"] == m, "metres"].sum()), "filename": f"fabric_by_sku_{m.lower()}_{tag}.csv"} for m in mk]
    return {
        "summary": to_table(bm.round(0).reset_index(), {"marketplace": "Marketplace", "metres": "Metres", "units_with_figure": "Units with a fabric figure",
                                                         "units_sold": "Units sold", "covered_%": "Covered %", "share_of_metres_%": "Share of metres %",
                                                         "fabric_codes": "Fabric codes", "metres_per_unit": "m / unit"},
                            {"metres": "int", "units_with_figure": "int", "units_sold": "int", "covered_%": "dec1", "share_of_metres_%": "dec1", "metres_per_unit": "dec2"}).model_dump(),
        "summary_caption": ("Covered % = units that reached a fabric figure (sheet, SKU master or old list code, size rule or item rule). The rest are outsourced, not on either fabric "
                            "list, or (Blinkit) items whose size the item table does not give yet."),
        "per_marketplace": per, "all_filename": f"fabric_by_sku_all_marketplaces_{tag}.csv",
        "downloads_caption": ("One row per SKU and marketplace for the sidebar period and filters: units sold, metres, fabric code, type, family, colour, size, metres per "
                              "unit and where the figure came from (`fabric_source`). SKUs without a fabric figure are included with their units and `not in sheet`, so "
                              "each file is the whole marketplace, not only the covered part."),
        "items": items,
        "top_codes": heat_payload(pc.round(0)),
        "type_mix": heat_payload((pt.div(pt.sum(axis=1), axis=0) * 100).round(0)),
        "category_mix": heat_payload(pcat.loc[pcat.max(axis=1).sort_values(ascending=False).index]),
        "months": to_table(pm.reset_index(), {c: c for c in pm.columns} | {"month": "Month", "total_metres": "total_metres"},
                           {c: "int" for c in pm.columns}).model_dump(),
        "months_caption": ("Reports cover: " + "; ".join(f"{m_} {span.at[m_, 'min']:%b %Y} – {span.at[m_, 'max']:%b %Y}" for m_ in mk if m_ in span.index)
                           + ". A month before a marketplace's first report shows 0 for it, which means no report, not no sales."),
        "codes": to_table(_pall(b, mk).reset_index(), {"fabric_code": "Fabric code", "total_metres": "Total metres"} | {m: m for m in mk},
                          {"total_metres": "int"} | {m: "int" for m in mk}).model_dump(),
        "mapping": None if ms_ is None else to_table(ms_, {"marketplace": "Marketplace", "units_master_sheet": "Units: SKU in Master sheet",
                                                           "units_item_id": "Units: SKU via item id", "units_not_in_master": "Units: SKU not in Master",
                                                           "units_no_sku": "Units: no SKU on report", "units_amazon_listing": "Units tied to an Amazon listing",
                                                           "units_with_fabric_figure": "Units with a fabric figure", "fabric_figure_%": "Fabric figure %"},
                                                     {"fabric_figure_%": "dec1"}).model_dump(),
        "mapping_caption": ("A seller SKU is read through the SKU Master to its Universal SKU, then tied to the Amazon listing that sells the same product "
                            "(seller SKU, base SKU or any alias of the base), so it gets the fabric facts that listing already has; products never sold on Amazon "
                            "go through the fabric sheet by SKU and the size rule on their own. **Not in Master** = the seller SKU is used as it is. "
                            "**No SKU on report** = Blinkit, which works by item id and UPC: those items are read through the item table "
                            f"`{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}` (see the item section above)"
                            + (f"; {items_info[1]} of {items_info[0]} items are tied to a base SKU." if items_info else ".")),
    }


def marketplace_csv(store, filt: tuple, mk: tuple, which: str) -> tuple[pd.DataFrame, bool, str]:
    """The By marketplace tab's downloads: (frame, include index, filename), exactly as Streamlit writes them."""
    b = base(store, filt, mk)
    tag = f"{filt[0]}_to_{filt[1]}"
    if which == "summary":
        return _bm(b, mk).round(2), True, "fabric_by_marketplace.csv"
    if which == "all":
        return _sk_cached(store, filt, mk), False, f"fabric_by_sku_all_marketplaces_{tag}.csv"
    if which == "items":
        it = _items(b)
        return (it.drop(columns=["asin"]) if it is not None else pd.DataFrame()), False, "marketplace_items.csv"
    if which == "codes":
        return _pall(b, mk), True, "fabric_codes_by_marketplace.csv"
    if which == "mapping":
        ms_ = _mapping(store, filt, mk, b)
        return (ms_ if ms_ is not None else pd.DataFrame()), False, "marketplace_sku_matching.csv"
    if which in mk:
        sk = _sk_cached(store, filt, mk)
        return sk[sk["marketplace"] == which], False, f"fabric_by_sku_{which.lower()}_{tag}.csv"
    raise KeyError(which)


# ------------------------------------------------------------------ By type & family
@cached
def type_family(store, filt: tuple, mk: tuple) -> dict:
    dm = base(store, filt, mk)["dm"]
    fmt = {"metres": "int", "growth_4w_%": "signed1"}
    lab = {"growth_4w_%": "4 wk growth %"}
    return {"by_type": to_table(FB.by_fabric(dm, "fabric_type").reset_index(), lab, fmt).model_dump(),
            "by_family": to_table(FB.by_fabric(dm, "fabric_family").reset_index(), lab, fmt).model_dump(),
            "by_product_type": to_table(FB.by_fabric(dm, "product_type").reset_index(), lab, fmt).model_dump()}


# ------------------------------------------------------------------ Over time
def _over_time_frames(store, filt, mk, dim):
    b = base(store, filt, mk)
    dm, known = b["dm"], b["known"]
    mm = FB.monthly(dm, dim, top=None)                       # every row of the series, not only the largest
    known_k = known if dim != "fabric_code" else known[~known["fabric_code"].isin(NONE_CODES)]
    wkm = A.weekly_matrix(known_k.assign(quantity=known_k["metres"]), dim).T
    months = [pd.Period(c).strftime("%b %y") for c in mm.columns]
    mm.columns = months
    return b, mm, wkm, months


def _all_codes(store, filt, mk):
    b, mm, wkm, months = _over_time_frames(store, filt, mk, "fabric_code")
    bf = FB.by_fabric(b["dm"])
    sheet = FB.load_fabric()
    first = lambda s: s.dropna().mode().iat[0] if s.notna().any() else None
    info = sheet.groupby("fabric_code").agg(fabric_type=("fabric_type", first), fabric_family=("fabric_family", first),
                                            colours=("colour", lambda s: ", ".join(sorted(s.dropna().unique()))), skus_on_sheet=("sku", "size"))
    allc = info.join(bf[["units", "products"]]).join(mm, how="left")
    allc[["units", "products"] + months] = allc[["units", "products"] + months].fillna(0)
    allc.insert(4, "total_metres", allc[months].sum(axis=1))
    return allc, wkm, months


def _code_view(allc, months, types, families, find, order, used_only):
    view = allc
    if types:
        view = view[view["fabric_type"].isin(types)]
    if families:
        view = view[view["fabric_family"].isin(families)]
    find = (find or "").strip().upper()
    if find:
        view = view[view.index.str.upper().str.contains(find, regex=False) | view["colours"].str.upper().str.contains(find, regex=False)]
    if used_only:
        view = view[view["total_metres"] > 0]
    return (view.sort_index() if order.startswith("Fabric code") else view.sort_values(months[-1], ascending=False) if order.startswith("Latest")
            else view.sort_values(["fabric_type", "total_metres"], ascending=[True, False]) if order.startswith("Fabric type")
            else view.sort_values("total_metres", ascending=False))


@cached
def over_time(store, filt: tuple, mk: tuple, dim: str, types: tuple, families: tuple, find: str, order: str, used_only: bool) -> dict:
    if dim != "fabric_code":
        b, mm, wkm, months = _over_time_frames(store, filt, mk, dim)
        top = wkm.sum().sort_values(ascending=False).index[:8]
        mm.insert(0, "total_metres", mm.sum(axis=1))
        return {"lines": lines_payload(wkm[top], {c: f"series{i % 8}" for i, c in enumerate(top)}),
                "table": to_table(mm.reset_index(), {c: c for c in months} | {"total_metres": "Total metres"},
                                  {c: "int" for c in months} | {"total_metres": "int"}).model_dump()}
    allc, wkm, months = _all_codes(store, filt, mk)
    view = _code_view(allc, months, types, families, find, order, used_only)
    top = [c for c in view.index if c in wkm.columns and view.at[c, "total_metres"] > 0][:8] if not order.startswith("Total") else \
          [c for c in view.index if c in wkm.columns][:8]
    return {
        "types": sorted(allc["fabric_type"].dropna().unique()), "families": sorted(allc["fabric_family"].dropna().unique()),
        "orders": ["Total metres (high to low)", "Fabric code (A to Z)", f"Latest month ({months[-1]})", "Fabric type, then metres"],
        "lines": lines_payload(wkm[top], {c: f"series{i % 8}" for i, c in enumerate(top)}) if top else None,
        "lines_note": f"the first {len(top)} fabric codes of the table below (a chart of all {len(view)} would be unreadable)",
        "title": f"Metres by month, all fabric codes ({len(view)} of {len(allc)})",
        "note": (f"{view['total_metres'].sum():,.0f} m in this view · {int((view['total_metres'] > 0).sum())} codes consumed · "
                 f"{int((view['total_metres'] == 0).sum())} on the sheet with no consumption here"),
        "table": to_table(view.reset_index(), {"fabric_code": "Fabric code", "colours": "Colours", "skus_on_sheet": "SKUs on sheet", "units": "Units sold",
                                               "products": "Products sold", "total_metres": "Total metres"} | {c: c for c in months},
                          {"units": "int", "total_metres": "int"} | {c: "int" for c in months}).model_dump(),
        "caption": ("One row per fabric code on the fabric sheet, with its type, family, colours and metres consumed each month. The sidebar filters "
                    "(period, category, place, sourcing) change the metres; the filters above choose which codes are listed."),
    }


def over_time_csv(store, filt, mk, types, families, find, order, used_only) -> pd.DataFrame:
    allc, wkm, months = _all_codes(store, filt, mk)
    return _code_view(allc, months, types, families, find, order, used_only).round(0)


# ------------------------------------------------------------------ Requirement
@cached
def requirement(store, filt: tuple, mk: tuple, horizon: int) -> dict:
    req = fabric_requirement(store, filt, horizon, mk)
    skip = req.attrs.get("not_forecast", [])
    if req.empty:
        return {"info": "Need at least 16 complete weeks of history to forecast" + (f" (too little for: {', '.join(skip)})." if skip else "."), "table": None}
    coded = req[req.index != FB.UNKNOWN]
    metrics = [
        Metric(label=f"Baseline, next {horizon} wks (coded)", value=f"{coded['baseline_m'].sum():,.0f} m"),
        Metric(label="Festive scenario (coded)", value=f"{coded['festive_m'].sum():,.0f} m"),
        Metric(label="Code unknown (new ranges)", value=f"{req.loc[FB.UNKNOWN, 'festive_m'] if FB.UNKNOWN in req.index else 0:,.0f} m",
               help="Products whose metres come from the size rule because they are not in the fabric sheet yet."),
    ]
    caption = (f"Product-level weekly forecast (baseline and the Diwali-aligned festive scenario) x metres per unit. With {cfg.PRODUCTION_WEEKS} weeks "
               "of production, fabric for the festive weeks must already be in hand; treat the festive column as the upside case."
               + (" Each marketplace is forecast on its own history and the metres are added up (a *festive m* column per marketplace); "
                  "pooled, a marketplace whose reports start later would read as sudden growth." if len(req.attrs.get("marketplaces", [])) > 1 else "")
               + (f" Not forecast, too little history (under 16 complete weeks): {', '.join(skip)}; their demand comes on top of these figures."
                  if skip else ""))
    labels = {"baseline_m": "baseline m", "festive_m": "festive m", f"last_{horizon}w_actual_m": f"last {horizon} wk actual m"} | \
             {c: c.replace("festive_m_", "festive m, ") for c in req.columns if c.startswith("festive_m_")}
    return {"info": None, "metrics": [m.model_dump() for m in metrics], "caption": caption,
            "table": to_table(req.reset_index().rename(columns={"key": "fabric_code"}), labels, {c: "int" for c in labels}).model_dump()}


# ------------------------------------------------------------------ Long range (ML)
@cached
def long_range(store, filt: tuple, mk: tuple) -> dict:
    b = base(store, filt, mk)
    pred = ml_predict(store, "2027-12-31", "revert", 0.0)
    lr = FB.monthly_requirement(pred, b["D"], b["pf"])
    lr.columns = ["fabric type"] + [pd.Period(c).strftime("%b %y") for c in lr.columns[1:]]
    return {"table": to_table(lr.head(25), {c: c for c in lr.columns} | {"key": "Fabric code"}, {c: "int" for c in lr.columns[1:]}, index=True).model_dump(),
            "caption": ("Category-level ML prediction (climate normals + festival calendar, 0% growth) split across products by their last-12-week share, "
                        "then x metres per unit. The product mix inside each category is held at today's; the month-to-month shape comes from the model."
                        + (" Amazon.in only: the prediction model is trained on the Amazon order history." if len(store.marketplaces) > 1 else ""))}


# ------------------------------------------------------------------ By place
@cached
def by_place(store, filt: tuple, mk: tuple, lvl: str) -> dict:
    known = base(store, filt, mk)["known"]
    g = known[known[lvl].str.upper() != "UNKNOWN"].groupby(lvl)["metres"].sum().sort_values(ascending=False)
    no_place = [m for m in mk if m in ("Flipkart", "Ajio")] + (["Blinkit"] if "Blinkit" in mk and lvl == "district" else [])
    out = {"no_place": ("No address in the report, so left out of this tab: " + ", ".join(no_place)
                        + ". Flipkart's and Ajio's exports carry no delivery address; Blinkit gives the city and state only.") if no_place else None}
    if g.empty:
        return out | {"info": "No sales with a known place in this selection. Pick a marketplace whose report carries an address (Amazon, Myntra, the website, or Blinkit by state).",
                      "table": None, "mix": None}
    piv = known[known[lvl].isin(g.head(10).index)].pivot_table(index=lvl, columns="fabric_type", values="metres", aggfunc="sum", fill_value=0)
    return out | {"info": None, "table": to_table(g.head(15).reset_index(), formats={"metres": "int"}).model_dump(),
                  "mix": heat_payload((piv.div(piv.sum(axis=1), axis=0) * 100).round(0).loc[g.head(10).index.intersection(piv.index)])}


# ------------------------------------------------------------------ Coverage & sheet
def _missing_products(store, mk, pf):
    miss = pf[pf["fabric_source"].isin(["not in sheet", "inferred: size rule", FB.ITEM_RULE] + FB.CODE_ESTIMATED + FB.NO_SIZE)].copy()
    units_all = store.d_all.groupby("asin")["quantity"].sum()
    if len(store.mp_d):
        units_all = units_all.add(store.mp_d[store.mp_d["marketplace"].isin(mk)].groupby("asin")["quantity"].sum(), fill_value=0)
    miss["units_year"] = miss["asin"].map(units_all).fillna(0)
    return miss[miss["units_year"] > 0].sort_values("units_year", ascending=False)


@cached
def coverage(store, filt: tuple, mk: tuple) -> dict:
    b = base(store, filt, mk)
    miss = _missing_products(store, mk, b["pf"])
    fab_all = FB.load_fabric()
    fab_old = int((fab_all["row_source"] == "old list").sum())
    n_master = int(b["pf"]["fabric_source"].isin([FB.MASTER_RULE, FB.MASTER_NOSIZE]).sum())
    caption = (f"Sheet loaded: {cfg.FABRIC_PARQUET.stat().st_mtime and pd.Timestamp(cfg.FABRIC_PARQUET.stat().st_mtime, unit='s'):%d %b %Y %H:%M} · "
               f"{len(fab_all) - fab_old:,} SKUs on the sheet · {fab_old:,} more from the old fabric SKU list (code only, metres by size rule) · "
               f"{n_master:,} products coded by the SKU Master (code only, metres by size rule) · "
               f"{fab_all['fabric_code'].nunique()} fabric codes. Update a workbook and run `python -m demand.ingest` to refresh.")
    return {"coverage": to_table(b["cov"].reset_index(), formats={"known_%": "dec1"}).model_dump(),
            "missing_title": f"Products not in the sheet ({len(miss):,}) - add these to the sheet to sharpen the numbers",
            "missing": to_table(miss[["main_sku", "asin", "category", "fabric_source", "size", "pieces", "metres_per_unit", "units_year", "title"]].head(300)).model_dump(),
            "caption": caption}


def coverage_csv(store, filt, mk) -> pd.DataFrame:
    return _missing_products(store, mk, base(store, filt, mk)["pf"])


# ------------------------------------------------------------------ SKUs without fabric data
def _ms(store, cats):
    ms = missing_skus(store)
    return ms[ms["category"].isin(cats)] if cats else ms


def _ms_view(ms, cats, pris, kinds, find):
    view = ms
    if cats:
        view = view[view["category"].isin(cats)]
    if pris:
        view = view[view["priority"].isin(pris)]
    if kinds:
        view = view[view["fabric_data"].isin(kinds)]
    find = (find or "").strip().upper()
    if find:
        view = view[view["sku"].str.upper().str.contains(find, regex=False) | view["asin"].str.upper().str.contains(find, regex=False)]
    return view


MS_COLS = ["sku", "category", "fabric_data", "priority", "units_year", "units_8w", "estimated_size", "estimated_metres_per_unit", "asin", "title"]


@cached
def missing(store, filt: tuple, cats: tuple, pris: tuple, kinds: tuple, find: str) -> dict:
    ms = _ms(store, filt[2])
    total_units = store.d_all["quantity"].sum() + (store.mp_d["quantity"].sum() if len(store.mp_d) else 0)
    metrics = [
        Metric(label="SKUs without fabric data", value=f"{len(ms):,}", help="Every SKU name; a listing sold under two SKUs counts twice."
               + (" Units count sales on every marketplace loaded." if len(store.marketplaces) > 1 else "")),
        Metric(label="Listings (ASINs)", value=f"{ms['asin'].nunique():,}"),
        Metric(label="Units sold in the year", value=f"{ms['units_year'].sum():,.0f}", help=f"{ms['units_year'].sum() / max(total_units, 1) * 100:.1f}% of all units"),
        Metric(label="Selling in the last 8 weeks", value=f"{int((ms['units_8w'] > 0).sum()):,}"),
    ]
    bc = ms.groupby("category").agg(skus=("sku", "size"), units_year=("units_year", "sum")).sort_values("units_year", ascending=False)
    bp = ms.groupby(["priority", "fabric_data"]).size().unstack(fill_value=0).reindex(FB.PRIORITY, fill_value=0)
    bp = bp.rename(columns={"Estimated (no fabric code)": "Estimated"})
    bp["SKUs"] = bp.sum(axis=1)
    bp["Units (8 wk)"] = ms.groupby("priority")["units_8w"].sum().reindex(FB.PRIORITY, fill_value=0)
    br = ms.groupby("sku_range")["units_year"].sum().sort_values(ascending=False).head(8)
    view = _ms_view(ms, cats, pris, kinds, find)
    return {
        "metrics": [m.model_dump() for m in metrics],
        "by_category": to_table(bc.reset_index(), {"skus": "SKUs", "units_year": "Units"}, {"units_year": "int"}).model_dump(),
        "by_priority": to_table(bp.reset_index(), {c: str(c) for c in bp.columns} | {"priority": "Priority"}).model_dump(),
        "ranges": to_table(br.reset_index(), {"sku_range": "Range", "units_year": "Units in the year"}, {"units_year": "int"}).model_dump(),
        "categories": bc.index.tolist(), "priorities": FB.PRIORITY, "kinds": sorted(ms["fabric_data"].unique()),
        "note": (f"Showing {len(view):,} of {len(ms):,} SKUs · {view['units_year'].sum():,.0f} units in the year · "
                 f"{view['units_8w'].sum():,.0f} in the last 8 weeks"),
        "table": to_table(view[MS_COLS], {"sku": "SKU", "fabric_data": "Fabric data", "units_year": "Units (year)", "units_8w": "Units (8 wk)",
                                          "estimated_size": "Est. size", "estimated_metres_per_unit": "Est. m / unit", "asin": "ASIN"},
                          {"units_year": "int", "units_8w": "int", "estimated_metres_per_unit": "dec2"}).model_dump(),
        "caption": ("**Estimated** = the tool works out metres from the sheet's size rule (curtain length, cover size) but has no fabric code. "
                    "**No data** = no fabric figure at all. Outsourced products are left out: they are bought in finished and need no fabric data. "
                    "Add these SKUs to the fabric sheet and run `python -m demand.ingest`; they then drop off this list."),
    }


def missing_view(store, filt, cats, pris, kinds, find) -> pd.DataFrame:
    return _ms_view(_ms(store, filt[2]), cats, pris, kinds, find)


# ------------------------------------------------------------------ By month
@cached
def by_month(store, filt: tuple, mk: tuple, month: str) -> dict:
    ds = monthly_datasets(store, filt[2:], month, mk)
    if "Fabric by fabric code" not in ds:
        return {"info": "No fabric sheet loaded."}
    fc, fs, piv = ds["Fabric by fabric code"], ds["Fabric by SKU"], ds["Fabric by fabric code and month"]
    tag = month_tag(month)
    metrics = [
        Metric(label="Metres consumed", value=f"{fc['metres'].sum():,.0f} m"),
        Metric(label="Units with a fabric figure", value=f"{fc['units'].sum():,.0f}"),
        Metric(label="Fabric codes used", value=f"{fc.loc[fc['fabric_code'] != NO_CODE, 'fabric_code'].nunique():,}"),
        Metric(label="SKUs", value=f"{fs['main_sku'].nunique():,}"),
    ]
    fm = ds.get("Fabric by marketplace")
    month_cols = list(piv.columns[2:])
    return {
        "info": None, "name": month_name(month), "tag": tag, "metrics": [m.model_dump() for m in metrics],
        "marketplace_bar": None if fm is None else [{"label": k, "value": float(v)} for k, v in fm.groupby("marketplace")["metres"].sum().sort_values().items()],
        "by_marketplace": None if fm is None else to_table(fm, {"metres": "Metres", "units_with_fabric_figure": "Units with figure", "units_all": "Units sold",
                                                                "units_with_fabric_figure_%": "Covered %", "fabric_codes": "Codes"},
                                                           {"metres": "int", "units_with_fabric_figure": "int", "units_all": "int", "units_with_fabric_figure_%": "dec1"}).model_dump(),
        "by_code": to_table(fc, {"metres": "Metres", "units": "Units"}, {"metres": "int", "units": "int"}).model_dump(),
        "by_sku": to_table(fs, {"main_sku": "SKU", "metres": "Metres", "units": "Units", "metres_per_unit": "m / unit", "title": "Product"},
                           {"metres": "int", "units": "int", "metres_per_unit": "dec2"}).model_dump(),
        "grid": to_table(piv, {"fabric_code": "Fabric code", "total_metres": "Total"} | {c: pd.Period(c).strftime("%b %y") for c in month_cols},
                         {"total_metres": "int"} | {c: "int" for c in month_cols}).model_dump(),
    }


def by_month_csv(store, filt, mk, month, which) -> tuple[pd.DataFrame, str]:
    ds = monthly_datasets(store, filt[2:], month, mk)
    tag = month_tag(month)
    return {"code": (ds["Fabric by fabric code"], f"fabric_by_code_{tag}.csv"), "sku": (ds["Fabric by SKU"], f"fabric_by_sku_{tag}.csv"),
            "grid": (ds["Fabric by fabric code and month"], "fabric_by_code_and_month.csv"),
            "marketplace": (ds.get("Fabric by fabric code and marketplace", pd.DataFrame()), f"fabric_by_code_and_marketplace_{tag}.csv")}[which]
