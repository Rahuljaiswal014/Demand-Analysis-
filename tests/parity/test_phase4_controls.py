"""Phase 4 parity, part 2: the Fabric page's own controls and its charts.  Run:  python -m pytest tests/parity/test_phase4_controls.py -q

Each case runs Streamlit live (AppTest) with page controls set through their widget keys, then asks the API for the same thing
and compares every table, metric and note (same lining-up as test_phase4), and the data behind the charts Streamlit draws:
the code's weekly metres, the marketplace heatmaps, type and family bars, the Over time lines, By place bars and mix, the SKU
ranges, and the month's metres by marketplace. Nothing is stored: the reference is computed fresh on every run.
"""
from __future__ import annotations

import warnings

import pytest

from .capture import APP, capture
from .charts import charts, compare_heat, compare_hbar, compare_lines
from .compare import compare_metrics, compare_table
from .test_phase2 import client  # noqa: F401
from .test_phase4 import api_tables

# name -> (Streamlit session state, API control settings, marketplaces or None for all)
CASES = {
    "all_default": ({}, {}, None),
    "code_third": ({"fab_code": "FAB-0085"}, {"code": "FAB-0085"}, None),
    "family_series": ({"fab_dim": "fabric_family"}, {"over_time": {"series": "fabric_family"}}, None),
    "code_series": ({"fab_dim": "fabric_code"}, {"over_time": {"series": "fabric_code"}}, None),
    "code_series_filtered": ({"fab_dim": "fabric_code", "fot_type": ["Sheer"], "fot_find": "fab-00", "fot_order": "Fabric code (A to Z)", "fot_used": True},
                             {"over_time": {"series": "fabric_code", "ftype": ["Sheer"], "find": "FAB-00", "order": "Fabric code (A to Z)", "used_only": True}}, None),
    "code_series_latest": ({"fab_dim": "fabric_code", "fot_order": "Latest month (Oct 26)"},
                           {"over_time": {"series": "fabric_code", "order": "Latest month (Oct 26)"}}, None),
    "horizon_4": ({"fab_h": 4}, {"horizon": 4}, None),
    "horizon_16": ({"fab_h": 16}, {"horizon": 16}, None),
    "place_state": ({"fab_place": "state"}, {"level": "state"}, None),
    "place_district": ({"fab_place": "district"}, {"level": "district"}, None),
    "month_all": ({"fab_month": "All months"}, {"month": "All months"}, None),
    "month_march": ({"fab_month": "2026-03"}, {"month": "2026-03"}, None),
    "missing_filtered": ({"ms_cat": ["Curtain"], "ms_pri": ["1 High", "2 Medium"], "ms_kind": ["No data"], "ms_find": "hm162"},
                         {"missing": {"cat": ["Curtain"], "priority": ["1 High", "2 Medium"], "kind": ["No data"], "find": "hm162"}}, None),
    "amazon_district": ({"fab_place": "district", "fab_month": "2025-12"}, {"level": "district", "month": "2025-12"}, ["Amazon"]),
    "blinkit_month": ({"fab_month": "2026-06", "fab_place": "state"}, {"month": "2026-06", "level": "state"}, ["Blinkit"]),
    "flipkart_myntra_series": ({"fab_dim": "fabric_family", "fab_h": 8}, {"over_time": {"series": "fabric_family"}, "horizon": 8}, ["Flipkart", "Myntra"]),
}


def run_streamlit(state: dict, mkts):
    from streamlit.testing.v1 import AppTest
    warnings.filterwarnings("ignore")
    at = AppTest.from_file(APP, default_timeout=2400)
    at.query_params["page"] = "Fabric consumption"
    if mkts:
        at.session_state["fab_mkts"] = mkts
    for k, v in state.items():
        at.session_state[k] = v
    at.run()
    return at


def chart_checks(ch: list[dict], extra: dict) -> list[str]:
    """Match each Streamlit chart to the API payload that replaces it (by kind and order, as app.py draws them)."""
    diffs = []
    heats = [c for c in ch if c["traces"][0]["type"] == "heatmap"]
    scat = [c for c in ch if c["traces"][0]["type"] == "scatter"]
    bars = [c for c in ch if c["traces"][0]["type"] == "bar"]
    want_heats = ([extra["by_marketplace"][k] for k in ("top_codes", "type_mix", "category_mix")] if extra["by_marketplace"] else []) \
        + ([extra["by_place"]["mix"]] if extra["by_place"].get("mix") else [])
    if len(heats) != len(want_heats):
        diffs.append(f"heatmaps: Streamlit {len(heats)}, API {len(want_heats)}")
    for i, (c, p) in enumerate(zip(heats, want_heats)):
        diffs += compare_heat(c, p, f"heatmap {i}")
    want_lines = ([extra["lookup"]["weekly"]] if extra["lookup"] else []) + ([extra["over_time"]["lines"]] if extra["over_time"].get("lines") else [])
    if len(scat) != len(want_lines):
        diffs.append(f"line charts: Streamlit {len(scat)}, API {len(want_lines)}")
    for i, (c, p) in enumerate(zip(scat, want_lines)):
        diffs += compare_lines(c, p, f"lines {i}")

    def rows(t, label, value):
        keys = [c["key"] for c in t["columns"]]
        i, j = keys.index(label), keys.index(value)
        return [r[i] for r in t["rows"]], [r[j] for r in t["rows"]]
    by_labels = {tuple(sorted(map(str, c["traces"][0]["y"]))): c for c in bars}
    want_bars = [("type bar", *rows(extra["type_family"]["by_type"], "fabric_type", "metres")),
                 ("family bar", *rows(extra["type_family"]["by_family"], "fabric_family", "metres")),
                 ("SKU ranges", *rows(extra["missing"]["ranges"], "sku_range", "units_year"))]
    if extra["by_place"].get("table"):
        t = extra["by_place"]["table"]
        lvl = t["columns"][0]["key"]
        want_bars.append(("by place bar", *rows(t, lvl, "metres")))
    if extra["month"].get("marketplace_bar"):
        mb = extra["month"]["marketplace_bar"]
        want_bars.append(("month by marketplace", [x["label"] for x in mb], [x["value"] for x in mb]))
    for name, labels, values in want_bars:
        c = by_labels.get(tuple(sorted(map(str, labels))))
        if c is None:
            diffs.append(f"{name}: no Streamlit bar chart with labels {labels[:5]}")
        else:
            diffs += compare_hbar(c, labels, values, name)
    return diffs


@pytest.mark.parametrize("case", list(CASES))
def test_fabric_controls(client, case):  # noqa: F811
    state, ctl, mkts = CASES[case]
    at = run_streamlit(state, mkts)
    assert not at.exception, [e.value for e in at.exception]
    g = capture(at)
    params = {"mkts": ",".join(mkts)} if mkts else {}
    s, tables, metrics, texts, infos, extra = api_tables(client, params, ctl)
    if s.get("empty"):
        assert s["message"] in g["info"]
        return
    diffs = compare_metrics(g["metrics"], metrics)
    if len(tables) != len(g["dataframes"]):
        diffs.append(f"tables: Streamlit {len(g['dataframes'])}, API {len(tables)}: {[n for n, _, _ in tables]}")
    for frame, (name, t, idx) in zip(g["dataframes"], tables):
        diffs += compare_table(frame, t, name, index_as_column=idx)
    shown = g["markdown"] + g["captions"]
    diffs += [f"text not shown by Streamlit: {t[:110]!r}" for t in texts if not any(t in x for x in shown)]
    diffs += [f"info not shown by Streamlit: {i[:110]!r}" for i in infos if i not in g["info"]]
    diffs += chart_checks(charts(at), extra)
    assert not diffs, "\n".join(diffs)
