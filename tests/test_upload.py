"""Data page upload (phase 8), without touching the real data: data/raw and the marketplace folder are pointed at a temporary
folder and the ingest steps are replaced by recorders, so only the routing (which steps run for which file) is exercised.
The steps themselves are demand/ functions Streamlit already calls.  Run:  python -m pytest tests/test_upload.py -q"""
from __future__ import annotations

import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.services import ingest_job as IJ
from demand import config as cfg
from demand import marketplace as MP

H = {"X-HM-Client": "web"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    raw, mk = tmp_path / "raw", tmp_path / "raw" / "marketplaces"
    monkeypatch.setattr(cfg, "RAW_DIR", raw)
    monkeypatch.setattr(cfg, "MARKETPLACE_DIR", mk)
    monkeypatch.setattr(cfg, "ROOT", tmp_path)
    calls = []
    import demand.ingest as ING
    import demand.weather as W
    monkeypatch.setattr(ING, "ingest", lambda log=print, **k: (calls.append("ingest"), log("ingested"))[1])
    monkeypatch.setattr(W, "update_weather", lambda log=print: calls.append("weather"))
    monkeypatch.setattr(MP, "update_marketplaces", lambda log=print: calls.append("marketplaces"))

    def fake_sanitise(src, dest_dir, name=None):
        calls.append("sanitise")
        dest_dir.mkdir(parents=True, exist_ok=True)
        out = dest_dir / f"{name}.csv"
        out.write_text("cleaned")
        return out
    monkeypatch.setattr(MP, "sanitise", fake_sanitise)
    with TestClient(app) as c:
        yield c, calls, raw, mk


def wait(c, job):
    for _ in range(100):
        j = c.get(f"/api/jobs/{job['id']}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_safe_name():
    assert IJ.safe_name("../../etc/All Orders.txt") == "All Orders.txt"
    assert IJ.safe_name("C:\\Users\\x\\report.xlsx") == "report.xlsx"
    for bad in ("evil.exe", "noext", "x.parquet", ""):
        with pytest.raises(ValueError):
            IJ.safe_name(bad)


def test_amazon_report(env):
    c, calls, raw, _ = env
    j = wait(c, c.post("/api/data/upload", files={"file": ("../All Orders Nov.txt", b"amazon-order-id\tx\n", "text/plain")}, headers=H).json())
    assert j["status"] == "done" and j["result"] == {"kind": MP.AMAZON}
    assert calls == ["ingest", "weather"] and (raw / "All Orders Nov.txt").exists()
    assert "ingested" in j["progress"]


def test_master_sheet(env):
    c, calls, raw, mk = env
    j = wait(c, c.post("/api/data/upload", files={"file": ("Master SKU Sheet.xlsx", b"PK", "application/octet-stream")}, headers=H).json())
    assert j["result"] == {"kind": "Master"} and calls == ["marketplaces"]
    assert (mk / "Master SKU Sheet.xlsx").exists() and not (raw / "Master SKU Sheet.xlsx").exists()


def test_marketplace_export(env):
    """A real marketplace column signature: filed through sanitise (buyer details removed), the upload itself deleted."""
    c, calls, raw, mk = env
    fmt, (market, columns) = next(iter(MP.FORMATS.items()))
    csv = pd.DataFrame(columns=list(columns)).to_csv(index=False).encode()
    j = wait(c, c.post("/api/data/upload", files={"file": ("export.csv", csv, "text/csv")}, headers=H).json())
    assert j["result"] == {"kind": market}, (fmt, j)
    assert calls == ["sanitise", "marketplaces"] and not (raw / "export.csv").exists()


def test_rejects(env):
    c, calls, _, _ = env
    assert c.post("/api/data/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")}, headers=H).status_code == 400
    assert c.post("/api/data/upload", files={"file": ("x.csv", b"a", "text/csv")}).status_code == 403      # not from the app
    assert calls == []
