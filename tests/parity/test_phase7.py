"""Phase 7 parity: the Claude features. Run:  python -m pytest tests/parity/test_phase7.py -q

Claude's wording differs on every call, so what must match is what Claude is GIVEN: the same tables (cell for cell, same
names, same order) and the same instructions. The Claude functions in demand/ai.py are replaced by recorders in both apps
(no API call, no cost): Streamlit's buttons are clicked live in AppTest, the API is asked for the same view, and the two
recordings are compared.
"""
from __future__ import annotations

import warnings

import pandas as pd
import pytest

from demand import ai

from .capture import APP
from .test_phase2 import client  # noqa: F401

# Streamlit page, brief key, API path (default controls on both sides)
BRIEFS = [("Overview", "overview", "/overview"), ("Demand calendar", "calendar", "/calendar"), ("Most & least ordered", "ranks", "/ranking"),
          ("Geography", "geo", "/geography"), ("Trends", "trends", "/trends"), ("Season & climate", "climate", "/climate"),
          ("Lifecycle", "lifecycle", "/lifecycle"), ("Future years (ML)", "outlook", "/ml"), ("Fabric consumption", "fabric", "/fabric"),
          ("Outsourced stock", "outsource", "/outsource")]
FILTERS = {"all": ({}, {}), "curtain_south": ({"Category": ["Bedsheet", "Curtain"], "Region": ["South"]}, {"category": ["Bedsheet", "Curtain"], "region": ["South"]})}


class Recorder:
    """Stands in for the Claude functions: keeps what each would have been sent."""

    def __init__(self, monkeypatch):
        self.calls: list[tuple[str, dict, str]] = []
        monkeypatch.setattr(ai, "brief", lambda tables, focus: self._keep("brief", tables, focus))
        monkeypatch.setattr(ai, "suggestions", lambda tables: self._keep("suggestions", tables, ai.SUGGEST_FOCUS))
        monkeypatch.setattr(ai, "plan", lambda tables, goal, key: self._keep(f"plan:{key}", tables, goal))

    def _keep(self, kind, tables, focus):
        self.calls.append((kind, tables, focus))
        return "(recorded, no Claude call)"

    def take(self):
        out, self.calls = self.calls, []
        return out


def same_tables(a: dict, b: dict, where: str) -> list[str]:
    diffs = []
    if list(a) != list(b):
        return [f"{where}: table names differ\n  Streamlit {list(a)}\n  API       {list(b)}"]
    for name in a:
        x, y = a[name], b[name]
        if isinstance(x, pd.Series):
            x = x.to_frame()
        if isinstance(y, pd.Series):
            y = y.to_frame()
        try:
            pd.testing.assert_frame_equal(x, y, check_exact=False, rtol=1e-12, check_dtype=False)
        except AssertionError as e:
            diffs.append(f"{where} / {name!r}: {str(e)[:300]}")
    return diffs


def streamlit(page: str, sidebar: dict):
    from streamlit.testing.v1 import AppTest
    warnings.filterwarnings("ignore")
    at = AppTest.from_file(APP, default_timeout=2400)
    at.query_params["page"] = page
    at.run()
    for label, value in sidebar.items():
        next(w for w in at.sidebar.multiselect if w.label == label).set_value(value)
    if sidebar:
        at.run()
    assert not at.exception, [e.value for e in at.exception]
    return at


@pytest.mark.parametrize("combo", list(FILTERS))
@pytest.mark.parametrize("page,key,path", BRIEFS)
def test_brief_evidence(client, monkeypatch, page, key, path, combo):  # noqa: F811
    from api.services import ai_page as AIP
    sidebar, params = FILTERS[combo]
    rec = Recorder(monkeypatch)
    at = streamlit(page, sidebar)
    buttons = [b for b in at.button if b.key == f"brief_{key}"]
    r = client.get(f"/api{path}", params=params).json()
    if not buttons:                                         # the page stopped early (no data for this view): the API offers no brief either
        assert r.get("empty") or "brief_id" not in r, f"Streamlit shows no brief button, the API offers one ({r.get('brief_id')})"
        return
    buttons[0].click().run()
    calls = rec.take()
    assert [c[0] for c in calls] == ["brief"], calls
    _, st_tables, st_focus = calls[0]
    b = AIP.briefs.get(r["brief_id"])
    diffs = [] if b["focus"] == st_focus else [f"focus differs\n  Streamlit {st_focus!r}\n  API       {b['focus']!r}"]
    diffs += same_tables(st_tables, b["tables"], f"{page} ({combo})")
    assert not diffs, "\n".join(diffs)


@pytest.mark.parametrize("combo", list(FILTERS))
def test_forecast_plan_evidence(client, monkeypatch, combo):  # noqa: F811
    from api.services import ai_page as AIP
    from api.filters import Filters
    sidebar, params = FILTERS[combo]
    rec = Recorder(monkeypatch)
    at = streamlit("Forecast & suggestions", sidebar)
    next(b for b in at.button if b.label.startswith("✨ Ask Claude for a 12-week plan")).click().run()
    calls = rec.take()
    assert [c[0] for c in calls] == ["suggestions"], calls
    from api.store import holder
    store = holder.current()
    f = Filters(categories=params.get("category", []), regions=params.get("region", []))
    assert not same_tables(calls[0][1], AIP.forecast_plan_tables(store, f.key(store)), f"forecast plan ({combo})")


def test_plan_evidence(client, monkeypatch):  # noqa: F811
    """All six AI suggestion plans with Streamlit's default picks (first state, top SKU)."""
    from api.services import ai_page as AIP
    from api.store import holder
    store = holder.current()
    rec = Recorder(monkeypatch)
    at = streamlit("AI suggestions", {})
    page = client.get("/api/ai/suggestions").json()
    place, sku = page["places"]["State"][0], page["skus"][0]["value"]
    specs = {"weekly_priorities": ("weekly", {}), "festive_plan": ("festive", {}), f"place_state_{place}": ("place", {"level": "State", "place": place}),
             f"product_{sku}": ("product", {"sku": sku}), "fabric_plan": ("fabric", {}), "outsource_plan": ("outsource", {})}
    diffs = []
    for note_key, (kind, extra) in specs.items():
        at.button(key=f"go_{note_key}").click().run()
        calls = rec.take()
        if [c[0] for c in calls] != [f"plan:{note_key}"]:
            diffs.append(f"{note_key}: Streamlit called {[c[0] for c in calls]}")
            continue
        key, label, build = AIP.plan_spec(store, kind, extra.get("level"), extra.get("place"), extra.get("sku"))
        tables, goal = build()
        if key != note_key:
            diffs.append(f"note key: Streamlit {note_key!r}, API {key!r}")
        if goal != calls[0][2]:
            diffs.append(f"{note_key}: instructions differ")
        diffs += same_tables(calls[0][1], tables, note_key)
    assert not diffs, "\n".join(diffs)


def test_analyst_scope(client):  # noqa: F811
    """The view Claude is told about when questions are scoped to the sidebar (app.py builds it from the filters)."""
    d = client.get("/api/ai/analyst", params={"category": ["Curtain"], "region": ["South"], "start": "2026-07-01", "end": "2026-09-30"}).json()
    assert d["filtered"] is True
    assert d["view"] == "period 2026-07-01 to 2026-09-30; categories Curtain; regions South"
    assert client.get("/api/ai/analyst").json()["filtered"] is False
    assert len(d["starters"]) == len(ai.STARTERS)


def test_post_needs_app_header(client):  # noqa: F811
    assert client.post("/api/forecast/plan").status_code == 403
