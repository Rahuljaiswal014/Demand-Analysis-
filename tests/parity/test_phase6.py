"""Phase 6 parity: Monthly reports.  Run:  python -m pytest tests/parity/test_phase6.py -q

1. The six filter combinations against the stored reference: 5 metrics, the dataset table (first 500 rows), the fabric month
   block (by marketplace, by code, by SKU, code x month grid, 4 metrics), and the captions.
(Live checks of every dataset, CSV and the Excel workbook against Streamlit for three months passed before Streamlit was
removed.)
"""
from __future__ import annotations

import json

import pytest

from .compare import GOLDEN, compare_metrics, compare_table
from .test_phase1 import params_for
from .test_phase2 import client  # noqa: F401

PAGE = GOLDEN / "monthly-reports"
CASES = sorted(p.stem for p in PAGE.glob("*.json")) if PAGE.exists() else []


def api_tables(d):
    fb = d["fabric"]
    tables = [("dataset", d["table"])] + ([("fabric by marketplace", fb["by_marketplace"])] if fb["by_marketplace"] else []) + \
             [("fabric by code", fb["by_code"]), ("fabric by SKU", fb["by_sku"]), ("fabric grid", fb["grid"])]
    return tables, d["metrics"] + fb["metrics"], [d["intro"], d["datasets_caption"]] + ([d["head_note"]] if d["head_note"] else [])


@pytest.mark.parametrize("combo", CASES)
def test_monthly(client, combo):  # noqa: F811
    g = json.loads((PAGE / f"{combo}.json").read_text(encoding="utf-8"))
    d = client.get("/api/monthly", params=params_for(g["_meta"]["filters"])).json()
    tables, metrics, texts = api_tables(d)
    diffs = compare_metrics(g["metrics"], metrics)
    if len(tables) != len(g["dataframes"]):
        diffs.append(f"tables: Streamlit {len(g['dataframes'])}, API {len(tables)}")
    for frame, (name, t) in zip(g["dataframes"], tables):
        diffs += compare_table(frame, t, name)
    diffs += [f"text not shown by Streamlit: {t[:110]!r}" for t in texts if t not in g["captions"]]
    assert not diffs, "\n".join(diffs)

