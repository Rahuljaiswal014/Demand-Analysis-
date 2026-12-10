"""The data the API serves: loaded once, shared read-only by every request, reloaded when the store files change.

This is the API's equivalent of app.py's `load()` and `marketplaces()` (held there with st.cache_resource) and of the
module-level globals app.py derives from them (CATS, MKTS, TITLES, SKU_TITLE). Every frame is built with the same `demand`
calls in the same order, so every page computed from it matches the Streamlit app. Nothing here writes to disk.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import pandas as pd

from demand import analytics as A
from demand import config as cfg
from demand import fabric as FB
from demand import marketplace as MP
from demand import sourcing as SRC

log = logging.getLogger("api.store")

STORE_FILES = (cfg.ORDERS_PARQUET, cfg.FABRIC_PARQUET, cfg.OUTSOURCE_PARQUET, cfg.MARKETPLACE_PARQUET, cfg.MASTER_PARQUET, cfg.SKU_UNIVERSAL_PARQUET)
# columns of the raw order lines that stay resident (the Data page's reconciliation and the outsource SKU matching read them)
ORDER_COLS = ["date", "sku", "asin", "quantity", "revenue", "is_demand", "is_cancelled", "is_amazon", "source_file"]


def store_mtime() -> float:
    """Version of everything derived from the stores; app.py `_mtime()`."""
    return max((f.stat().st_mtime for f in STORE_FILES if f.exists()), default=0.0)


def fab_mtime() -> float:
    """app.py `_fab_mtime()`."""
    return cfg.FABRIC_PARQUET.stat().st_mtime if cfg.FABRIC_PARQUET.exists() else 0.0


@dataclass(frozen=True)
class Store:
    """Read-only by convention: services filter or copy, never assign into these frames."""
    version: float
    fab_version: float
    loaded_at: float
    orders: pd.DataFrame          # raw order lines, ORDER_COLS only (app.py ORDERS)
    d_all: pd.DataFrame           # Amazon demand lines with context (app.py D_ALL)
    products: pd.DataFrame        # one row per ASIN (app.py PRODUCTS)
    weather: pd.DataFrame         # (app.py WEATHER)
    outsource_matched: pd.DataFrame   # outsource sheet matched to listings (app.py sourcing_tables()[0])
    product_sourcing: pd.DataFrame    # sourcing per product (app.py sourcing_tables()[1])
    mp_d: pd.DataFrame            # marketplace demand lines (app.py MP_D)
    mp_extra: pd.DataFrame        # marketplace-only products (app.py MP_EXTRA)
    mp_all: pd.DataFrame          # every marketplace line, resolved (app.py MP_ALL)
    marketplaces: tuple           # marketplaces loaded, Amazon first (app.py MKTS)
    categories: tuple             # by units, largest first (app.py CATS)
    titles: pd.Series             # asin -> title, incl. marketplace-only products (app.py TITLES)
    sku_title: pd.Series          # sku -> title (app.py SKU_TITLE)

    @property
    def all_products(self) -> pd.DataFrame:
        """Amazon listings plus the marketplace-only products; app.py `all_products()`."""
        if len(self.mp_extra):
            return pd.concat([self.products, self.mp_extra[self.products.columns]], ignore_index=True)
        return self.products


def build_store() -> Store:
    t0 = time.time()
    version, fversion = store_mtime(), fab_mtime()
    # ---- app.py load()
    orders, products, weather = A.load_orders(), A.load_products(), A.load_weather()
    attrs = products[["asin", "main_sku", "curtain_type", "curtain_length_ft", "pack_size"]]
    d = A.add_context(A.demand(orders), weather).merge(attrs, on="asin", how="left")
    d["curtain_length"] = d["curtain_length_ft"].map(lambda v: f"{int(v)} ft" if pd.notna(v) else None)
    om, ps = SRC.build(products, orders)          # the outsource matching reads only sku, asin and quantity of the order lines
    d["sourcing"] = d["asin"].map(ps.set_index("asin")["sourcing"]).fillna(SRC.UNCLASSIFIED)
    orders = orders[ORDER_COLS]
    # ---- app.py marketplaces()
    mp_all = MP.resolve(MP.load(), products, MP.load_master())
    extra = MP.extra_products(mp_all)
    sourcing = ps.set_index("asin")["sourcing"]
    if len(extra):
        sourcing = pd.concat([sourcing, SRC.product_sourcing(extra, FB.load_fabric(), om).set_index("asin")["sourcing"]])
    mp_d = MP.demand_frame(mp_all, products, extra, sourcing)
    # ---- app.py module-level globals
    mkts = [MP.AMAZON] + [m for m in MP.MARKETPLACES[1:] if m in set(mp_d["marketplace"])] if len(mp_d) else [MP.AMAZON]
    cats = d.groupby("category")["quantity"].sum().sort_values(ascending=False).index.tolist()
    titles = products.set_index("asin")["title"]
    if len(extra):
        titles = pd.concat([titles, extra.set_index("asin")["title"]])
    sku_title = d.drop_duplicates("sku").set_index("sku")["asin"].map(titles)
    if len(mp_d):
        mp_t = mp_d.drop_duplicates("main_sku").set_index("main_sku")["asin"].map(titles)
        sku_title = pd.concat([sku_title, mp_t[~mp_t.index.isin(sku_title.index)]])
    log.info("store loaded in %.1f s: %d demand lines, %d marketplace lines", time.time() - t0, len(d), len(mp_d))
    return Store(version=version, fab_version=fversion, loaded_at=time.time(), orders=orders, d_all=d, products=products,
                 weather=weather, outsource_matched=om, product_sourcing=ps, mp_d=mp_d, mp_extra=extra, mp_all=mp_all,
                 marketplaces=tuple(mkts), categories=tuple(cats), titles=titles, sku_title=sku_title)


class StoreHolder:
    """Holds the current Store. Loads in a background thread so the server answers (with a 'loading' status) while the
    ~10 s first load runs; when the store files change, the next request starts a reload and keeps serving the old store
    until the new one is ready."""

    def __init__(self):
        self._store: Store | None = None
        self._lock = threading.Lock()
        self._loading = False
        self.error: str | None = None

    def start(self) -> None:
        with self._lock:
            if self._loading:
                return
            self._loading = True
        threading.Thread(target=self._load, name="store-loader", daemon=True).start()

    def _load(self) -> None:
        try:
            store = build_store()
            with self._lock:
                self._store, self.error = store, None
        except Exception as e:                      # surfaced through /api/status; details stay in the server log
            log.exception("loading the store failed")
            with self._lock:
                self.error = f"{type(e).__name__}: the data could not be loaded (see the server log)"
        finally:
            with self._lock:
                self._loading = False

    @property
    def loading(self) -> bool:
        return self._loading

    def current(self) -> Store | None:
        """The store to serve now; starts a background reload when the files on disk are newer than it."""
        store = self._store
        if store is not None and not self._loading and (store_mtime() != store.version or fab_mtime() != store.fab_version):
            self.start()
        return store


holder = StoreHolder()
