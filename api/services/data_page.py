"""Data page (app.py `elif page == "Data"`), moved verbatim. Uploading and ingesting a new report is api/services/ingest_job.py;
the phone share card is dropped by decision."""
from __future__ import annotations

import pandas as pd

from demand import config as cfg
from demand import fabric as FB
from demand import marketplace as MP
from demand import sourcing as SRC

from ..cache import cached
from ..schemas import Metric
from ..tables import to_table
from .shared import fabric_map
from . import ingest_job as IJ

RECON_CAPTION = ("'Units in sheet' is what a SUM of the quantity column gives in Excel for that month's sheet. The tool's demand figure is "
                 "lower only by the non-Amazon (MCF) rows; cancelled rows already carry quantity 0. Verified row-for-row against the workbook: "
                 "0 difference in every month.")
FILES_CAPTION = ("One marketplace's files must not cover the same orders twice; the date ranges show it. Buyer names, phones, e-mails and "
                 "street addresses are removed from the copies the tool keeps.")
MAPPING_CAPTION = ("Seller SKU → Universal SKU through the SKU Master → the Amazon listing of the same product (so it shares that listing's "
                   "fabric facts); products never sold on Amazon are read through the fabric sheet and the size rule on their own.")


def not_in_master(store) -> pd.DataFrame:
    nm = store.mp_all[store.mp_all["is_demand"] & (store.mp_all["sku_match"] == "not in master")]
    if nm.empty:
        return nm
    return (nm.groupby(["marketplace", "seller_sku"]).agg(units=("quantity", "sum"), product_name=("product_name", "first")).reset_index()
              .sort_values("units", ascending=False))


@cached
def data_status(store) -> dict:
    from demand import ai
    d_all = store.orders
    metrics = [
        Metric(label="Order lines stored", value=f"{len(d_all):,}"),
        Metric(label="Demand lines", value=f"{int(d_all['is_demand'].sum()):,}"),
        Metric(label="Cancelled lines", value=f"{int(d_all['is_cancelled'].sum()):,}"),
        Metric(label="Non-Amazon (MCF) lines", value=f"{int((~d_all['is_amazon']).sum()):,}"),
    ]
    blocks = [f"**Claude features run through:** {ai.backend_label()}  \n"
              "**Anthropic API key:** " + ("found (used only if `AI_BACKEND=api` is set, or on a computer without Claude Code)"
                                           if cfg.ANTHROPIC_API_KEY else "not set (only needed for `AI_BACKEND=api`)")]
    if cfg.FABRIC_PARQUET.exists():
        fab_all = FB.load_fabric()
        fab_sheet = fab_all[fab_all["row_source"] == "sheet"]
        blocks.append(f"**Fabric sheet:** loaded ({len(fab_sheet):,} SKUs, {fab_sheet['fabric_code'].nunique()} fabric codes)")
        oli = FB.old_list_info()
        if oli:
            line = (f"**Old fabric SKU list:** loaded ({oli.get('rows', 0):,} SKUs; {oli.get('rows_added', 0):,} added with a fabric code the sheet "
                    f"does not carry, {oli.get('already_on_sheet', 0):,} already on the sheet)")
            for r in oli.get("recoded", []):
                line += f"  \n· its code {r['old_list']} is the sheet's {r['sheet']} ({r['skus']} SKUs): the sheet's code is used"
            if oli.get("padded_codes"):
                line += "  \n· codes written with fewer digits were read as " + ", ".join(f"{a} → {b}" for a, b in oli["padded_codes"])
            blocks.append(line)
        else:
            blocks.append("**Old fabric SKU list:** none. Optional: put `Old Fabric SKU*.xlsx` (SKU, product name, fabric code) in `data/raw` and run `python -m demand.ingest`.")
    else:
        blocks.append("**Fabric sheet:** not loaded. Put `Fabric Consumption*.xlsx` in the project folder and run `python -m demand.ingest`.")
    if cfg.OUTSOURCE_PARQUET.exists():
        o = SRC.load_outsource()
        blocks.append(f"**Outsource sheet:** loaded ({len(o):,} SKUs, ready {o['ready'].sum():,.0f}, virtual {o['virtual'].sum():,.0f}, "
                      f"stock as of {pd.Timestamp(o['snapshot'].iloc[0]):%d %b %Y}; {SRC.load_history()['snapshot'].nunique()} snapshot(s) kept)")
    else:
        blocks.append("**Outsource sheet:** not loaded. Put `Outsource*.xlsx` in the project folder and run `python -m demand.ingest`.")

    files = mapping = nim = None
    nim_note = None
    mi = MP.info()
    rep = {k: v for k, v in mi.get("reports", {}).items() if "marketplace" in v}
    if rep:
        line = f"**Marketplace reports:** {len(rep)} files loaded, read into the fabric views next to Amazon.in (the sales pages stay Amazon.in)"
        byk = pd.DataFrame([dict(v, file=k) for k, v in rep.items()])
        for m, g in sorted(byk.groupby("marketplace"), key=lambda kv: -kv[1]["units"].sum()):
            fmts = ", ".join(sorted(set(g.get("format", pd.Series(dtype=str)).dropna()) - {""}))
            line += (f"  \n· {m}: {g['units'].sum():,} demand units, {pd.Timestamp(g['from'].min()):%d %b %Y} – {pd.Timestamp(g['to'].max()):%d %b %Y}, "
                     f"{len(g)} file{'s' if len(g) > 1 else ''}" + (f" ({fmts})" if fmts else ""))
        for k, v in mi.get("reports", {}).items():
            if "skipped" in v:
                line += f"  \n· `{k}` skipped: {v['skipped']}"
        if mi.get("universal"):
            um = mi["universal"]
            line += (f"  \n· SKU Master `{um['name']}`: {um['universal_skus']:,} universal SKUs ({um['with_fabric_code']:,} with a fabric code), "
                     f"{um['aliases']:,} SKU names and marketplace IDs (see the *SKU mapping* page)")
        if mi.get("master"):
            mm = mi["master"]
            line += (f"  \n· Older Master SKU sheet `{mm['name']}`: {mm['aliases']:,} seller SKUs over {mm['bases']:,} base SKUs, used only for names the SKU Master does not carry"
                     + (f"; {len(mm['conflicts'])} seller SKUs listed under two base SKUs (the first tab's kept; the join tries every alias, so no line is lost)"
                        if mm.get("conflicts") else ""))
        if mi.get("items_without_sku"):
            n, f = mi["items_without_sku"]
            line += (f"  \n· {n} items are named on a report without a SKU (website lines; Blinkit too if its export lacks the Skus column) and are read "
                     f"through `{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}`: {mi.get('items_by_rule', 0)} get metres by the size rule, {f} are tied "
                     "to a base SKU, the rest need a size or a base SKU (see the Fabric page, *By marketplace* tab)")
        blocks.append(line)
        files_df = byk[["marketplace", "file", "format", "from", "to", "rows", "units"]].sort_values(["marketplace", "from"]) if "format" in byk.columns else byk
        files = to_table(files_df).model_dump()
        if len(store.mp_all):
            mapping = to_table(MP.mapping_summary(store.mp_all, fabric_map(store)).reset_index()).model_dump()
            nm = not_in_master(store)
            if len(nm):
                nim_note = (f"**Seller SKUs not in the SKU Master** ({len(nm)} SKUs, {nm['units'].sum():,} units): add them to the SKU Master "
                            "to tie them to their Universal SKU.")
                nim = to_table(nm.head(200)).model_dump()
                nim["total"] = len(nm)
    else:
        blocks.append("**Marketplace reports:** none. Optional: put the Flipkart / Myntra / website / Ajio / Blinkit sales exports and the `Master SKU Sheet.xlsx` in "
                      f"`{cfg.MARKETPLACE_DIR.relative_to(cfg.ROOT).as_posix()}` and run `python -m demand.ingest` to read fabric consumption per marketplace.")

    rec = d_all.assign(month=d_all["date"].dt.strftime("%Y-%m")).groupby("month").apply(lambda g: pd.Series({
        "rows in sheet": len(g), "units in sheet (sum of quantity)": g["quantity"].sum(),
        "- non-Amazon / MCF units": g.loc[~g["is_amazon"], "quantity"].sum(),
        "- cancelled rows": int(g["is_cancelled"].sum()),
        "= demand units used": g.loc[g["is_demand"], "quantity"].sum(),
        "demand revenue ₹": g["revenue"].sum()}), include_groups=False)
    rec.loc["TOTAL"] = rec.sum()
    recon = to_table(rec, labels={c: c for c in rec.columns} | {"month": "Month"}, formats={c: "int" for c in rec.columns}, index=True).model_dump()

    lines = d_all.assign(month=d_all["date"].dt.strftime("%Y-%m")).pivot_table(index="month", columns="source_file", values="quantity",
                                                                                aggfunc="size", fill_value=0)
    lines_t = to_table(lines, labels={c: c for c in lines.columns} | {"month": "Month"}, index=True).model_dump()

    w = store.weather
    weather = ("No weather loaded. Run `python -m demand.weather`." if w.empty else
               f"{w['state'].nunique()} states · {w['date'].min():%d %b %Y} – {w['date'].max():%d %b %Y} · source: Open-Meteo archive")
    return {"metrics": [m.model_dump() for m in metrics], "blocks": blocks, "files": files, "files_caption": FILES_CAPTION,
            "mapping": mapping, "mapping_caption": MAPPING_CAPTION, "not_in_master_note": nim_note, "not_in_master": nim,
            "reconciliation": recon, "reconciliation_caption": RECON_CAPTION, "lines_per_month": lines_t, "weather": weather,
            "weather_missing": w.empty, "upload_intro": IJ.INTRO}
