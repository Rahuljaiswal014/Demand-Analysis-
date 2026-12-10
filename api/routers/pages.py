"""Page endpoints for migrated pages. Every page control is a validated query parameter (enumerated values where Streamlit
offers a fixed list), so a request outside the choices is rejected before any work is done."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from ..deps import ready_store
from ..filters import Filters, filters_query
from ..services import calendar_page, climate, data_page, forecast_page, geography, lifecycle_page, ml_page, overview, products, ranking, trends
from ..services import ai_page as AIP
from ..store import Store
from ..tables import csv_response

router = APIRouter(prefix="/api", tags=["pages"])

ProductLevel = Literal["Product (ASIN)", "Design family", "Category", "Curtain type", "Curtain length", "Pack size"]
GeoDim = Literal["category", "curtain_type", "curtain_length"]
TrendDim = Literal["category", "region", "curtain_type", "curtain_length"]
Stage = Literal["Launch", "Growth", "Mature", "Decline", "Dormant", "Sporadic"]
ItemLevel = Literal["SKU (aliases merged)", "SKU (raw, as in report)", "Design family", "Category"]
Context = Literal["Month", "Week", "Date", "Season", "Temperature band", "Rain"]
Scope = Literal["All India", "Region", "State", "District"]
RankBy = Literal["Units", "Over-index (lift)"]
PlaceLevel = Literal["All India", "Region", "State", "District"]
ForecastLevel = Literal["Total", "Category", "Region", "Curtain type", "SKU (aliases merged)"]
Until = Literal["2027-12-31", "2028-12-31"]


@router.get("/overview")
def get_overview(store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(overview.overview(store, f.key(store)))


@router.get("/products")
def get_products(level: ProductLevel = "Product (ASIN)", store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return products.products(store, f.key(store), level)


@router.get("/products/drill")
def get_product_drill(asin: str = Query(..., max_length=20), store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return products.product_drill(store, f.key(store), asin)


@router.get("/geography")
def get_geography(state_pick: str | None = Query(None, max_length=80), compare: GeoDim = "category",
                  store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(geography.geography(store, f.key(store), state_pick, compare))


@router.get("/trends")
def get_trends(by: TrendDim = "category", indexed: bool = True, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(trends.trends(store, f.key(store), by, indexed))


@router.get("/climate")
def get_climate(group: GeoDim = "category", store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(climate.climate(store, f.key(store), group))


@router.get("/climate/explorer")
def get_climate_explorer(state_pick: str = Query(..., max_length=80), item: str = Query(..., max_length=120), group: GeoDim = "category",
                         store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return climate.explorer(store, f.key(store)[2], group, state_pick, item)


@router.get("/lifecycle")
def get_lifecycle(stage: Stage = "Growth", store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(lifecycle_page.lifecycle_page(store, f.key(store), stage))


@router.get("/lifecycle/curve")
def get_lifecycle_curve(asin: str = Query(..., max_length=20), store: Store = Depends(ready_store)) -> dict:
    return lifecycle_page.curve(store, asin)


@router.get("/ranking")
def get_ranking(item: ItemLevel = "SKU (aliases merged)", by: Context = "Month", within: Scope = "All India", rank_by: RankBy = "Units",
                min_units: int | None = Query(None, ge=1, le=5000), n: int = Query(5, ge=1, le=25), cell: str | None = Query(None, max_length=200),
                store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(ranking.ranking(store, f.key(store), item, by, within, rank_by, min_units, n, cell))


@router.get("/calendar/options")
def get_calendar_options(store: Store = Depends(ready_store)) -> dict:
    return calendar_page.options(store)


@router.get("/calendar")
def get_calendar(place_level: PlaceLevel = "All India", place: str | None = Query(None, max_length=120), show: Literal["Category", "SKU"] = "Category",
                 top: int = Query(5, ge=3, le=15), store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(calendar_page.calendar(store, f.key(store), place_level, place, show, top))


@router.get("/forecast")
def get_forecast(level: ForecastLevel = "Total", horizon: int = Query(12, ge=4, le=16), group: str | None = Query(None, max_length=120),
                 store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return forecast_page.forecast_page(store, f.key(store), level, horizon, group)


@router.get("/forecast/backtest")
def get_backtest(level: ForecastLevel = "Total", store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return forecast_page.backtest(store, f.key(store), level)


@router.get("/ml")
def get_ml(until: Until = "2028-12-31", growth: int = Query(0, ge=-30, le=50, multiple_of=5),
           store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(ml_page.ml_page(store, f.key(store), until, growth))


@router.get("/ml/validation")
def get_ml_validation(store: Store = Depends(ready_store)) -> dict:
    return ml_page.validation(store)


@router.get("/ml/prediction.csv")
def get_ml_csv(until: Until = "2028-12-31", growth: int = Query(0, ge=-30, le=50, multiple_of=5),
               store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    key = f.key(store)
    return csv_response(ml_page.prediction(store, key[2], key[3], until, growth), "homemonde_prediction_by_region_month.csv")


@router.get("/data/status")
def get_data_status(store: Store = Depends(ready_store)) -> dict:
    return data_page.data_status(store)


@router.get("/data/not-in-master.csv")
def get_not_in_master_csv(store: Store = Depends(ready_store)):
    return csv_response(data_page.not_in_master(store), "marketplace_skus_not_in_master.csv")


# ------------------------------------------------------------------ Outsourced stock (phase 5)
from ..services import outsource_page as OS  # noqa: E402


@router.get("/outsource")
def outsource(store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(OS.page(store, f.key(store)))


@router.get("/outsource/{which}.csv")
def outsource_csv(which: Literal["reorder", "stock"], store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    cats = tuple(sorted(f.categories))
    if which == "reorder":
        return csv_response(OS.reorder_csv(store, cats), "outsource_reorder_list.csv")
    return csv_response(OS.stock_csv(store, cats), "outsource_stock.csv")


# ------------------------------------------------------------------ Monthly reports (phase 6)
from fastapi import HTTPException  # noqa: E402
from fastapi.responses import Response  # noqa: E402

from ..services import monthly_page as MR  # noqa: E402
from ..services.monthly import ALL_MONTHS, month_tag, months as month_list  # noqa: E402
from ..tables import _safe_name  # noqa: E402


def _month(store: Store, f: Filters, month: str | None) -> tuple[tuple, str]:
    """The month asked for (default: the latest month, as app.py's picker), checked against the months with data."""
    filt = f.key(store)
    ms = month_list(store, filt[2:])
    if month is None:
        month = ms[-1] if ms else ALL_MONTHS
    if month != ALL_MONTHS and month not in ms:
        raise HTTPException(status_code=404, detail="No data for that month.")
    return filt, month


@router.get("/monthly")
def monthly(month: str | None = Query(None, max_length=20), dataset: str | None = Query(None, max_length=80),
            store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    filt, month = _month(store, f, month)
    return MR.page(store, filt, month, dataset) | {"month": month, "months": [ALL_MONTHS] + month_list(store, filt[2:])[::-1]}


@router.get("/monthly/dataset.csv")
def monthly_dataset_csv(dataset: str = Query(..., max_length=80), month: str | None = Query(None, max_length=20),
                        store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    filt, month = _month(store, f, month)
    try:
        frame, name = MR.dataset_csv(store, filt, month, dataset)
    except KeyError:
        raise HTTPException(status_code=404, detail="No such dataset.")
    return csv_response(frame, name)


@router.get("/monthly/workbook.xlsx")
def monthly_workbook_xlsx(month: str | None = Query(None, max_length=20), store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    filt, month = _month(store, f, month)
    return Response(MR.workbook(store, filt, month), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{_safe_name(f"homemonde_{month_tag(month)}.xlsx")}"'})


# ------------------------------------------------------------------ Data page: upload and ingest (phase 8)
from fastapi import File, UploadFile  # noqa: E402

from ..jobs import jobs  # noqa: E402
from ..services import ingest_job as IJ  # noqa: E402


@router.post("/data/upload")
async def data_upload(file: UploadFile = File(...)) -> dict:
    """Save the report under data/raw and ingest it in a background job (one ingest at a time). Poll /api/jobs/{id}."""
    import demand.config as cfg
    try:
        name = IJ.safe_name(file.filename or "")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    running = jobs.running("ingest")
    if running:
        raise HTTPException(status_code=409, detail="Another file is being ingested. Wait for it to finish, then upload again.")
    cfg.RAW_DIR.mkdir(parents=True, exist_ok=True)
    dest = cfg.RAW_DIR / name
    tmp = dest.with_name(dest.name + ".uploading")
    size = 0
    with tmp.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > IJ.MAX_BYTES:
                out.close()
                tmp.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="That file is too large to be a sales report.")
            out.write(chunk)
    tmp.replace(dest)

    def run(job):
        job.progress.append(f"Saved {name} ({size / 1e6:,.1f} MB)")
        return IJ.ingest_upload(dest, name, lambda m: job.progress.append(str(m)))
    return jobs.start("ingest", run, exclusive=True).public()


# ------------------------------------------------------------------ SKU mapping (the universal SKU master)
from ..services import sku_mapping as SKM  # noqa: E402


@router.get("/sku-mapping")
def sku_mapping(store: Store = Depends(ready_store)) -> dict:
    return SKM.page(store)


@router.get("/sku-mapping/lookup")
def sku_lookup(q: str = Query(..., min_length=1, max_length=80), store: Store = Depends(ready_store)) -> dict:
    return SKM.lookup(store, q)


@router.get("/sku-mapping/{which}.csv")
def sku_mapping_csv(which: Literal["universal", "not-on-master", "packs"], store: Store = Depends(ready_store)):
    if which == "universal":
        return csv_response(SKM.universal_csv(store), "sku_master_universal_skus.csv")
    if which == "not-on-master":
        return csv_response(SKM.not_on_master_csv(store), "skus_not_on_sku_master.csv")
    return csv_response(SKM.packs_csv(store), "sku_master_pack_differences.csv")
