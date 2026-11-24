"""The global filters (app.py's sidebar) and the filtered frames every page reads.

`Filters.demand()` is app.py's `D`, `.demand_all_months()` its `D_M` (month pages ignore the period), `.marketplace_all_months()`
its `MP_M`, and `.key` the cache key app.py builds as `FILT` (lists are sorted so the key does not depend on click order; the
filters are set filters, so the order never changes a result).
"""
from __future__ import annotations

from datetime import date

import pandas as pd
from fastapi import Query
from pydantic import BaseModel, Field

from .store import Store

FILTER_COLS = (("category", "categories"), ("region", "regions"), ("state", "states"), ("district", "districts"), ("sourcing", "sourcing"))


class Filters(BaseModel):
    start: date | None = None
    end: date | None = None
    categories: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)
    states: list[str] = Field(default_factory=list)
    districts: list[str] = Field(default_factory=list)
    sourcing: list[str] = Field(default_factory=list)

    def period(self, store: Store) -> tuple[date, date]:
        """The period applied: the sidebar default is the whole data span; a partial pick falls back to it, as in app.py."""
        lo, hi = store.d_all["date"].min().date(), store.d_all["date"].max().date()
        if self.start is None or self.end is None:
            return lo, hi
        return self.start, self.end

    def key(self, store: Store) -> tuple:
        start, end = self.period(store)
        return (str(start), str(end)) + self.key_no_period()

    def key_no_period(self) -> tuple:
        """app.py FILT_NF."""
        return tuple(tuple(sorted(getattr(self, attr))) for _, attr in FILTER_COLS)

    def _mask(self, frame: pd.DataFrame, period: tuple[date, date] | None) -> pd.Series:
        mask = pd.Series(True, index=frame.index)
        if period is not None:
            mask &= frame["date"].between(pd.Timestamp(period[0]), pd.Timestamp(period[1]))
        for col, attr in FILTER_COLS:
            vals = getattr(self, attr)
            if vals:
                mask &= frame[col].isin(vals)
        return mask

    def demand(self, store: Store) -> pd.DataFrame:
        """app.py D: Amazon demand in the period and filters. No filter, no copy."""
        mask = self._mask(store.d_all, self.period(store))
        return store.d_all if bool(mask.all()) else store.d_all[mask]

    def demand_all_months(self, store: Store) -> pd.DataFrame:
        """app.py D_M: every filter but the period."""
        mask = self._mask(store.d_all, None)
        return store.d_all if bool(mask.all()) else store.d_all[mask]

    def marketplace_all_months(self, store: Store) -> pd.DataFrame:
        """app.py MP_M: marketplace demand, every filter but the period."""
        if store.mp_d.empty:
            return store.mp_d
        mask = self._mask(store.mp_d, None)
        return store.mp_d if bool(mask.all()) else store.mp_d[mask]


def filters_query(
    start: date | None = Query(None, description="Period start (inclusive); default: the first day of data"),
    end: date | None = Query(None, description="Period end (inclusive); default: the last day of data"),
    category: list[str] = Query(default_factory=list),
    region: list[str] = Query(default_factory=list),
    state: list[str] = Query(default_factory=list),
    district: list[str] = Query(default_factory=list),
    sourcing: list[str] = Query(default_factory=list),
) -> Filters:
    """FastAPI dependency: the filters as repeated query parameters (?category=Curtain&category=Bedsheet)."""
    return Filters(start=start, end=end, categories=category, regions=region, states=state, districts=district, sourcing=sourcing)
