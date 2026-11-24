"""Read the data out of Streamlit's Plotly charts (AppTest), for comparing with the API's chart and heat-table payloads.

Plotly 6 sends numeric arrays as {"dtype": "f8", "bdata": "<base64>"}; `arr` decodes them (2-D arrays carry a "shape")."""
from __future__ import annotations

import base64
import json

import numpy as np


def arr(v):
    if isinstance(v, dict) and "bdata" in v:
        a = np.frombuffer(base64.b64decode(v["bdata"]), dtype=np.dtype(v["dtype"]))
        if "shape" in v:
            a = a.reshape([int(s) for s in str(v["shape"]).split(",")])
        return a.tolist()
    return v


def charts(at) -> list[dict]:
    """Every Plotly chart on the page: [{"traces": [{type, name, x, y, z}], "layout": ...}] with arrays decoded."""
    out = []
    for c in at.get("plotly_chart"):
        spec = json.loads(c.proto.spec)
        out.append({"traces": [{"type": t.get("type"), "name": t.get("name"), "x": arr(t.get("x")), "y": arr(t.get("y")), "z": arr(t.get("z")),
                                "orientation": t.get("orientation")} for t in spec["data"]], "layout": spec.get("layout", {})})
    return out


def close(a, b, rel=1e-9) -> bool:
    if a is None or b is None:
        return a is None and b is None
    try:
        fa, fb = float(a), float(b)
    except (TypeError, ValueError):
        return str(a) == str(b)
    if np.isnan(fa) or np.isnan(fb):
        return np.isnan(fa) and np.isnan(fb)
    return abs(fa - fb) <= rel * max(1.0, abs(fa), abs(fb))


def compare_heat(chart: dict, payload: dict, name: str) -> list[str]:
    """A Streamlit heatmap (z rows = y labels, columns = x labels) against a heat payload (rows, cols, values)."""
    t = chart["traces"][0]
    diffs = []
    ys, xs, z = [str(v) for v in t["y"]], [str(v) for v in t["x"]], t["z"]
    if ys != payload["rows"]:
        diffs.append(f"{name}: rows Streamlit {ys[:6]} API {payload['rows'][:6]}")
    if [x.replace("<br>", " ") for x in xs] != [c.replace("<br>", " ") for c in payload["cols"]]:
        diffs.append(f"{name}: columns Streamlit {xs[:6]} API {payload['cols'][:6]}")
    if not diffs:
        for i, (r1, r2) in enumerate(zip(z, payload["values"])):
            for j, (a, b) in enumerate(zip(r1, r2)):
                if not close(a, b):
                    diffs.append(f"{name}: [{ys[i]}, {xs[j]}] Streamlit {a} API {b}")
    return diffs[:15]


def compare_lines(chart: dict, payload: dict, name: str) -> list[str]:
    """Streamlit line chart (one scatter trace per series) against a lines payload (x, series[name, values])."""
    diffs = []
    st_names = [t["name"] for t in chart["traces"]]
    api_names = [s["name"] for s in payload["series"]]
    if st_names != api_names:
        return [f"{name}: series Streamlit {st_names} API {api_names}"]
    for t, s in zip(chart["traces"], payload["series"]):
        xs = [str(x)[:10] for x in t["x"]]
        if xs != payload["x"]:
            diffs.append(f"{name}/{s['name']}: x Streamlit {xs[:3]}..{xs[-1:]} ({len(xs)}) API {payload['x'][:3]}..{payload['x'][-1:]} ({len(payload['x'])})")
            continue
        bad = [(x, a, b) for x, a, b in zip(xs, t["y"], s["values"]) if not close(a, b)]
        if bad:
            diffs.append(f"{name}/{s['name']}: {len(bad)} points differ, first {bad[0]}")
    return diffs


def compare_hbar(chart: dict, labels: list, values: list, name: str) -> list[str]:
    """Horizontal bar chart (y = labels, x = values) against label/value lists, in the same order."""
    t = chart["traces"][0]
    ys, xs = [str(v) for v in t["y"]], t["x"]
    if t.get("orientation") != "h":
        ys, xs = [str(v) for v in t["x"]], t["y"]
    pairs_st = sorted(zip(ys, xs))
    pairs_api = sorted(zip(map(str, labels), values))
    if [p[0] for p in pairs_st] != [p[0] for p in pairs_api]:
        return [f"{name}: labels Streamlit {ys[:6]} API {list(labels)[:6]}"]
    return [f"{name}: {a[0]} Streamlit {a[1]} API {b[1]}" for a, b in zip(pairs_st, pairs_api) if not close(a[1], b[1])][:10]
