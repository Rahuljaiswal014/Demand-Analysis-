"""Phase 4 parity, part 3: every download on the Fabric page, byte for byte.  Run:  python -m pytest tests/parity/test_phase4_downloads.py -q

Streamlit is run headlessly; each download button's file is read from Streamlit's own media store (the exact bytes a user
would get) and compared with the API endpoint that serves the same file. Every button on the page must be matched: a
download the API does not offer fails the test.
"""
from __future__ import annotations

import pytest
from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage

from .test_phase2 import client  # noqa: F401
from .test_phase4_controls import run_streamlit

# AppTest builds its media store as a local of each run, so it can be garbage-collected before the files are read: keep every
# store created, and read from the newest.
STORES: list[MemoryMediaFileStorage] = []
_init = MemoryMediaFileStorage.__init__


def _keep(self, *a, **k):
    _init(self, *a, **k)
    STORES.append(self)


MemoryMediaFileStorage.__init__ = _keep

CASES = {
    "all": ({}, None, {}),
    "all_code_series": ({"fab_dim": "fabric_code", "fot_type": ["Sheer"], "fot_order": "Fabric code (A to Z)", "fab_h": 6, "fab_month": "2026-05",
                         "ms_cat": ["Curtain"], "ms_find": "hm162"},
                        None, {"ftype": ["Sheer"], "order": "Fabric code (A to Z)", "horizon": 6, "month": "2026-05", "cat": ["Curtain"], "ms_find": "hm162"}),
    "all_months": ({"fab_month": "All months"}, None, {"month": "All months"}),
    "blinkit": ({}, ["Blinkit"], {}),
    "myntra_website": ({"fab_month": "2026-01"}, ["Myntra", "Website"], {"month": "2026-01"}),
}


def streamlit_files(at) -> list[tuple[str, str, bytes]]:
    """(button label, file name, bytes) for every download button, read from Streamlit's in-memory media store."""
    storage = STORES[-1]
    out = []
    for b in at.get("download_button"):
        f = storage.get_file(b.proto.url.split("/")[-1].split(".")[0])
        out.append((b.proto.label, f.filename, f.content))
    return out


def api_url(name: str, mk: list[str], ctl: dict, months: list[str]) -> tuple[str, dict]:
    """The API endpoint for a Streamlit download, by its file name."""
    month = ctl.get("month", months[1])
    tag = "all-months" if month == "All months" else month
    if name == "fabric_by_marketplace.csv":
        return "/api/fabric/by-marketplace.csv", {"which": "summary"}
    if name.startswith("fabric_by_sku_all_marketplaces_"):
        return "/api/fabric/by-marketplace.csv", {"which": "all"}
    if name == "marketplace_items.csv":
        return "/api/fabric/by-marketplace.csv", {"which": "items"}
    if name == "fabric_codes_by_marketplace.csv":
        return "/api/fabric/by-marketplace.csv", {"which": "codes"}
    if name == "marketplace_sku_matching.csv":
        return "/api/fabric/by-marketplace.csv", {"which": "mapping"}
    if name == "fabric_codes_metres_by_month.csv":
        return "/api/fabric/over-time.csv", {k: ctl[k] for k in ("ftype", "family", "find", "order", "used_only") if k in ctl}
    if name == "fabric_requirement.csv":
        return "/api/fabric/requirement.csv", {"horizon": ctl.get("horizon", 12)}
    if name == "products_missing_from_fabric_sheet.csv":
        return "/api/fabric/coverage.csv", {}
    if name in ("skus_without_fabric_data.csv", "skus_without_fabric_data.txt"):
        return f"/api/fabric/missing.{name.rsplit('.', 1)[1]}", {k: ctl[k] for k in ("cat", "priority", "kind") if k in ctl} | (
            {"find": ctl["ms_find"]} if "ms_find" in ctl else {})
    for which, fname in (("code", f"fabric_by_code_{tag}.csv"), ("sku", f"fabric_by_sku_{tag}.csv"), ("grid", "fabric_by_code_and_month.csv"),
                         ("marketplace", f"fabric_by_code_and_marketplace_{tag}.csv")):
        if name == fname:
            return "/api/fabric/month.csv", {"month": month, "which": which}
    for m in mk:
        if name.startswith(f"fabric_by_sku_{m.lower()}_"):
            return "/api/fabric/by-marketplace.csv", {"which": m}
    raise KeyError(name)


@pytest.mark.parametrize("case", list(CASES))
def test_fabric_downloads(client, case):  # noqa: F811
    state, mkts, ctl = CASES[case]
    at = run_streamlit(state, mkts)
    assert not at.exception
    params = {"mkts": ",".join(mkts)} if mkts else {}
    s = client.get("/api/fabric", params=params).json()
    files = streamlit_files(at)
    assert files, "Streamlit showed no downloads"
    diffs = []
    for label, name, data in files:
        try:
            path, extra = api_url(name, s["picked"], ctl, s["months"])
        except KeyError:
            diffs.append(f"no API download for Streamlit's {label!r} ({name})")
            continue
        r = client.get(path, params={**params, **extra})
        if r.status_code != 200:
            diffs.append(f"{name}: API status {r.status_code}")
        elif r.content != data:
            diffs.append(f"{name}: bytes differ (Streamlit {len(data):,}, API {len(r.content):,}); first difference at "
                         f"{next((i for i, (a, b) in enumerate(zip(data, r.content)) if a != b), min(len(data), len(r.content)))}")
        elif name.split(".")[0] not in r.headers.get("content-disposition", "") and not name.startswith("fabric_by_sku_"):
            diffs.append(f"{name}: API file name {r.headers.get('content-disposition')}")
    print(f"{case}: {len(files)} downloads compared")
    assert not diffs, "\n".join(diffs)
