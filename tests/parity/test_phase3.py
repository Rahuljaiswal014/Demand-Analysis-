"""Phase 3 parity: Forecast & suggestions and Future years (ML).  Run:  python -m pytest tests/parity/test_phase3.py -q"""
from __future__ import annotations

import json

import pytest

from .compare import GOLDEN, compare_metrics, compare_table
from .test_phase1 import params_for
from .test_phase2 import client  # noqa: F401  (shared fixture)

CASES = lambda page: sorted(p.stem for p in (GOLDEN / page).glob("*.json")) if (GOLDEN / page).exists() else []


def golden(page, combo):
    return json.loads((GOLDEN / page / f"{combo}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("combo", CASES("forecast-suggestions"))
def test_forecast(client, combo):  # noqa: F811
    g = golden("forecast-suggestions", combo)
    api = client.get("/api/forecast", params=params_for(g["_meta"]["filters"])).json()
    if api.get("empty"):
        assert api["message"] in g["warnings"] + g["info"]
        return
    diffs = compare_metrics(g["metrics"], api["metrics"])
    texts = g["markdown"] + g["captions"]
    for key in ("key_points", "actions", "backtest_note", "caption", "actions_caption"):
        if api[key] not in texts:
            diffs.append(f"{key} differs")
    tables = [api["table"]] if api["table"] else []
    if len(tables) != len(g["dataframes"]):
        diffs.append(f"tables: Streamlit {len(g['dataframes'])}, API {len(tables)}")
    for frame, t in zip(g["dataframes"], tables):
        diffs += compare_table(frame, t, "forecasts")
    assert not diffs, "\n".join(diffs)


def _flatten_multiindex(frame: dict) -> dict:
    """A frame whose index is (region, category) pairs, as the API shows it: two leading columns."""
    return {"columns": ["region", "category"] + list(frame["columns"]), "index": list(range(len(frame["data"]))),
            "data": [list(i) + r for i, r in zip(frame["index"], frame["data"])]}


@pytest.mark.parametrize("combo", CASES("future-years-ml"))
def test_ml(client, combo):  # noqa: F811
    g = golden("future-years-ml", combo)
    api = client.get("/api/ml", params=params_for(g["_meta"]["filters"])).json()
    if api.get("empty"):
        assert api["message"] in g["warnings"] + g["info"]
        return
    diffs = []
    yearly, detail = g["dataframes"]
    diffs += compare_table(yearly, api["yearly"], "yearly", index_as_column="region")
    diffs += compare_table(_flatten_multiindex(detail), api["detail"], "region x category")
    texts = g["markdown"] + g["captions"]
    for key in ("regions_caption", "yearly_caption", "outlook"):         # the validation note appears only after its toggle
        if api[key] not in texts:
            diffs.append(f"{key} differs: {api[key][:90]!r}")
    if api["shape"] and api["shape_caption"] not in texts:
        diffs.append("shape caption differs")
    for k, cap in api["driver_captions"].items():
        if cap not in texts:
            diffs.append(f"{k} caption differs")
    if api["warning"] not in g["warnings"]:
        diffs.append("warning differs")
    assert not diffs, "\n".join(diffs)
