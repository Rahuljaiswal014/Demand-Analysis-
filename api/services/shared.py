"""The cached computations several pages share: app.py's @st.cache_data / @st.cache_resource functions, one for one.

Each keeps app.py's body and arguments; `filt` is the filter key tuple (Filters.key), from which the filtered frame is rebuilt,
so a cached result is always the one for those filters.
"""
from __future__ import annotations

import pandas as pd

from demand import analytics as A
from demand import fabric as FB
from demand import forecast as F
from demand import marketplace as MP
from demand import predict as ML
from demand import sourcing as SRC

from ..cache import cached
from ..filters import Filters
from ..store import Store

# the columns the fabric views read from a demand line; Amazon lines are cut to these before marketplace lines are stacked under them
FAB_COLS = ["date", "month", "week", "asin", "sku", "main_sku", "quantity", "revenue", "order_id", "category", "state", "region", "district", "sourcing"]


def filters_from_key(filt: tuple) -> Filters:
    start, end, cats, regions, states, dists, srcs = filt
    return Filters(start=start, end=end, categories=list(cats), regions=list(regions), states=list(states), districts=list(dists),
                   sourcing=list(srcs))


def demand_for(store: Store, filt: tuple) -> pd.DataFrame:
    """app.py D for a filter key."""
    return filters_from_key(filt).demand(store)


@cached
def lifecycle(store: Store) -> pd.DataFrame:
    return A.lifecycle(store.d_all, store.products)


@cached
def stock_cover(store: Store) -> pd.DataFrame:
    return SRC.stock_cover(store.d_all, store.outsource_matched, store.products, lifecycle(store))


@cached
def ml_model(store: Store):
    return ML.fit(store.d_all, store.weather)


@cached
def ml_predict(store: Store, until: str, scenario: str, growth: float) -> pd.DataFrame:
    return ML.predict(store.d_all, store.weather, ML.load_normals(store.weather)[0], until, scenario, growth, model=ml_model(store))


@cached
def ml_predict_state(store: Store) -> pd.DataFrame:
    return ML.predict(store.d_all, store.weather, ML.load_normals(store.weather)[0], "2028-12-31", model=ml_model(store), level="state")


@cached
def ml_drivers(store: Store) -> dict:
    return ML.drivers(store.d_all, store.weather, ML.load_normals(store.weather)[0], model=ml_model(store))


@cached
def ml_validation(store: Store) -> tuple:
    return ML.validate_blocked(store.d_all, store.weather), ML.validate(store.d_all, store.weather)


@cached
def fabric_map(store: Store) -> pd.DataFrame:
    """Fabric facts per product key: Amazon listings and marketplace-only products through the same rules."""
    ps = store.product_sourcing
    outsourced = set(ps.loc[ps["sourcing"] == SRC.OUTSOURCED, "asin"])
    if len(store.mp_extra):
        pe = SRC.product_sourcing(store.mp_extra, FB.load_fabric(), store.outsource_matched)
        outsourced |= set(pe.loc[pe["sourcing"] == SRC.OUTSOURCED, "asin"])
    pf = FB.product_fabric(store.all_products, FB.load_fabric(), outsourced)
    return MP.apply_item_rules(pf, FB.load_fabric())


@cached
def missing_skus(store: Store) -> pd.DataFrame:
    d, mp_d = store.d_all, store.mp_d
    both = pd.concat([d[["date", "sku", "asin", "quantity"]], mp_d[["date", "sku", "asin", "quantity"]]], ignore_index=True) if len(mp_d) else d
    return FB.missing_skus(fabric_map(store), both, store.all_products)


def fabric_demand(amz: pd.DataFrame, mp: pd.DataFrame, mkts) -> pd.DataFrame:
    """Demand lines for the fabric views: Amazon and the other marketplaces' lines, each tagged with its marketplace."""
    parts = []
    if MP.AMAZON in mkts:
        parts.append(amz[FAB_COLS].assign(marketplace=MP.AMAZON))
    if len(mp):
        parts.append(mp.loc[mp["marketplace"].isin(mkts), FAB_COLS + ["marketplace"]])
    return pd.concat(parts, ignore_index=True) if parts else amz[FAB_COLS].iloc[0:0].assign(marketplace="")


@cached
def fabric_requirement(store: Store, filt: tuple, horizon: int, mkts: tuple = (MP.AMAZON,)) -> pd.DataFrame:
    """Metres per fabric code for the next `horizon` weeks on the marketplaces in `mkts`, each forecast on its own history."""
    lo, hi, cats, regions, states, dists, srcs = filt
    m = store.mp_d
    if len(m):
        m = m[m["date"].between(pd.Timestamp(lo), pd.Timestamp(hi))]
        for col, vals in (("category", cats), ("region", regions), ("state", states), ("district", dists), ("sourcing", srcs)):
            if vals:
                m = m[m[col].isin(vals)]
    return FB.requirement(fabric_demand(demand_for(store, filt), m, mkts), fabric_map(store), horizon)


@cached
def ranked(store: Store, filt: tuple, item: str, context: str, scope, n: int, min_units: int, metric: str) -> pd.DataFrame:
    return A.rank_cells(demand_for(store, filt), item, context, scope, n, min_units, metric)


@cached
def forecasts(store: Store, filt: tuple, by, horizon: int) -> pd.DataFrame:
    return F.forecast(demand_for(store, filt), by, horizon)


@cached
def backtests(store: Store, filt: tuple, by) -> pd.DataFrame:
    return F.rolling_backtest(demand_for(store, filt), by)
