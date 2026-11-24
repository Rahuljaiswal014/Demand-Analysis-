"""Phase 2 parity: the sales analytics pages against the Streamlit reference.  Run:  python -m pytest tests/parity/test_phase2.py -q

For every captured filter combination, the page's tables (in Streamlit's order), key points and captions must be identical.
Charts that Streamlit drew are not captured; their numbers appear in the tables compared here or come from the same calls.
"""
from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from .compare import GOLDEN, compare_table
from .test_phase1 import params_for

# page slug in golden/ -> (endpoint, [(table key in the API response, index column name or False)], key points field, captions)
PAGES = {
    "products": ("/api/products", [("table", False), ("movers", False)], None, ["pareto_caption"]),
    "geography": ("/api/geography", [("states_table", False), ("districts", False)], "key_points", ["district_caption", "index_caption"]),
    "trends": ("/api/trends", [("direction", False), ("events", False)], "key_points", ["caption"]),
    "season-climate": ("/api/climate", [("sensitivity", False)], "key_points", ["bands_caption", "sensitivity_caption"]),
    "lifecycle": ("/api/lifecycle", [("rows", False)], "key_points", []),
    "most-least-ordered": ("/api/ranking", [("extremes", False), ("most", False), ("least", False), ("peaks", False)], None,
                           ["extremes_caption", "peaks_caption"]),
    "demand-calendar": ("/api/calendar", [("actual", "rank"), ("predicted", "rank")], "key_points", ["caption", "notes", "heat_caption"]),
}
CASES = [(page, p.stem) for page in PAGES for p in sorted((GOLDEN / page).glob("*.json"))] if GOLDEN.exists() else []


@pytest.fixture(scope="module")
def client():
    from api.main import app
    with TestClient(app) as c:
        for _ in range(120):
            if c.get("/api/status").json()["state"] == "ready":
                break
            time.sleep(0.5)
        yield c


@pytest.mark.parametrize("page,combo", CASES)
def test_page(client, page, combo):
    g = json.loads((GOLDEN / page / f"{combo}.json").read_text(encoding="utf-8"))
    endpoint, tables, kp, captions = PAGES[page]
    params = params_for(g["_meta"]["filters"])
    if page == "geography" and len(g["dataframes"]) > 1 and g["dataframes"][1]["data"]:
        # the district table belongs to the state picked in Streamlit's own state selector: ask the API for the same state
        from demand.geo import STATE_ABBR
        abbr = g["dataframes"][1]["data"][0][0].rsplit(", ", 1)[-1]
        params["state_pick"] = next(s for s, a in STATE_ABBR.items() if a == abbr)
    api = client.get(endpoint, params=params).json()
    if api.get("empty"):
        assert api["message"] in g["warnings"] + g["info"], f"API says {api['message']!r}; Streamlit showed {g['warnings'] + g['info']}"
        return
    diffs = []
    present = [(k, idx) for k, idx in tables if api.get(k) is not None]
    if len(present) != len(g["dataframes"]):
        diffs.append(f"Streamlit showed {len(g['dataframes'])} tables, API has {len(present)}: {[k for k, _ in present]}")
    for frame, (key, idx) in zip(g["dataframes"], present):
        diffs += compare_table(frame, api[key], key, index_as_column=idx)
    texts = g["markdown"] + g["captions"]
    if kp and api[kp] not in texts:
        diffs.append("key points differ")
    for c in captions:
        if api.get(c) and api[c] not in texts:
            diffs.append(f"{c} differs: {api[c][:100]!r}")
    assert not diffs, "\n".join(diffs)
