"""Fabric consumption endpoints: the page summary, one endpoint per tab, and every download Streamlit offers.

`mkts` is the marketplace picker: a comma-separated list of marketplace names; absent = all marketplaces (the picker's default),
empty = none picked. Unknown names are ignored, so the selection is always a subset of the marketplaces loaded."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from ..deps import ready_store
from ..filters import Filters, filters_query
from ..services import ai_page as AIP
from ..services import fabric_page as FP
from ..store import Store
from ..tables import _safe_name, csv_response

router = APIRouter(prefix="/api/fabric", tags=["fabric"])

OverTimeDim = Literal["fabric_type", "fabric_family", "fabric_code"]
PlaceLevel = Literal["region", "state", "district"]


def _mk(store: Store, mkts: str | None) -> tuple:
    picked = None if mkts is None else [m.strip() for m in mkts.split(",") if m.strip()]
    return FP.marketplaces_picked(store, picked)


def _ctx(store: Store, f: Filters, mkts: str | None):
    return f.key(store), _mk(store, mkts)


MK = Query(None, max_length=200, description="Comma-separated marketplaces; absent = all")


@router.get("")
def summary(mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return AIP.public(FP.summary(store, *_ctx(store, f, mkts)))


@router.get("/by-code")
def by_code(mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.by_code(store, *_ctx(store, f, mkts))


@router.get("/code")
def code(code: str = Query(..., max_length=40), mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.code_lookup(store, *_ctx(store, f, mkts), code)


@router.get("/by-marketplace")
def by_marketplace(mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.by_marketplace(store, *_ctx(store, f, mkts))


@router.get("/by-marketplace.csv")
def by_marketplace_csv(which: str = Query(..., max_length=40), mkts: str | None = MK, store: Store = Depends(ready_store),
                       f: Filters = Depends(filters_query)):
    try:
        frame, index, name = FP.marketplace_csv(store, *_ctx(store, f, mkts), which)
    except KeyError:
        raise HTTPException(status_code=404, detail="No such download.")
    return csv_response(frame, name, index=index)


@router.get("/type-family")
def type_family(mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.type_family(store, *_ctx(store, f, mkts))


def _ot_args(types: list[str], families: list[str], find: str, order: str, used_only: bool):
    return tuple(sorted(types)), tuple(sorted(families)), find, order, used_only


@router.get("/over-time")
def over_time(series: OverTimeDim = "fabric_type", ftype: list[str] = Query(default_factory=list), family: list[str] = Query(default_factory=list),
              find: str = Query("", max_length=60), order: str = Query("Total metres (high to low)", max_length=60), used_only: bool = False,
              mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.over_time(store, *_ctx(store, f, mkts), series, *_ot_args(ftype, family, find, order, used_only))


@router.get("/over-time.csv")
def over_time_csv(ftype: list[str] = Query(default_factory=list), family: list[str] = Query(default_factory=list),
                  find: str = Query("", max_length=60), order: str = Query("Total metres (high to low)", max_length=60), used_only: bool = False,
                  mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    return csv_response(FP.over_time_csv(store, *_ctx(store, f, mkts), *_ot_args(ftype, family, find, order, used_only)),
                        "fabric_codes_metres_by_month.csv", index=True)


@router.get("/requirement")
def requirement(horizon: int = Query(12, ge=4, le=16), mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.requirement(store, *_ctx(store, f, mkts), horizon)


@router.get("/requirement.csv")
def requirement_csv(horizon: int = Query(12, ge=4, le=16), mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    from ..services.shared import fabric_requirement
    filt, mk = _ctx(store, f, mkts)
    return csv_response(fabric_requirement(store, filt, horizon, mk), "fabric_requirement.csv", index=True)


@router.get("/long-range")
def long_range(mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.long_range(store, *_ctx(store, f, mkts))


@router.get("/by-place")
def by_place(level: PlaceLevel = "region", mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.by_place(store, *_ctx(store, f, mkts), level)


@router.get("/coverage")
def coverage(mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.coverage(store, *_ctx(store, f, mkts))


@router.get("/coverage.csv")
def coverage_csv(mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    return csv_response(FP.coverage_csv(store, *_ctx(store, f, mkts)), "products_missing_from_fabric_sheet.csv")


def _ms_args(cat: list[str], priority: list[str], kind: list[str], find: str):
    return tuple(sorted(cat)), tuple(sorted(priority)), tuple(sorted(kind)), find


@router.get("/missing")
def missing(cat: list[str] = Query(default_factory=list), priority: list[str] = Query(default_factory=list), kind: list[str] = Query(default_factory=list),
            find: str = Query("", max_length=60), store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    return FP.missing(store, f.key(store), *_ms_args(cat, priority, kind, find))


@router.get("/missing.{fmt}")
def missing_download(fmt: Literal["csv", "txt"], cat: list[str] = Query(default_factory=list), priority: list[str] = Query(default_factory=list),
                     kind: list[str] = Query(default_factory=list), find: str = Query("", max_length=60),
                     store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    view = FP.missing_view(store, f.key(store), *_ms_args(cat, priority, kind, find))
    if fmt == "csv":
        return csv_response(view, "skus_without_fabric_data.csv")
    return Response("\n".join(view["sku"]).encode(), media_type="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="{_safe_name("skus_without_fabric_data.txt")}"'})


@router.get("/month")
def month(month: str = Query(..., max_length=20), mkts: str | None = MK, store: Store = Depends(ready_store), f: Filters = Depends(filters_query)) -> dict:
    filt, mk = _ctx(store, f, mkts)
    _check_month(store, filt, month)
    return FP.by_month(store, filt, mk, month)


def _check_month(store: Store, filt: tuple, month: str) -> None:
    from ..services.monthly import ALL_MONTHS, months
    if month != ALL_MONTHS and month not in months(store, filt[2:]):
        raise HTTPException(status_code=404, detail="No data for that month.")


@router.get("/month.csv")
def month_csv(month: str = Query(..., max_length=20), which: Literal["code", "sku", "grid", "marketplace"] = "code", mkts: str | None = MK,
              store: Store = Depends(ready_store), f: Filters = Depends(filters_query)):
    filt, mk = _ctx(store, f, mkts)
    _check_month(store, filt, month)
    frame, name = FP.by_month_csv(store, filt, mk, month, which)
    return csv_response(frame, name)
