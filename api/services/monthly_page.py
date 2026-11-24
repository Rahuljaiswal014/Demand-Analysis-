"""Monthly reports page (app.py `elif page == "Monthly reports"`), moved verbatim.

The month picker replaces the sidebar period; place, category and sourcing filters apply. Fabric tables cover every marketplace
loaded (app.py passes tuple(MKTS)); the sales tables are Amazon.in. The fabric block is the Fabric page's By month tab
(fabric_page.by_month), the same function app.py calls for both."""
from __future__ import annotations

from ..cache import cached
from ..schemas import Metric
from ..tables import inr, to_table
from . import fabric_page as FP
from .monthly import ALL_MONTHS, month_name, month_tag, monthly_datasets, monthly_workbook

HEAD = 500


def dataset_filename(name: str, month: str) -> str:
    return f"{name.lower().replace(' ', '_')}_{month_tag(month)}.csv"


@cached
def page(store, filt: tuple, month: str, dataset: str | None) -> dict:
    mkts = tuple(store.marketplaces)
    ds = monthly_datasets(store, filt[2:], month, mkts)
    d_m = ds["Order lines"]
    metrics = [
        Metric(label="Units", value=f"{d_m['quantity'].sum():,.0f}"),
        Metric(label="Revenue", value=inr(d_m["revenue"].sum())),
        Metric(label="Orders", value=f"{d_m['order_id'].nunique():,}"),
        Metric(label="Products sold", value=f"{d_m['asin'].nunique():,}"),
        Metric(label="Fabric consumed", value=f"{ds['Fabric by fabric code']['metres'].sum():,.0f} m" if "Fabric by fabric code" in ds else "n/a",
               help="All marketplaces with a report loaded: " + ", ".join(mkts) + ". The sales figures beside it are Amazon.in."),
    ]
    pick = dataset if dataset in ds else next(iter(ds))
    frame = ds[pick]
    return {
        "name": month_name(month), "tag": month_tag(month),
        "metrics": [m.model_dump() for m in metrics],
        "intro": ("One month of everything the tool knows, in the shape the team works with: sales, fabric consumption, products and stock. "
                  "Sidebar place, category and sourcing filters apply; the sidebar period does not, the month picker replaces it."),
        "datasets": [{"name": k, "rows": len(v), "columns": len(v.columns)} for k, v in ds.items()],
        "dataset": pick,
        "table": to_table(frame.head(HEAD)).model_dump(),
        "head_note": f"Showing the first {HEAD} of {len(frame):,} rows; the download has all of them." if len(frame) > HEAD else None,
        "csv_name": dataset_filename(pick, month),
        "workbook_name": f"homemonde_{month_tag(month)}.xlsx",
        "workbook_help": "One sheet per dataset" + (". Order lines are left out of the all-months workbook; download them per month." if month == ALL_MONTHS else ""),
        "datasets_caption": ("Datasets: order lines (one row per order line), sales by SKU / SKU and state / category / state / district / region, daily units, "
                             "fabric consumption by fabric code and by SKU, the fabric code × month grid, products sold, and the latest outsourced stock snapshot."
                             + (" Fabric tables cover every marketplace loaded (" + ", ".join(mkts) + "); sales tables are Amazon.in." if len(mkts) > 1 else "")),
        "fabric": FP.by_month(store, filt, mkts, month),
    }


def dataset_csv(store, filt: tuple, month: str, dataset: str):
    ds = monthly_datasets(store, filt[2:], month, tuple(store.marketplaces))
    if dataset not in ds:
        raise KeyError(dataset)
    return ds[dataset], dataset_filename(dataset, month)


def workbook(store, filt: tuple, month: str) -> bytes:
    return monthly_workbook(store, filt[2:], month, tuple(store.marketplaces))
