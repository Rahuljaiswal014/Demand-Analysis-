"""SKU mapping page: the universal SKU master (demand/skumaster.py) as the tool uses it.

Every SKU name and marketplace ID routes to one Universal SKU; the page shows that map, looks any name or ID up, and lists what
the business should fix in the master: names that sell but are not on it, listings whose pack differs from the master's,
IDs the master gives to two universal SKUs and cells with two fabric codes. Figures cover all data loaded (every marketplace,
every month), not the filter bar: the map does not depend on a period.
"""
from __future__ import annotations

import re

import pandas as pd

from demand import fabric as FB
from demand import marketplace as MP
from demand import skumaster as SM

from ..cache import cached
from ..schemas import Metric
from ..tables import to_table
from .shared import fabric_map

TABS = ["All universal SKUs", "Sold, not on the SKU master", "Checks"]
LISTING_COLS = list(SM.CHANNELS.values())
UNAVAILABLE = {"empty": True, "message": ("No SKU master loaded. Put the SKU master workbook (`SKU Master*.xlsx`, tabs *Active SKUs* and *Non-Active SKUs*) "
                                          "in `data/raw` or the `Skumapping` folder, or upload it on the Data page, then run `python -m demand.ingest`.")}
LABELS = {"universal_sku": "Universal SKU", "fabric_code_sheet": "Fabric code (master)", "code_source": "Code source (master)",
          "continue": "Continue / Discontinue", "fabric_source": "Fabric figure in the tool", "metres_per_unit": "m / unit",
          "units": "Units sold", "units_8w": "Units, last 8 weeks", "last_sale": "Last sale", "listing_pack": "Pack on the listing",
          "master_pack": "Pack on the master", "main_sku": "Listing SKU", "asin": "Product key"}


@cached
def _units(store) -> pd.DataFrame:
    """Units per product key and marketplace, all data: Amazon demand lines and the other marketplaces' demand lines."""
    amz = store.d_all[["asin", "date", "quantity"]].assign(marketplace=MP.AMAZON)
    parts = [amz] + ([store.mp_d[["asin", "date", "quantity", "marketplace"]]] if len(store.mp_d) else [])
    return pd.concat(parts, ignore_index=True)


@cached
def _per_product(store) -> pd.DataFrame:
    """One row per product key: universal SKU, fabric facts, units (all, last 8 weeks, per marketplace), last sale."""
    pf = fabric_map(store)
    u = _units(store)
    end = u["date"].max()
    g = u.groupby("asin")
    out = pf[["asin", "main_sku", "category", "title", "pack_size", "universal_sku", "fabric_code", "fabric_source", "metres_per_unit"]].copy()
    out["units"] = out["asin"].map(g["quantity"].sum()).fillna(0).astype(int)
    out["units_8w"] = out["asin"].map(u[u["date"] > end - pd.Timedelta(weeks=8)].groupby("asin")["quantity"].sum()).fillna(0).astype(int)
    out["last_sale"] = out["asin"].map(g["date"].max())
    by_mk = u.pivot_table(index="asin", columns="marketplace", values="quantity", aggfunc="sum", fill_value=0)
    for m in by_mk.columns:
        out[f"units_{m}"] = out["asin"].map(by_mk[m]).fillna(0).astype(int)
    return out


@cached
def _universal_view(store) -> pd.DataFrame:
    u = SM.load_universal()
    if u.empty:
        return u
    pp = _per_product(store).dropna(subset=["universal_sku"])
    agg = pp.groupby("universal_sku").agg(units=("units", "sum"), units_8w=("units_8w", "sum"), last_sale=("last_sale", "max"),
                                          fabric_source=("fabric_source", lambda s: ", ".join(sorted(set(s.dropna())))),
                                          metres_per_unit=("metres_per_unit", "max"))
    v = u.merge(agg, left_on="universal_sku", right_index=True, how="left")
    v["units"] = v["units"].fillna(0).astype(int)
    v["units_8w"] = v["units_8w"].fillna(0).astype(int)
    cols = ["universal_sku", "category", "pack", "sourcing", "fabric_code_sheet", "code_source", "fabric_type", "fabric_colour", "status", "continue",
            "units", "units_8w", "last_sale", "fabric_source", "metres_per_unit"] + LISTING_COLS + ["status_check", "review_note", "tally_item", "hsn", "bundle_name", "components"]
    return v[[c for c in cols if c in v.columns]].sort_values(["units", "universal_sku"], ascending=[False, True]).reset_index(drop=True)


@cached
def _not_on_master(store) -> pd.DataFrame:
    """Products that sell under names the SKU master does not carry (neither the universal SKU nor any listing ID)."""
    pp = _per_product(store)
    n = pp[pp["universal_sku"].isna() & (pp["units"] > 0)].copy()
    mk_cols = [c for c in n.columns if c.startswith("units_") and c != "units_8w"]
    n["sold_on"] = n[mk_cols].apply(lambda r: ", ".join(c[len("units_"):] for c in mk_cols if r[c] > 0), axis=1)
    skus = store.all_products.drop_duplicates("asin").set_index("asin")["skus"]
    n["all_names"] = n["asin"].map(skus)
    cols = ["main_sku", "category", "units", "units_8w", "last_sale", "sold_on", "fabric_source", "fabric_code", "all_names", "asin", "title"]
    return n[cols].sort_values("units", ascending=False).reset_index(drop=True)


@cached
def _pack_checks(store) -> pd.DataFrame:
    """Listings whose pack (from the listing's title / SKU) differs from the Pack of the universal SKU the master maps them to.
    The tool uses the listing's pack for metres; the master should be checked."""
    u = SM.load_universal()
    if u.empty:
        return pd.DataFrame()
    pp = _per_product(store).dropna(subset=["universal_sku"])
    pp["master_pack"] = pp["universal_sku"].map(u.set_index("universal_sku")["pieces"])
    bad = pp[pp["pack_size"].notna() & pp["master_pack"].notna() & (pd.to_numeric(pp["pack_size"], errors="coerce") != pp["master_pack"])].copy()
    bad = bad.rename(columns={"pack_size": "listing_pack"})
    return bad[["main_sku", "universal_sku", "listing_pack", "master_pack", "category", "units", "fabric_source", "asin", "title"]] \
        .sort_values("units", ascending=False).reset_index(drop=True)


def _notes() -> dict:
    return (MP.info() or {}).get("universal") or {}


@cached
def page(store) -> dict:
    v = _universal_view(store)
    if v.empty:
        return UNAVAILABLE
    notes = _notes()
    master = MP.load_master()
    pp = _per_product(store)
    sold = pp[pp["units"] > 0]
    mapped_u = int(sold.loc[sold["universal_sku"].notna(), "units"].sum())
    nom = _not_on_master(store)
    packs = _pack_checks(store)
    amb = pd.DataFrame(notes.get("ambiguous_ids", []))
    two = pd.DataFrame(notes.get("two_codes", []))
    pf = fabric_map(store)
    master_coded = pf["fabric_source"].isin([FB.MASTER_RULE, FB.MASTER_NOSIZE])
    active = int((v["status"] == "Active").sum())
    metrics = [
        Metric(label="Universal SKUs", value=f"{len(v):,}", help=(f"{active:,} active, {len(v) - active:,} non-active, from {notes.get('name', 'the SKU master')}"
                     + (f"; includes {notes['bundles']:,} bundles from the Bundle Combos tab (several components, so no single fabric code)" if notes.get("bundles") else ""))),
        Metric(label="SKU names & marketplace IDs", value=f"{int((master['channel'] != 'old master sheet').sum()):,}",
               help=f"Amazon / Flipkart / website / Nykaa SKUs, Myntra style IDs, Blinkit IDs, Ajio JioCodes. Plus {int((master['channel'] == 'old master sheet').sum()):,} "
                    "names only the older Master SKU Sheet carries, kept so no sale loses its mapping."),
        Metric(label="With a fabric code", value=f"{int(SM.fabric_code(v['fabric_code_sheet']).notna().sum()):,}",
               help=f"Universal SKUs whose Fabric Code (Proqura) cell holds one code; {len(two)} more cells name two codes (see Checks)."),
        Metric(label="Units sold on a universal SKU", value=f"{mapped_u / max(int(sold['units'].sum()), 1) * 100:.1f}%",
               help=f"{mapped_u:,} of {int(sold['units'].sum()):,} units, every marketplace, all data loaded"),
        Metric(label="Products coded by the SKU master", value=f"{int(master_coded.sum()):,}",
               help="Products the fabric consumption sheet does not list that take their fabric code from the SKU master (metres by the sheet's size rule where the size is known)."),
    ]
    checks = []
    if len(packs):
        checks.append({"title": f"Pack on the listing differs from the master ({len(packs):,} listings)",
                       "note": ("The master maps these listings to a universal SKU with another Pack (often a '1 Piece' listing merged into a 'Pack of 2' "
                                "universal SKU). The tool counts metres by the listing's own pack; check the master."),
                       "table": to_table(packs, LABELS, {"listing_pack": "int", "master_pack": "int"}).model_dump(), "csv": "packs"})
    if len(amb):
        checks.append({"title": f"One ID under more than one universal SKU ({len(amb)})",
                       "note": "A sale under such an ID cannot be told apart, so the tool does not route it by this ID. Give each universal SKU its own ID.",
                       "table": to_table(amb.rename(columns={"universal_sku": "universal_skus"}), {"alias": "ID", "universal_skus": "Universal SKUs"}).model_dump(), "csv": None})
    if len(two):
        checks.append({"title": f"Two fabric codes in one cell ({len(two)})",
                       "note": "The tool cannot pick one, so these universal SKUs count as having no code from the master.",
                       "table": to_table(two, LABELS).model_dump(), "csv": None})
    disagree = _sheet_disagreements(store)
    checks.append({"title": f"Fabric code on the master vs the fabric consumption sheet ({len(disagree)} differ)",
                   "note": ("Every SKU on both: the same code." if disagree.empty else
                            "The fabric consumption sheet's row is used for these SKUs (it carries the metres); check which code is right."),
                   "table": to_table(disagree, LABELS).model_dump() if len(disagree) else None, "csv": None})
    caption = (f"The SKU master (`{notes.get('name', '')}`) is the tool's map of every product: each SKU name and marketplace ID points to one "
               "Universal SKU. Marketplace sales are routed through it to the Amazon listing of the same product, and a product the fabric consumption "
               "sheet does not list takes its fabric code from it (metres still come only from the fabric consumption sheet: its row, or its size rule). "
               "Products bought in finished (Sourcing = Outsourcing) consume no in-house fabric even where the master names a code. "
               "Units cover every marketplace and all data loaded, whatever the filter bar says.")
    return {"empty": False, "metrics": [m.model_dump() for m in metrics], "caption": caption, "tabs": TABS,
            "universal": to_table(v, LABELS | {c: c for c in LISTING_COLS}, {"units": "int", "units_8w": "int", "metres_per_unit": "dec2", "last_sale": "dmy"}).model_dump(),
            "not_on_master_title": f"Products that sell under names the SKU master does not carry ({len(nom):,}, {int(nom['units'].sum()) if len(nom) else 0:,} units)",
            "not_on_master": to_table(nom, LABELS | {"sold_on": "Sold on", "all_names": "All SKU names"},
                                      {"units": "int", "units_8w": "int", "metres_per_unit": "dec2", "last_sale": "dmy"}).model_dump(),
            "not_on_master_note": ("Add these names to the SKU master (as the universal SKU, or as a marketplace SKU of an existing one) and run "
                                   "`python -m demand.ingest`; they then share that universal SKU's fabric code."),
            "checks": checks}


@cached
def _sheet_disagreements(store) -> pd.DataFrame:
    """SKUs on the fabric consumption sheet whose universal SKU carries another fabric code on the master."""
    fab = FB.load_fabric()
    u = SM.load_universal()
    if fab.empty or u.empty:
        return pd.DataFrame()
    sheet = fab[fab["row_source"] == "sheet"][["sku", "fabric_code"]].copy()
    to_u = MP.load_master().set_index("alias")["base_sku"]
    sheet["universal_sku"] = SM.norm(sheet["sku"]).map(lambda k: to_u.get(k) if pd.notna(k) else None)
    sheet["master_code"] = sheet["universal_sku"].map(u.set_index("universal_sku")["fabric_code"])
    d = sheet[sheet["master_code"].notna() & (sheet["master_code"] != sheet["fabric_code"])]
    return d.rename(columns={"sku": "sheet_sku", "fabric_code": "sheet_code"}).reset_index(drop=True)


def lookup(store, q: str) -> dict:
    """Every universal SKU a name or ID points to (exact, ignoring case and spaces), else those whose names contain the text."""
    v = _universal_view(store)
    if v.empty:
        return UNAVAILABLE
    key = re.sub(r"\s+", "", q.strip().upper())
    if len(key) < 3:
        return {"matches": [], "message": "Type at least 3 characters of a SKU or marketplace ID."}
    master = MP.load_master()
    pp = _per_product(store)
    hits = set(v.loc[v["universal_sku"] == key, "universal_sku"]) | set(master.loc[master["alias"] == key, "base_sku"])
    # an ID the master gives to several universal SKUs is not used for routing, but the lookup still shows where it is listed
    listed = v[LISTING_COLS].apply(lambda col: col.fillna("").str.split(", ").map(lambda ids: key in ids))
    shared = set(v.loc[listed.any(axis=1), "universal_sku"]) - hits
    hits |= shared
    exact = bool(hits)
    if not hits:
        hits = set(master.loc[master["alias"].str.contains(key, regex=False, na=False), "base_sku"])
    hits &= set(v["universal_sku"])
    u = SM.load_universal().set_index("universal_sku")
    names = master.groupby("base_sku")
    out = []
    for us in sorted(hits)[:25]:
        row = u.loc[us]
        listings = names.get_group(us)[["alias", "channel"]] if us in names.groups else pd.DataFrame(columns=["alias", "channel"])
        prods = pp[pp["universal_sku"] == us]
        facts = {"Category": row["category"], "Pack": row["pack"], "Sourcing": row["sourcing"], "Fabric code (master)": row["fabric_code_sheet"],
                 "Code source": row["code_source"], "Fabric": " · ".join(str(x) for x in (row["fabric_type"], row["fabric_colour"]) if pd.notna(x)),
                 "Status": f"{row['status']} · {row['continue']}", "Status check": row["status_check"]}
        out.append({"universal_sku": us, "facts": {k: (None if pd.isna(x) else str(x)) for k, x in facts.items()},
                    "listings": to_table(listings.rename(columns={"alias": "name_or_id"}), {"name_or_id": "SKU name / ID", "channel": "Where"}).model_dump(),
                    "products": to_table(prods[["main_sku", "asin", "fabric_source", "fabric_code", "metres_per_unit", "units", "units_8w", "last_sale", "title"]],
                                         LABELS, {"metres_per_unit": "dec2", "units": "int", "units_8w": "int", "last_sale": "dmy"}).model_dump()})
    unmapped = pd.DataFrame()
    if not out:
        p = store.all_products
        has = (p["main_sku"].astype(str).str.upper().str.replace(r"\s+", "", regex=True).str.contains(key, regex=False)
               | p["skus"].astype(str).str.upper().str.replace(r"\s+", "", regex=True).str.contains(key, regex=False))
        unmapped = pp[pp["asin"].isin(p.loc[has, "asin"])][["main_sku", "asin", "fabric_source", "fabric_code", "units", "last_sale", "title"]].head(50)
    msg = None if out else ("Not on the SKU master." + (" The tool sells it under these listings:" if len(unmapped) else " No sales under that name either."))
    if shared and len(hits) > 1:
        msg = (f"{q.strip()} is listed under {len(hits)} universal SKUs on the master, so a sale under it cannot be told apart: the tool does not "
               "route sales by this ID (see the Checks tab).")
    return {"matches": out, "exact": exact, "total": len(hits), "message": msg,
            "unmapped": to_table(unmapped, LABELS, {"units": "int", "last_sale": "dmy"}).model_dump() if len(unmapped) else None}


def universal_csv(store) -> pd.DataFrame:
    return _universal_view(store)


def not_on_master_csv(store) -> pd.DataFrame:
    return _not_on_master(store)


def packs_csv(store) -> pd.DataFrame:
    return _pack_checks(store)
