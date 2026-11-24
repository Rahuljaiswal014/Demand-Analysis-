"""The month datasets (app.py `monthly_datasets`, `monthly_workbook`), moved verbatim. Used by the Fabric page's "By month" tab
and by the Monthly reports page. Month views ignore the period filter (the month picker replaces it) but keep every other filter."""
from __future__ import annotations

import io

import pandas as pd

from demand import config as cfg
from demand import fabric as FB
from demand import marketplace as MP

from ..cache import cached
from ..filters import Filters
from .shared import fabric_demand, fabric_map, stock_cover

ALL_MONTHS = "All months"
NO_CODE = "(no code: size rule)"               # short label for products the fabric sheet does not list, in the monthly tables
ORDER_LINE_COLS = ["date", "order_id", "sku", "main_sku", "asin", "product_name", "category", "family", "quantity", "unit_price", "revenue",
                   "state", "district", "city", "pin", "region", "fulfillment", "order_status", "sourcing"]


def filters_no_period(filt_nf: tuple) -> Filters:
    cats, regions, states, dists, srcs = filt_nf
    return Filters(categories=list(cats), regions=list(regions), states=list(states), districts=list(dists), sourcing=list(srcs))


def months(store, filt_nf: tuple) -> list[str]:
    """app.py MONTHS: months of Amazon demand under the non-period filters."""
    return sorted(filters_no_period(filt_nf).demand_all_months(store)["month"].unique())


def month_name(m: str) -> str:
    return ALL_MONTHS if m == ALL_MONTHS else pd.Period(m).strftime("%B %Y")


def month_tag(m: str) -> str:
    """File-name friendly: 2026-09, or all-months."""
    return "all-months" if m == ALL_MONTHS else m


@cached
def monthly_datasets(store, filt_nf: tuple, month: str, mkts: tuple = (MP.AMAZON,)) -> dict:
    """Every dataset the tool can hand out for one month (or all months): name -> DataFrame."""
    f = filters_no_period(filt_nf)
    D_M = f.demand_all_months(store)
    MP_M = f.marketplace_all_months(store)
    d = D_M if month == ALL_MONTHS else D_M[D_M["month"] == month]
    by_m = ["month"] if month == ALL_MONTHS else []
    title = store.titles
    out = {}
    out["Order lines"] = d[[c for c in ORDER_LINE_COLS if c in d.columns]].sort_values("date")
    sku = d.groupby(by_m + ["main_sku"]).agg(units=("quantity", "sum"), revenue=("revenue", "sum"), orders=("order_id", "nunique"),
                                             category=("category", "first"), asin=("asin", "first")).reset_index()
    sku["title"] = sku["asin"].map(title).str[:80]
    out["Sales by SKU"] = sku.sort_values(by_m + ["units"], ascending=[True] * len(by_m) + [False])
    out["Sales by SKU and state"] = (d.groupby(by_m + ["main_sku", "state"]).agg(units=("quantity", "sum"), revenue=("revenue", "sum")).reset_index()
                                      .sort_values(by_m + ["units"], ascending=[True] * len(by_m) + [False]))
    for name, col in (("Sales by category", "category"), ("Sales by state", "state"), ("Sales by district", "district"), ("Sales by region", "region")):
        g = d.groupby(by_m + [col]).agg(units=("quantity", "sum"), revenue=("revenue", "sum"), orders=("order_id", "nunique"),
                                        products=("asin", "nunique")).reset_index()
        g["unit_share_pct"] = (g["units"] / g.groupby(by_m)["units"].transform("sum") * 100).round(2) if by_m else (g["units"] / g["units"].sum() * 100).round(2)
        out[name] = g.sort_values(by_m + ["units"], ascending=[True] * len(by_m) + [False])
    out["Daily units"] = d.groupby("date").agg(units=("quantity", "sum"), revenue=("revenue", "sum"), orders=("order_id", "nunique")).reset_index()
    if cfg.FABRIC_PARQUET.exists():
        # fabric tables take in every marketplace asked for; the sales tables above stay Amazon.in
        mp_m = MP_M if month == ALL_MONTHS else MP_M[MP_M["month"] == month]
        d_f = fabric_demand(d, mp_m, mkts)
        dm = FB.with_metres(d_f, fabric_map(store))
        known = dm.dropna(subset=["metres"])
        fc = known.groupby(by_m + ["fabric_key"]).agg(metres=("metres", "sum"), units=("quantity", "sum"), products=("asin", "nunique"),
                                                      fabric_type=("fabric_type", "first"), fabric_family=("fabric_family", "first"),
                                                      colours=("colour", "nunique")).reset_index().rename(columns={"fabric_key": "fabric_code"})
        fc["metres"] = fc["metres"].round(1)
        fc["fabric_code"] = fc["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
        out["Fabric by fabric code"] = fc.sort_values(by_m + ["metres"], ascending=[True] * len(by_m) + [False])
        fs = known.groupby(by_m + ["main_sku"]).agg(fabric_code=("fabric_key", "first"), fabric_type=("fabric_type", "first"), fabric_family=("fabric_family", "first"),
                                                    colour=("colour", "first"), metres_per_unit=("metres_per_unit", "first"), units=("quantity", "sum"),
                                                    metres=("metres", "sum"), category=("category", "first"), fabric_source=("fabric_source", "first"),
                                                    asin=("asin", "first")).reset_index()
        fs["metres"] = fs["metres"].round(1)
        fs["fabric_code"] = fs["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
        fs["title"] = fs["asin"].map(title).str[:80]
        out["Fabric by SKU"] = fs.sort_values(by_m + ["metres"], ascending=[True] * len(by_m) + [False])
        if len(mkts) > 1:
            allu = dm.groupby(by_m + ["marketplace"])["quantity"].sum().rename("units_all")      # every marketplace, with or without a fabric figure yet
            fm = known.groupby(by_m + ["marketplace"]).agg(metres=("metres", "sum"), units_with_fabric_figure=("quantity", "sum"), products=("asin", "nunique"),
                                                           fabric_codes=("fabric_key", lambda s: s[~s.isin([FB.UNKNOWN, "(none)"])].nunique()))
            fm = fm.reindex(allu.index).fillna(0).join(allu).reset_index()
            fm["metres"] = fm["metres"].round(1)
            fm["units_with_fabric_figure_%"] = (fm["units_with_fabric_figure"] / fm["units_all"] * 100).round(1)
            out["Fabric by marketplace"] = fm.sort_values(by_m + ["metres"], ascending=[True] * len(by_m) + [False])
            fmc = known.pivot_table(index=by_m + ["fabric_key"], columns="marketplace", values="metres", aggfunc="sum", fill_value=0).round(1)
            fmc.insert(0, "total_metres", fmc.sum(axis=1).round(1))
            fmc = fmc.reset_index().rename(columns={"fabric_key": "fabric_code"})
            fmc["fabric_code"] = fmc["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
            out["Fabric by fabric code and marketplace"] = fmc.sort_values(by_m + ["total_metres"], ascending=[True] * len(by_m) + [False])
            fms = dm.groupby(by_m + ["marketplace", "main_sku"]).agg(units=("quantity", "sum"), metres=("metres", "sum"), fabric_code=("fabric_key", "first"),
                                                                     fabric_type=("fabric_type", "first"), fabric_family=("fabric_family", "first"), colour=("colour", "first"),
                                                                     metres_per_unit=("metres_per_unit", "first"), category=("category", "first"),
                                                                     fabric_source=("fabric_source", "first"), asin=("asin", "first")).reset_index()
            fms["metres"] = fms["metres"].round(1)
            fms["fabric_code"] = fms["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
            fms["title"] = fms["asin"].map(title).astype(str).str[:80]
            out["Fabric by marketplace and SKU"] = fms.sort_values(by_m + ["marketplace", "metres"], ascending=[True] * len(by_m) + [True, False])
        piv = FB.with_metres(fabric_demand(D_M, MP_M, mkts), fabric_map(store)).dropna(subset=["metres"]).pivot_table(
            index="fabric_key", columns="month", values="metres", aggfunc="sum", fill_value=0).round(0)
        piv.insert(0, "total_metres", piv.sum(axis=1))
        piv = piv.sort_values("total_metres", ascending=False).reset_index().rename(columns={"fabric_key": "fabric_code"})
        piv["fabric_code"] = piv["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
        out["Fabric by fabric code and month"] = piv
    products = store.products
    prod = products[products["asin"].isin(d["asin"].unique())][["asin", "main_sku", "title", "category", "family", "first_sale", "last_sale"]].copy()
    prod["units_in_period"] = prod["asin"].map(d.groupby("asin")["quantity"].sum()).fillna(0).astype(int)
    out["Products sold"] = prod.sort_values("units_in_period", ascending=False)
    if cfg.OUTSOURCE_PARQUET.exists():
        out["Outsourced stock (latest snapshot)"] = stock_cover(store)
    return out


@cached
def monthly_workbook(store, filt_nf: tuple, month: str, mkts: tuple = (MP.AMAZON,)) -> bytes:
    """One workbook with every dataset for the month. For all months the order lines are left out (hundreds of thousands of rows)."""
    ds = monthly_datasets(store, filt_nf, month, mkts)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in ds.items():
            if month == ALL_MONTHS and name == "Order lines":
                continue
            frame = df.copy()
            for c in frame.columns:
                if pd.api.types.is_datetime64_any_dtype(frame[c]):          # Excel cells cannot carry a time zone
                    frame[c] = pd.to_datetime(frame[c]).dt.tz_localize(None)
            frame.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    return buf.getvalue()
