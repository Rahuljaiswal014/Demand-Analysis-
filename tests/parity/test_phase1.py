"""Phase 1 parity: Overview and Data against the Streamlit reference.  Run:  python -m pytest tests/parity/test_phase1.py -q

Needs the golden files from `python -m tests.parity.capture --pages Overview Data`. Every captured filter combination is
replayed against the API; metrics, key points and tables must be identical.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from .compare import GOLDEN, compare_metrics, compare_table

COMBOS = sorted(p.stem for p in (GOLDEN / "overview").glob("*.json")) if (GOLDEN / "overview").exists() else []
PARAM = {"Category": "category", "Region": "region", "State": "state", "District": "district", "Sourcing": "sourcing"}


def params_for(meta_filters: dict) -> dict:
    out = {}
    for label, value in meta_filters.items():
        if label == "Period":
            out["start"], out["end"] = value[0], value[1]
        else:
            out[PARAM[label]] = value
    return out


@pytest.fixture(scope="module")
def client():
    import time
    from api.main import app
    with TestClient(app) as c:
        for _ in range(120):                      # wait for the background store load
            if c.get("/api/status").json()["state"] == "ready":
                break
            time.sleep(0.5)
        yield c


def golden(page: str, combo: str) -> dict:
    return json.loads((GOLDEN / page / f"{combo}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("combo", COMBOS)
def test_overview(client, combo):
    g = golden("overview", combo)
    api = client.get("/api/overview", params=params_for(g["_meta"]["filters"])).json()
    diffs = compare_metrics(g["metrics"], api["metrics"])
    # the key points block is one of the page's markdown elements, verbatim
    if api["key_points"] not in g["markdown"]:
        diffs.append("key points differ from every markdown block Streamlit showed")
    if api["caption"] not in g["captions"]:
        diffs.append("caption differs")
    assert not diffs, "\n".join(diffs)


def test_data_page(client):
    g = golden("data", "default")
    api = client.get("/api/data/status").json()
    diffs = compare_metrics(g["metrics"], api["metrics"])
    for b in api["blocks"]:
        if b not in g["markdown"]:
            diffs.append(f"block not shown by Streamlit: {b[:120]!r}")
    if api["not_in_master_note"] and api["not_in_master_note"] not in g["markdown"]:
        diffs.append("not-in-master note differs")
    frames = g["dataframes"]
    # Streamlit's order: files, SKU matching, SKUs not in Master (first 200), reconciliation, lines per month
    expected = [("files", api["files"], False), ("mapping", api["mapping"], False), ("not in master", api["not_in_master"], False),
                ("reconciliation", api["reconciliation"], "month"), ("lines per month", api["lines_per_month"], "month")]
    assert len(frames) == len(expected), f"Streamlit showed {len(frames)} tables"
    for frame, (name, table, idx) in zip(frames, expected):
        diffs += compare_table(frame, table, name, index_as_column=idx)
    for cap in (api["files_caption"], api["mapping_caption"], api["reconciliation_caption"]):
        if cap not in g["captions"]:
            diffs.append(f"caption differs: {cap[:80]!r}")
    if api["weather"] not in g["markdown"]:
        diffs.append("weather line differs")
    assert not diffs, "\n".join(diffs)
