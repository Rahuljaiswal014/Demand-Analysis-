"""Phase 6 parity: Monthly reports.  Run:  python -m pytest tests/parity/test_phase6.py -q

1. The six filter combinations against the stored reference: 5 metrics, the dataset table (first 500 rows), the fabric month
   block (by marketplace, by code, by SKU, code x month grid, 4 metrics), and the captions.
2. Live, per month (latest, an older month, All months): every dataset in the picker, its table on screen and its CSV download
   byte for byte; the Excel workbook sheet by sheet, cell by cell (an .xlsx file carries its creation time, so its raw bytes
   differ between any two saves; the content must not); and the fabric block's downloads byte for byte.
"""
from __future__ import annotations

import io
import json
import warnings

import pandas as pd
import pytest

from .compare import GOLDEN, compare_metrics, compare_table
from .test_phase1 import params_for
from .test_phase2 import client  # noqa: F401
from .test_phase4_downloads import streamlit_files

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


def workbook_diffs(a: bytes, b: bytes) -> list[str]:
    xa, xb = pd.read_excel(io.BytesIO(a), sheet_name=None), pd.read_excel(io.BytesIO(b), sheet_name=None)
    if list(xa) != list(xb):
        return [f"workbook sheets: Streamlit {list(xa)}, API {list(xb)}"]
    out = []
    for name in xa:
        try:
            pd.testing.assert_frame_equal(xa[name], xb[name], check_exact=True)
        except AssertionError as e:
            out.append(f"workbook sheet {name!r}: {str(e)[:200]}")
    return out


@pytest.mark.parametrize("month", ["latest", "2026-02", "All months"])
def test_monthly_live(client, month):  # noqa: F811
    from streamlit.testing.v1 import AppTest

    from .capture import APP
    warnings.filterwarnings("ignore")
    d0 = client.get("/api/monthly").json()
    m = d0["months"][1] if month == "latest" else month
    at = AppTest.from_file(APP, default_timeout=2400)
    at.query_params["page"] = "Monthly reports"
    at.session_state["rep_month"] = m
    diffs = []
    for i, ds in enumerate(d0["datasets"]):
        name = ds["name"]
        at.session_state["rep_dataset"] = name
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        d = client.get("/api/monthly", params={"month": m, "dataset": name}).json()
        diffs += compare_table(json.loads(at.dataframe[0].value.to_json(orient="split", date_format="iso", default_handler=str)), d["table"], f"{m} / {name}")
        files = {fn: data for _, fn, data in streamlit_files(at)}
        r = client.get("/api/monthly/dataset.csv", params={"month": m, "dataset": name})
        if r.content != files.get(d["csv_name"]):
            diffs.append(f"{m} / {name}: CSV differs (Streamlit {len(files.get(d['csv_name'], b'')):,} bytes, API {len(r.content):,})")
        if i == 0:   # the workbook and the fabric block's files do not depend on the dataset picked
            diffs += workbook_diffs(files[d["workbook_name"]], client.get("/api/monthly/workbook.xlsx", params={"month": m}).content)
            for which, fn in (("code", f"fabric_by_code_{d['tag']}.csv"), ("sku", f"fabric_by_sku_{d['tag']}.csv"),
                              ("grid", "fabric_by_code_and_month.csv"), ("marketplace", f"fabric_by_code_and_marketplace_{d['tag']}.csv")):
                if fn in files:
                    r = client.get("/api/fabric/month.csv", params={"month": m, "which": which})
                    if r.content != files[fn]:
                        diffs.append(f"{m}: {fn} differs")
            expected = {d["csv_name"], d["workbook_name"], f"fabric_by_code_{d['tag']}.csv", f"fabric_by_sku_{d['tag']}.csv",
                        "fabric_by_code_and_month.csv", f"fabric_by_code_and_marketplace_{d['tag']}.csv"}
            if set(files) != expected:
                diffs.append(f"{m}: Streamlit offers {sorted(files)}, expected {sorted(expected)}")
    print(f"{m}: {len(d0['datasets'])} datasets compared")
    assert not diffs, "\n".join(diffs)
