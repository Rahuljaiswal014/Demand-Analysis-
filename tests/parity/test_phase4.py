"""Phase 4 parity: Fabric consumption, every tab, against the Streamlit reference.  Run:  python -m pytest tests/parity/test_phase4.py -q

Streamlit renders all ten tabs at once, so a capture holds every tab's tables in page order. The API is asked for each tab with
the same filters and marketplace pick, and the tables are lined up in the same order:
  By fabric code (all codes, the first code's products) · By marketplace (summary, items without SKU, month grid, every code,
  SKU matching) · By type & family (product type) · Over time (default series) · Requirement · Long range · Coverage (coverage,
  products not in the sheet) · SKUs without fabric data (by category, by priority, the list) · By month (by marketplace, by code,
  by SKU, code x month grid).
Metrics in page order: summary 5, requirement 3, SKUs without fabric data 4, By month 4.
"""
from __future__ import annotations

import json

import pytest

from .compare import GOLDEN, compare_metrics, compare_table
from .test_phase1 import params_for
from .test_phase2 import client  # noqa: F401  (shared fixture)

PAGE = GOLDEN / "fabric-consumption"
CASES = sorted(p.stem for p in PAGE.glob("*.json")) if PAGE.exists() else []


def api_tables(c, params, ctl=None):
    """(name, table, index column) in Streamlit's page order, plus metrics, texts and info boxes. `ctl` = page control settings
    (code, over_time, horizon, level, month, missing), as the controls test sets them in Streamlit."""
    ctl = ctl or {}
    get = lambda path, **extra: c.get(path, params={**params, **extra}).json()
    s = get("/api/fabric")
    if s.get("empty"):
        return s, [], [], [], [s["message"]], {}
    tables, metrics, texts, infos = [], list(s["metrics"]), [s["caption"], s["key_points"]], []
    bc = get("/api/fabric/by-code")
    if bc["table"]:
        tables.append(("by fabric code", bc["table"], False))
        lk = get("/api/fabric/code", code=ctl.get("code", bc["codes"][0]))
        tables.append(("code lookup", lk["products"], False))
        texts.append(lk["caption"])
    else:
        infos.append(bc["info"])
    if "By marketplace" in s["tabs"]:
        bm = get("/api/fabric/by-marketplace")
        tables.append(("marketplace summary", bm["summary"], False))
        if bm["items"]:
            tables.append(("items without SKU", bm["items"]["table"], False))
            texts.append(bm["items"]["note"])
        tables += [("month x marketplace", bm["months"], False), ("codes x marketplace", bm["codes"], False)]
        if bm["mapping"]:
            tables.append(("SKU matching", bm["mapping"], False))
            texts.append(bm["mapping_caption"])
        texts += [bm["summary_caption"], bm["downloads_caption"], bm["months_caption"]]
    tf = get("/api/fabric/type-family")
    tables.append(("product type", tf["by_product_type"], False))
    ot = get("/api/fabric/over-time", **ctl.get("over_time", {}))
    tables.append(("over time", ot["table"], False))
    if "note" in ot:
        texts.append(ot["note"])
    rq = get("/api/fabric/requirement", horizon=ctl.get("horizon", 12))
    if rq["table"]:
        tables.append(("requirement", rq["table"], False))
        metrics += rq["metrics"]
        texts.append(rq["caption"])
    else:
        infos.append(rq["info"])
    lr = get("/api/fabric/long-range")
    tables.append(("long range", lr["table"], "key"))
    texts.append(lr["caption"])
    bp = get("/api/fabric/by-place", level=ctl.get("level", "region"))
    if bp["info"]:
        infos.append(bp["info"])
    if bp["no_place"]:
        texts.append(bp["no_place"])
    cv = get("/api/fabric/coverage")
    tables += [("coverage", cv["coverage"], False), ("products not in sheet", cv["missing"], False)]
    texts.append(cv["caption"])
    ms = get("/api/fabric/missing", **ctl.get("missing", {}))
    tables += [("missing by category", ms["by_category"], False), ("missing by priority", ms["by_priority"], False), ("missing SKUs", ms["table"], False)]
    metrics += ms["metrics"]
    texts += [ms["caption"], ms["note"]]
    mo = get("/api/fabric/month", month=ctl.get("month", s["months"][1]))
    metrics += mo["metrics"]
    if mo["by_marketplace"]:
        tables.append(("month by marketplace", mo["by_marketplace"], False))
    tables += [("month by code", mo["by_code"], False), ("month by SKU", mo["by_sku"], False), ("month grid", mo["grid"], False)]
    extra = {"by_code": bc, "lookup": lk if bc["table"] else None, "by_marketplace": bm if "By marketplace" in s["tabs"] else None,
             "type_family": tf, "over_time": ot, "by_place": bp, "missing": ms, "month": mo}
    return s, tables, metrics, texts, infos, extra


@pytest.mark.parametrize("combo", CASES)
def test_fabric(client, combo):  # noqa: F811
    g = json.loads((PAGE / f"{combo}.json").read_text(encoding="utf-8"))
    params = params_for(g["_meta"]["filters"])
    if g["_meta"]["state"].get("fab_mkts"):
        params["mkts"] = ",".join(g["_meta"]["state"]["fab_mkts"])
    s, tables, metrics, texts, infos, _ = api_tables(client, params)
    if s.get("empty"):
        assert s["message"] in g["info"] + g["warnings"], f"API: {s['message']!r}; Streamlit: {g['info'] + g['warnings']}"
        return
    diffs = compare_metrics(g["metrics"], metrics)
    if len(tables) != len(g["dataframes"]):
        diffs.append(f"tables: Streamlit {len(g['dataframes'])}, API {len(tables)}: {[n for n, _, _ in tables]}")
    for frame, (name, t, idx) in zip(g["dataframes"], tables):
        diffs += compare_table(frame, t, name, index_as_column=idx)
    shown = g["markdown"] + g["captions"]
    for t in texts:
        if not any(t in x for x in shown):
            diffs.append(f"text not shown by Streamlit: {t[:110]!r}")
    for i in infos:
        if i not in g["info"]:
            diffs.append(f"info not shown by Streamlit: {i[:110]!r}")
    assert not diffs, "\n".join(diffs)
