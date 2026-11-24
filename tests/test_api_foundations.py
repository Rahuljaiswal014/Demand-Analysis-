"""Checks for the new backend's foundations. Run:  python -m pytest tests/test_api_foundations.py -q

They read the real store (read-only), so they take ~15 s for the first load.
"""
import subprocess
import sys
import threading
import time
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def store():
    from api.store import build_store
    return build_store()


def test_api_does_not_import_streamlit():
    code = "import sys, api.main, api.services.shared; print('streamlit' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    assert out == "False"


def test_filters_match_the_sidebar_masks(store):
    from api.filters import Filters
    d = store.d_all
    # no filter: the frame itself (app.py keeps D = D_ALL then)
    assert Filters().demand(store) is d
    f = Filters(start="2026-07-01", end="2026-09-30", categories=["Curtain"], states=["MAHARASHTRA"])
    mask = d["date"].between(pd.Timestamp("2026-07-01"), pd.Timestamp("2026-09-30")) & d["category"].isin(["Curtain"]) & d["state"].isin(["MAHARASHTRA"])
    assert f.demand(store).index.equals(d[mask].index)
    # month views ignore the period (app.py D_M)
    assert f.demand_all_months(store).index.equals(d[d["category"].isin(["Curtain"]) & d["state"].isin(["MAHARASHTRA"])].index)
    # the cache key does not depend on the order the values were picked in
    assert Filters(categories=["Curtain", "Bedsheet"]).key(store) == Filters(categories=["Bedsheet", "Curtain"]).key(store)


def test_store_globals(store):
    assert store.marketplaces[0] == "Amazon"
    assert list(store.categories) == store.d_all.groupby("category")["quantity"].sum().sort_values(ascending=False).index.tolist()
    assert set(store.orders.columns) == {"date", "sku", "asin", "quantity", "revenue", "is_demand", "is_cancelled", "is_amazon", "source_file"}


def test_cache_is_single_flight_and_versioned(store):
    from api.cache import ResultCache
    c, calls = ResultCache(), []

    def slow():
        calls.append(1)
        time.sleep(0.2)
        return 42

    results = []
    threads = [threading.Thread(target=lambda: results.append(c.get_or_compute(("k",), slow))) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results == [42] * 5 and len(calls) == 1
    assert c.get_or_compute(("k2",), lambda: 7) == 7 and len(c._data) == 2


def test_tables_are_json_safe():
    from api.tables import pretty, to_table
    df = pd.DataFrame({"main_sku": ["A"], "units": [3], "growth_4w_pct": [float("nan")], "date": [pd.Timestamp("2026-10-01")]})
    t = to_table(df)
    assert [c.label for c in t.columns] == ["Main SKU", "Units", "Growth 4 wk %", "Date"]
    assert t.rows == [["A", 3, None, "2026-10-01"]]
    assert pretty("asp") == "Avg price"
