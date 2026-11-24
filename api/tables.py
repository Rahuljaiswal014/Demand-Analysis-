"""DataFrame -> JSON table, CSV downloads, and the label / number helpers app.py uses, so wording and figures match."""
from __future__ import annotations

import io
import json
import re
from typing import Any

import numpy as np
import pandas as pd
from fastapi.responses import StreamingResponse

from .schemas import Column, Table


def pretty(name) -> str:
    """snake_case column name -> readable header (app.py `pretty`)."""
    t = str(name).replace("_pct", " %").replace("pct_", "% ").replace("_", " ").strip()
    for a, b in (("asp", "avg price"), ("4w", "4 wk"), ("26w", "26 wk"), ("sku", "SKU"), ("asin", "ASIN")):
        t = re.sub(rf"\b{a}\b", b, t)
    return t[:1].upper() + t[1:]


def inr(v: float) -> str:
    """Rupees as the dashboard shows them (app.py `inr`)."""
    if v >= 1e7:
        return f"₹{v / 1e7:,.2f} Cr"
    if v >= 1e5:
        return f"₹{v / 1e5:,.1f} L"
    return f"₹{v:,.0f}"


def _kind(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "bool"
    if pd.api.types.is_numeric_dtype(s):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    return "text"


def to_table(df: pd.DataFrame, labels: dict[str, str] | None = None, formats: dict[str, str] | None = None, index: bool = False,
             limit: int | None = None) -> Table:
    """A frame as a Table: columns with labels (the caller's, else `pretty`), types and display formats, rows as lists.
    NaN / NaT become null; timestamps become ISO dates (or date-times when they carry a time)."""
    frame = df.reset_index() if index else df
    total = len(frame)
    if limit is not None:
        frame = frame.head(limit)
    labels, formats = labels or {}, formats or {}
    cols = [Column(key=str(c), label=labels.get(str(c), pretty(c)), type=_kind(frame[c]), format=formats.get(str(c))) for c in frame.columns]
    # pandas' JSON writer handles numpy scalars, NaN -> null and timestamps in one fast pass
    payload = json.loads(frame.to_json(orient="split", date_format="iso", date_unit="ms", index=False, default_handler=str))
    rows = payload["data"]
    for r in rows:                                    # ISO midnight timestamps (also inside text columns) read better as plain dates
        for j, v in enumerate(r):
            if isinstance(v, str) and v[4:5] == "-" and (len(v) == 19 and v.endswith("T00:00:00") or len(v) == 23 and v.endswith("T00:00:00.000")):
                r[j] = v[:10]
    return Table(columns=cols, rows=rows, total=total)


def csv_response(df: pd.DataFrame, filename: str, index: bool = False) -> StreamingResponse:
    """The same CSV the Streamlit download button gives (`df.to_csv(index=...)`), as a file download."""
    data = df.to_csv(index=index).encode()
    return StreamingResponse(io.BytesIO(data), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{_safe_name(filename)}"'})


def _safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._ -]", "_", name)[:120] or "download.csv"


def scalar(v: Any) -> Any:
    """numpy / pandas scalar -> plain JSON value."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return v
