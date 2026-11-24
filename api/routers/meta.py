"""Health, loading status and the reference lists the filter bar and pages need (app.py's sidebar options)."""
from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends

from demand import config as cfg
from demand import sourcing as SRC

from ..cache import cached
from ..deps import ready_store
from ..schemas import EventItem, Meta, Status
from ..store import Store, holder

router = APIRouter(prefix="/api", tags=["meta"])

SOURCING_HELP = "In-house = on the fabric sheet; Outsourced = on the outsource sheet; the rest by SKU range."


@router.get("/health")
def health() -> dict:
    return {"ok": True}


@router.get("/status", response_model=Status)
def status() -> Status:
    store = holder.current()
    if store is not None:
        return Status(state="ready", loaded_at=store.loaded_at, version=store.version,
                      message="Reloading the data in the background" if holder.loading else None)
    if holder.error:
        return Status(state="error", message=holder.error)
    return Status(state="loading", message="Loading the order store (about 10 to 20 seconds) …")


@cached
def _meta(store: Store) -> Meta:
    d = store.d_all
    lo, hi = d["date"].min(), d["date"].max()
    by_state = d.groupby("state")["district"].agg(lambda s: sorted(s.unique()))
    src = [x for x in (SRC.IN_HOUSE, SRC.OUTSOURCED, SRC.BOTH, SRC.UNCLASSIFIED) if x in set(d["sourcing"].unique())]
    events = []
    if cfg.EVENTS_CSV.exists():
        ev = pd.read_csv(cfg.EVENTS_CSV, parse_dates=["date", "end_date"])
        for _, e in ev.iterrows():
            events.append(EventItem(date=f"{e['date']:%Y-%m-%d}", end_date=None if pd.isna(e.get("end_date")) else f"{e['end_date']:%Y-%m-%d}",
                                    event=str(e["event"]), kind=None if pd.isna(e.get("kind")) else str(e["kind"])))
    from demand import ai
    return Meta(
        data_from=f"{lo:%Y-%m-%d}", data_to=f"{hi:%Y-%m-%d}",
        data_caption=f"Data: {lo:%d %b %Y} – {hi:%d %b %Y} · Amazon.in, cancellations and MCF transfers excluded",
        categories=list(store.categories), regions=sorted(d["region"].unique()), states=sorted(d["state"].unique()),
        districts_by_state={k: list(v) for k, v in by_state.items()}, districts=sorted(d["district"].unique()),
        sourcing=src if len(src) > 1 else [], sourcing_help=SOURCING_HELP, marketplaces=list(store.marketplaces),
        months=sorted(d["month"].unique()), events=events, ai_backend=ai.backend_label(),
        has_fabric=cfg.FABRIC_PARQUET.exists(), has_outsource=cfg.OUTSOURCE_PARQUET.exists(),
    )


@router.get("/meta", response_model=Meta)
def meta(store: Store = Depends(ready_store)) -> Meta:
    return _meta(store)
