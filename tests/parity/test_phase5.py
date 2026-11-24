"""Phase 5 parity: Outsourced stock, all six tabs, against the Streamlit reference.  Run:  python -m pytest tests/parity/test_phase5.py -q

Tables in Streamlit's page order (all tabs render at once): status, category · reorder list (if any SKU at risk) · not moving
(if any) · ready vs virtual (relation, maker-dependent demand, stock not offered) · sourcing share, units by month · matching,
classification, punctuation matches (if any), sheet SKUs without sales, on both sheets (if any), ranges on neither sheet, stock
change (if two snapshots). Also the downloads, byte for byte against what app.py would write from the same frames, and
every subheader, caption and message.
"""
from __future__ import annotations

import json

import pytest

from .compare import GOLDEN, compare_metrics, compare_table
from .test_phase1 import params_for
from .test_phase2 import client  # noqa: F401

PAGE = GOLDEN / "outsourced-stock"
CASES = sorted(p.stem for p in PAGE.glob("*.json")) if PAGE.exists() else []


def api_view(d):
    tables, metrics, texts, notes = [], list(d["metrics"]), [d["caption"], d["key_points"]], []
    h, r, i, rv, s, m = d["health"], d["reorder"], d["idle"], d["ready_virtual"], d["sourcing"], d["mapping"]
    tables += [("status", h["status"], False), ("category", h["category"], False)]
    if r["table"]:
        tables.append(("reorder list", r["table"], False))
        metrics += r["metrics"]
        texts.append(r["caption"])
    else:
        notes.append(r["success"])
    if i["table"]:
        tables.append(("not moving", i["table"], False))
        texts.append(i["caption"])
    else:
        notes.append(i["success"])
    tables += [("relation", rv["relation"], False), ("maker dependent", rv["dep"], False), ("not offered", rv["unl"], False),
               ("sourcing share", s["share"], False), ("units by month", s["months"], "sourcing"),
               ("match", m["match"], False), ("classified", m["classified"], False)]
    if m["loose"]:
        tables.append(("punctuation", m["loose"], False))
    tables.append(("no sales", m["nos"], False))
    if m["both"]:
        tables.append(("both sheets", m["both"], False))
    tables.append(("neither sheet", m["unc"], False))
    if m["changes"]:
        tables.append(("stock change", m["changes"], False))
    texts += [rv["caption"], s["caption"], m["caption"]]
    subheaders = [r["title"], i["title"], rv["dep_title"], rv["unl_title"], m["nos_title"], m["unc_title"]] + \
                 [t for t, x in ((m["loose_title"], m["loose"]), (m["both_title"], m["both"]), (m["changes_title"], m["changes"])) if x]
    return tables, metrics, texts, notes, subheaders


@pytest.mark.parametrize("combo", CASES)
def test_outsource(client, combo):  # noqa: F811
    g = json.loads((PAGE / f"{combo}.json").read_text(encoding="utf-8"))
    params = params_for(g["_meta"]["filters"])
    d = client.get("/api/outsource", params=params).json()
    if d.get("empty"):
        assert d["message"] in g["warnings"], f"API: {d['message']!r}; Streamlit: {g['warnings']}"
        return
    tables, metrics, texts, notes, subheaders = api_view(d)
    diffs = compare_metrics(g["metrics"], metrics)
    if len(tables) != len(g["dataframes"]):
        diffs.append(f"tables: Streamlit {len(g['dataframes'])}, API {len(tables)}: {[n for n, _, _ in tables]}")
    for frame, (name, t, idx) in zip(g["dataframes"], tables):
        diffs += compare_table(frame, t, name, index_as_column=idx)
    shown = g["markdown"] + g["captions"]
    diffs += [f"text not shown by Streamlit: {t[:110]!r}" for t in texts if not any(t in x for x in shown)]
    diffs += [f"subheader not in Streamlit: {t!r}" for t in subheaders if t not in g["subheaders"]]
    assert not diffs, "\n".join(diffs)


@pytest.mark.parametrize("cats", [[], ["Bedsheet", "Cushion Cover"]])
def test_outsource_downloads(client, cats):  # noqa: F811
    """Streamlit's own download bytes (read from AppTest's media store) against the API's CSVs."""
    import warnings

    from streamlit.testing.v1 import AppTest

    from .capture import APP
    from .test_phase4_downloads import streamlit_files
    warnings.filterwarnings("ignore")
    at = AppTest.from_file(APP, default_timeout=2400)
    at.query_params["page"] = "Outsourced stock"
    at.run()
    if cats:
        next(w for w in at.sidebar.multiselect if w.label == "Category").set_value(cats)
        at.run()
    assert not at.exception
    files = {name: data for _, name, data in streamlit_files(at)}
    assert set(files) == {"outsource_reorder_list.csv", "outsource_stock.csv"}, files.keys()
    params = {"category": cats} if cats else {}
    for name, which in (("outsource_reorder_list.csv", "reorder"), ("outsource_stock.csv", "stock")):
        r = client.get(f"/api/outsource/{which}.csv", params=params)
        assert r.status_code == 200 and r.content == files[name], f"{name}: Streamlit {len(files[name]):,} bytes, API {len(r.content):,}"
