"""Small helpers the page services share (app.py's `with_title`, `heat`, `lines`, `top_n_plus_other` data side)."""
from __future__ import annotations

import math
import re

import numpy as np
import pandas as pd

from demand import analytics as A

EMPTY = {"empty": True, "message": "No sales match these filters."}   # app.py stops every page with this when D is empty


def with_title(store, df: pd.DataFrame, item: str, col: str | None = None) -> pd.DataFrame:
    """Add a readable product title next to a sku / main_sku column (app.py `with_title`)."""
    col = col or item
    if item not in ("main_sku", "sku") or col not in df.columns:
        return df
    out = df.copy()
    out.insert(out.columns.get_loc(col) + 1, "title" if col == item else f"{col}_title", out[col].map(store.sku_title).str[:70])
    return out


def _num(v):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _head(c) -> str:
    """Column heading as app.py `heat` shows it: months as 'Oct 25'."""
    c = str(c)
    return pd.Period(c).strftime("%b %y") if re.fullmatch(r"\d{4}-\d{2}", c) else c


def heat_payload(df: pd.DataFrame, mid: float | None = None, fmt: str = "int") -> dict:
    """A labelled matrix for the colour-shaded table that replaces app.py's heatmaps. `mid` = the neutral value of a diverging
    scale (100 for indices); without it the scale is sequential. The colour range follows app.py: up to 2.2x the midpoint."""
    vals = df.to_numpy(dtype=float)
    top = float(np.nanmax(vals)) if vals.size and not np.isnan(vals).all() else 0.0
    rng = None
    if mid:
        zmax = min(max(top, mid * 1.2), 2.2 * mid)
        rng = [max(0.0, 2 * mid - zmax), zmax]
    return {"rows": [str(i) for i in df.index], "cols": [_head(c) for c in df.columns],
            "values": [[_num(v) for v in row] for row in vals.tolist()], "mid": mid, "range": rng, "format": fmt}


def lines_payload(df: pd.DataFrame, colors: dict | None = None) -> dict:
    """Wide frame (index = x, one column per series) as chart series (app.py `lines`)."""
    x = [f"{i:%Y-%m-%d}" if isinstance(i, pd.Timestamp) else str(i) for i in df.index]
    return {"x": x, "series": [{"name": str(c), "values": [_num(v) for v in df[c]], "color": (colors or {}).get(c)} for c in df.columns]}


def top_n_plus_other(d: pd.DataFrame, by: str, n: int = 7) -> pd.DataFrame:
    """Weekly units for the n largest groups, the rest folded into one 'Other' series (app.py)."""
    w = A.weekly_matrix(d, by).T
    order = w.sum().sort_values(ascending=False).index
    out = w[order[:n]].copy()
    if len(order) > n:
        out[f"Other {by.replace('_', ' ')}s" if by != "category" else "Other categories"] = w[order[n:]].sum(axis=1)
    return out


def category_color_index(store, name: str) -> int | None:
    """app.py CAT_COLOR: the first 7 categories by all-time units get series colours 0-6, the rest the muted colour (None)."""
    try:
        i = list(store.categories).index(name)
    except ValueError:
        return None
    return i if i < 7 else None
