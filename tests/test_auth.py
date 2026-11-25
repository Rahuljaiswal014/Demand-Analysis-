"""Viewer gate (APP_PASSWORD).  Run:  python -m pytest tests/test_auth.py -q"""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from api import auth
from api.main import app

H = {"X-HM-Client": "web"}


@pytest.fixture
def client():
    with TestClient(app) as c:
        while c.get("/api/status").json()["state"] != "ready":
            time.sleep(0.5)
        yield c


@pytest.fixture
def gated(monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "test-pass-123")
    auth._failures.clear()
    yield
    auth._failures.clear()


def test_open_without_password(client, monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    assert client.get("/api/auth/status").json() == {"required": False, "signed_in": True}
    assert client.get("/api/overview").status_code == 200


def test_gate(client, gated):
    client.cookies.clear()
    assert client.get("/api/auth/status").json() == {"required": True, "signed_in": False}
    assert client.get("/api/health").status_code == 200                                   # health stays open (Render's check)
    assert client.get("/api/overview").status_code == 401
    assert client.get("/api/outsource/stock.csv").status_code == 401                      # downloads too
    assert client.post("/api/forecast/plan", headers=H).status_code == 401                 # and Claude actions
    assert client.get("/").status_code in (200, 404)                                       # the page shell holds no data
    assert client.post("/api/auth/login", json={"password": "wrong"}, headers=H).status_code == 401
    r = client.post("/api/auth/login", json={"password": "test-pass-123"}, headers=H)
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    assert client.get("/api/overview").status_code == 200
    client.post("/api/auth/logout", headers=H)
    client.cookies.clear()
    assert client.get("/api/overview").status_code == 401


def test_forged_and_expired_tokens(gated):
    good = auth.make_token()
    assert auth.valid(good)
    head, sig = good.split(".")
    assert not auth.valid(head + "." + sig[:-2] + "AA")                                  # tampered signature
    import base64
    old = str(int(time.time()) - 10).encode()
    assert not auth.valid(base64.urlsafe_b64encode(old).decode().rstrip("=") + "." + auth._sign(old))   # expired
    assert not auth.valid("garbage") and not auth.valid(None)


def test_too_many_wrong_passwords(client, gated):
    for _ in range(auth.MAX_FAILURES):
        client.post("/api/auth/login", json={"password": "nope"}, headers=H)
    assert client.post("/api/auth/login", json={"password": "test-pass-123"}, headers=H).status_code == 429
