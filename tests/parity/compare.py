"""Compare the API's output with the Streamlit reference captured by tests/parity/capture.py.

Rules (exact parity):
- metrics: same label and the same displayed value, character for character;
- tables: same columns (the frame's own column names) and the same values cell by cell; numbers are equal when they agree
  to `rel` relative tolerance (default 1e-9, i.e. only float noise from a different summation order is accepted);
- texts (key points, captions): identical strings.
Each function returns a list of differences (empty = identical), so a report can list everything at once.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

GOLDEN = Path(__file__).resolve().parent / "golden"


def load_golden(page_slug: str, combo: str) -> dict:
    return json.loads((GOLDEN / page_slug / f"{combo}.json").read_text(encoding="utf-8"))


def _norm(v: Any) -> Any:
    """Streamlit's capture writes a date as '2026-10-08T00:00:00.000'; the API as '2026-10-08'. Same date."""
    if isinstance(v, str) and len(v) >= 19 and v[4] == "-" and v[10] == "T" and v[11:19] == "00:00:00" and v[19:].strip(".0Z") == "":
        return v[:10]
    return v


def _num_equal(a: Any, b: Any, rel: float) -> bool:
    a, b = _norm(a), _norm(b)
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if isinstance(a, float) and math.isnan(a):
            return isinstance(b, float) and math.isnan(b)
        return math.isclose(a, b, rel_tol=rel, abs_tol=1e-9)
    return str(a) == str(b)


def compare_metrics(golden: list[dict], api: list[dict]) -> list[str]:
    diffs = []
    g = [(m["label"], m["value"]) for m in golden]
    a = [(m["label"], m["value"]) for m in api]
    if len(g) != len(a):
        diffs.append(f"metric count: Streamlit {len(g)}, API {len(a)}")
    for (gl, gv), (al, av) in zip(g, a):
        if gl != al or gv != av:
            diffs.append(f"metric: Streamlit {gl!r}={gv!r}, API {al!r}={av!r}")
    return diffs


def compare_table(golden_frame: dict, api_table: dict, name: str = "table", rel: float = 1e-9, index_as_column: bool | str = False) -> list[str]:
    """golden_frame: a frame as captured ({columns, index, data}); api_table: {columns: [{key,...}], rows}. `index_as_column`:
    the frame's index is shown as the first column (a string gives that column its name, as the API does)."""
    gcols = list(golden_frame["columns"])
    gdata = golden_frame["data"]
    if index_as_column:
        gcols = [index_as_column if isinstance(index_as_column, str) else "index"] + gcols
        gdata = [[i] + r for i, r in zip(golden_frame["index"], gdata)]
    acols = [c["key"] for c in api_table["columns"]]
    diffs = []
    if gcols != acols:
        diffs.append(f"{name}: columns differ\n  Streamlit {gcols}\n  API       {acols}")
        return diffs
    if len(gdata) != len(api_table["rows"]):
        diffs.append(f"{name}: row count Streamlit {len(gdata)}, API {len(api_table['rows'])}")
    shown = 0
    for i, (gr, ar) in enumerate(zip(gdata, api_table["rows"])):
        for col, gv, av in zip(gcols, gr, ar):
            if not _num_equal(gv, av, rel):
                diffs.append(f"{name}: row {i} column {col!r}: Streamlit {gv!r}, API {av!r}")
                shown += 1
                if shown >= 20:
                    diffs.append(f"{name}: further differences not listed")
                    return diffs
    return diffs


def compare_texts(golden: list[str], api: list[str], name: str = "text") -> list[str]:
    diffs = []
    if len(golden) != len(api):
        diffs.append(f"{name}: count Streamlit {len(golden)}, API {len(api)}")
    for i, (g, a) in enumerate(zip(golden, api)):
        if g != a:
            diffs.append(f"{name} {i}:\n  Streamlit {g[:300]!r}\n  API       {a[:300]!r}")
    return diffs
