"""The universal SKU master ("SKU Master*.xlsx" / "SKU_Master*.xlsx"): HomeMonde's own list of every product.

One row per marketplace listing on the tabs "Active SKUs" and "Non-Active SKUs": the Universal SKU and its facts (category, pack,
sourcing, fabric code, fabric type / colour, status), plus the product's ID on each marketplace (Amazon SKU, Flipkart SKU, Myntra
style ID, Blinkit ID, Ajio JioCode, Nykaa SKU code, Website SKU). A universal SKU with several listings has several rows; its facts
are the same on every row.

Read into two tables:
  sku_universal.parquet  one row per universal SKU with its facts (fabric_code is NA where the sheet gives a placeholder such as
                         'Not available', or two codes at once)
  sku_master.parquet     every name a product is known by -> its universal SKU (columns alias, base_sku, channel), the table the
                         marketplace lines and the fabric join route through. Names the universal master does not carry keep the
                         route the older "Master SKU Sheet" gave them (channel 'old master sheet'), so no sale loses its mapping.

This sheet is the business's reference for fabric codes: a product the fabric consumption sheet does not list takes its code
from here (fabric.py, `SKU master: ...` sources). Metres still come only from the fabric consumption sheet (its rows, or its size rule).
"""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg

PATTERNS = ("SKU Master*.xls*", "SKU_Master*.xls*")
FOLDERS = lambda: (cfg.RAW_DIR, cfg.ROOT / "Skumapping", cfg.ROOT)
TABS = ("Active SKUs", "Non-Active SKUs")
CHANNELS = {"Amazon SKU": "Amazon", "Flipkart SKU": "Flipkart", "Myntra Style ID": "Myntra style ID", "Blinkit ID": "Blinkit ID",
            "Ajio JioCode": "Ajio JioCode", "Nykaa SKU Code": "Nykaa", "Website SKU": "Website"}
STATUS = {"Amazon SKU": "Amazon Status", "Flipkart SKU": "Flipkart Status", "Myntra Style ID": "Myntra Status", "Blinkit ID": "Blinkit Status",
          "Ajio JioCode": "Ajio Status", "Nykaa SKU Code": "Nykaa Status", "Website SKU": "Website Status"}
FACT_COLS = {"Universal SKU": "universal_sku", "Category": "category", "Pack": "pack", "Sourcing (Manufacturing / Outsourcing)": "sourcing",
             "Fabric Code (Proqura)": "fabric_code_sheet", "Fabric Type": "fabric_type", "Fabric Colour": "fabric_colour",
             "Fabric Code Source": "code_source", "SKU Status (Active / Non-Active)": "status", "Continue / Discontinue": "continue",
             "Status Check": "status_check", "Review Note": "review_note", "Tally Item Name": "tally_item", "Tally HSN Code": "hsn"}
UNIVERSAL_COLS = list(FACT_COLS.values()) + ["pieces", "fabric_code"] + [c for c in CHANNELS.values()] + ["bundle_name", "components"]
BUNDLE_TAB = "Bundle Combos"
BUNDLE_CODE_SOURCE = "Bundle (codes of its components)"


def _bundle_rows(b: pd.DataFrame) -> pd.DataFrame:
    """The Bundle Combos tab in the shape of the SKU tabs: the bundle SKU is its universal SKU, with its listing IDs. A bundle holds
    up to three components, each with its own fabric code, so it carries no single fabric code: the components and their codes are
    kept as text ('HMFT-8002-AQBL-78x78 (FAB-0043) + ...') and the fabric cell says it is a bundle."""
    b = b.copy()
    b.columns = [str(c).strip() for c in b.columns]
    placeholder = {"-", "Not in bundle list", "nan", ""}
    comps, codes = [], []
    for _, r in b.iterrows():
        parts, cs = [], []
        for k in (1, 2, 3):
            sku, code = str(r.get(f"Component {k} SKU", "")).strip(), str(r.get(f"Component {k} Fabric Code", "")).strip()
            if sku not in placeholder:
                parts.append(f"{sku} ({code})" if code not in placeholder else sku)
                if code.upper().startswith("FAB-"):
                    cs.append(code)
        comps.append(" + ".join(parts) if parts else None)
        codes.append("Bundle: " + " + ".join(cs) if cs else "Bundle: no component codes")
    out = pd.DataFrame({"Universal SKU": b["Bundle SKU"], "Category": b["Category"], "Pack": b["Pack"],
                        "Sourcing (Manufacturing / Outsourcing)": pd.NA, "Fabric Code (Proqura)": codes, "Fabric Type": pd.NA, "Fabric Colour": pd.NA,
                        "Fabric Code Source": BUNDLE_CODE_SOURCE, "Tally Item Name": b.get("Tally Item Name (Component 1)"),
                        "Tally HSN Code": b.get("Tally HSN Code (Component 1)"), "_bundle_name": b.get("Bundle Name"), "_components": comps})
    for c in ["SKU Status (Active / Non-Active)", "Continue / Discontinue", "Status Check", "Review Note"] + list(CHANNELS) + list(STATUS.values()):
        out[c] = b[c] if c in b.columns else pd.NA
    return out
CHANNEL_RANK = {"universal": 0, "Amazon": 1, "Flipkart": 2, "Website": 3, "Nykaa": 4, "Ajio JioCode": 5, "Blinkit ID": 6, "Myntra style ID": 7,
                "old master sheet": 8}


def norm(s: pd.Series) -> pd.Series:
    """SKU text as the tool keys it (marketplace._norm): trimmed, upper case, no inner spaces; '-' and blanks become NA."""
    out = s.astype("string").str.strip().str.upper().str.replace(r"\s+", "", regex=True)
    out = out.str.replace(r"\.0$", "", regex=True)                       # an ID Excel stored as a number: '34461178.0'
    return out.mask(out.isin(["", "-", "NAN", "NONE", "NA", "N/A"]))


def fabric_code(s: pd.Series) -> pd.Series:
    """The sheet's fabric code cell as a code the tool uses: 'FAB-539' -> 'FAB-0539' (as the old list's codes are padded);
    placeholders ('Not available', 'Outsourced - no fabric code') and cells naming two codes become NA."""
    c = s.astype("string").str.upper().str.replace(r"\s+", "", regex=True)
    ok = c.str.fullmatch(r"FAB-\d{1,4}").fillna(False)
    return ("FAB-" + c.str.extract(r"(\d+)$")[0].str.zfill(4)).where(ok)


def find() -> Path | None:
    """The newest universal SKU master (by modification time) in data/raw, the Skumapping folder or the project root."""
    hits = [p for folder in FOLDERS() if folder.exists() for pat in PATTERNS for p in folder.glob(pat) if not p.name.startswith("~$")]
    return max(hits, key=lambda p: p.stat().st_mtime) if hits else None


def sync_copy(log=print) -> Path | None:
    """A newer master dropped in the Skumapping folder or the project root is copied to data/raw/SKU Master.xlsx, the copy the tool
    keeps (and a hosted deploy ships). Returns the copy the tool reads."""
    src = find()
    if src is None:
        return None
    dest = cfg.RAW_DIR / "SKU Master.xlsx"
    if src.resolve() != dest.resolve():
        if not dest.exists() or src.stat().st_mtime > dest.stat().st_mtime:
            if not dest.exists() or src.read_bytes() != dest.read_bytes():
                shutil.copy2(src, dest)
                log(f"SKU master: {src.name} copied to {dest.relative_to(cfg.ROOT).as_posix()}")
    return dest


def read(path: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(universal SKUs, aliases, notes). Aliases: one row per (alias, universal_sku, channel, listing_status); an ID the sheet gives
    to more than one universal SKU (one Myntra style ID for three curtain lengths) cannot route a sale and is kept out, listed in notes."""
    from .ingest import _copy_locked
    try:
        xl = pd.ExcelFile(path)
    except PermissionError:
        xl = pd.ExcelFile(_copy_locked(path, Path(tempfile.mkdtemp())))
    tabs = [t for t in xl.sheet_names if t.strip() in TABS]
    if not tabs:
        raise ValueError(f"{path.name}: no 'Active SKUs' / 'Non-Active SKUs' tab")
    rows = pd.concat([xl.parse(t, dtype=str) for t in tabs], ignore_index=True)
    rows.columns = [str(c).strip() for c in rows.columns]
    missing = [c for c in list(FACT_COLS) + list(CHANNELS) if c not in rows.columns]
    if missing:
        raise ValueError(f"{path.name}: columns not found: {missing}")
    n_product_rows = len(rows)
    bundle_tab = next((t for t in xl.sheet_names if t.strip() == BUNDLE_TAB), None)
    if bundle_tab:
        rows = pd.concat([rows, _bundle_rows(xl.parse(bundle_tab, dtype=str))], ignore_index=True)
    rows["_u"] = norm(rows["Universal SKU"])
    rows = rows[rows["_u"].notna()]
    u = rows.drop_duplicates("_u").rename(columns=FACT_COLS)[list(FACT_COLS.values())].reset_index(drop=True)
    u["universal_sku"] = norm(u["universal_sku"])
    for c in [c for c in FACT_COLS.values() if c != "universal_sku"]:
        u[c] = u[c].astype("string").str.strip()
    u["pieces"] = pd.to_numeric(u["pack"].str.extract(r"(\d+)")[0], errors="coerce")
    u["fabric_code"] = fabric_code(u["fabric_code_sheet"])
    extra = rows.drop_duplicates("_u").set_index("_u")
    u["bundle_name"] = u["universal_sku"].map(extra["_bundle_name"]) if "_bundle_name" in extra.columns else pd.NA
    u["components"] = u["universal_sku"].map(extra["_components"]) if "_components" in extra.columns else pd.NA
    # each listing ID per marketplace, all of them, as one text cell ('A, B') for display
    for col, ch in CHANNELS.items():
        ids = rows.assign(_id=norm(rows[col])).dropna(subset=["_id"]).groupby("_u")["_id"].agg(lambda s: ", ".join(dict.fromkeys(s)))
        u[ch] = u["universal_sku"].map(ids)
    al = [pd.DataFrame({"alias": rows["_u"], "universal_sku": rows["_u"], "channel": "universal", "listing_status": rows["SKU Status (Active / Non-Active)"]})]
    for col, ch in CHANNELS.items():
        al.append(pd.DataFrame({"alias": norm(rows[col]), "universal_sku": rows["_u"], "channel": ch, "listing_status": rows[STATUS[col]]}))
    al = pd.concat(al, ignore_index=True).dropna(subset=["alias"]).drop_duplicates(["alias", "universal_sku", "channel"])
    # a universal SKU is always its own alias; another universal SKU's listing ID never overrides that
    n_u = al.groupby("alias")["universal_sku"].nunique()
    is_universal = al["alias"].isin(set(u["universal_sku"]))
    own = al[is_universal & (al["alias"] == al["universal_sku"])]
    ambiguous = al[~is_universal & al["alias"].isin(n_u[n_u > 1].index)]
    clean = al[~is_universal & ~al["alias"].isin(n_u[n_u > 1].index)]
    aliases = pd.concat([own, clean], ignore_index=True)
    aliases["_r"] = aliases["channel"].map(CHANNEL_RANK)
    aliases = aliases.sort_values(["alias", "_r"]).drop(columns="_r").reset_index(drop=True)
    shadowed = al[is_universal & (al["alias"] != al["universal_sku"])]
    notes = {"name": path.name, "universal_skus": int(len(u)), "rows": int(n_product_rows),
             "bundles": int((u["code_source"] == BUNDLE_CODE_SOURCE).sum()), "aliases": int(aliases["alias"].nunique()),
             "with_fabric_code": int(u["fabric_code"].notna().sum()),
             "two_codes": u.loc[u["fabric_code_sheet"].str.contains(",", na=False), ["universal_sku", "fabric_code_sheet"]].to_dict("records"),
             "ambiguous_ids": ambiguous.groupby(["alias", "channel"])["universal_sku"].agg(lambda s: ", ".join(sorted(s))).reset_index().to_dict("records"),
             "id_is_other_universal": shadowed[["alias", "channel", "universal_sku"]].to_dict("records")}
    return u, aliases, notes


def combine(aliases: pd.DataFrame, old: pd.DataFrame) -> pd.DataFrame:
    """The alias table the tool routes by (alias, base_sku, channel): the universal master's names first; a name only the older
    Master SKU Sheet knows keeps that route, moved onto the universal SKU where the universal master knows the old base."""
    new = aliases.rename(columns={"universal_sku": "base_sku"})[["alias", "base_sku", "channel"]].drop_duplicates("alias")
    if old is None or old.empty:
        return new.reset_index(drop=True)
    to_u = new.set_index("alias")["base_sku"]
    # an old base's universal SKU: the base itself if the universal master knows it, else the one universal SKU every name the
    # older sheet lists under that base maps to (several different ones: the base stays as it was)
    grouped = old.assign(u=old["alias"].map(to_u)).dropna(subset=["u"]).groupby("base_sku")["u"].agg(["nunique", "first"])
    group_u = grouped.loc[grouped["nunique"] == 1, "first"]
    rest = old[~old["alias"].isin(to_u.index)].copy()
    rest["base_sku"] = [to_u[b] if b in to_u.index else group_u[b] if b in group_u.index else b for b in rest["base_sku"]]
    rest["channel"] = "old master sheet"
    return pd.concat([new, rest[["alias", "base_sku", "channel"]]], ignore_index=True).drop_duplicates("alias").reset_index(drop=True)


def load_universal() -> pd.DataFrame:
    if not cfg.SKU_UNIVERSAL_PARQUET.exists():
        return pd.DataFrame(columns=UNIVERSAL_COLS)
    return pd.read_parquet(cfg.SKU_UNIVERSAL_PARQUET)


def product_universal(products: pd.DataFrame, master: pd.DataFrame, universal: pd.DataFrame) -> pd.DataFrame:
    """For every product (Amazon listing or marketplace-only key): the universal SKU its names route to and how. The main SKU is
    tried first, then each alias SKU of the listing in turn; a name is looked up as written, then through the alias table."""
    out = pd.DataFrame({"asin": products["asin"].to_numpy(), "universal_sku": pd.NA, "route": pd.NA}, index=products.index)
    if universal.empty:
        return out
    uset = set(universal["universal_sku"])
    to_u = master.set_index("alias")["base_sku"] if len(master) else pd.Series(dtype="string")
    chan = master.set_index("alias")["channel"] if len(master) else pd.Series(dtype="string")
    names = (products["main_sku"].astype(str) + ", " + products["skus"].astype(str)).str.split(", ")
    for i, ns in names.items():
        for n in ns:
            k = re.sub(r"\s+", "", str(n).strip().upper())
            if k in ("", "NAN", "NONE"):
                continue
            if k in uset:
                out.at[i, "universal_sku"], out.at[i, "route"] = k, "universal SKU"
                break
            b = to_u.get(k)
            if b is not None and b in uset:
                out.at[i, "universal_sku"], out.at[i, "route"] = b, f"{chan.get(k)} ID"
                break
    return out
