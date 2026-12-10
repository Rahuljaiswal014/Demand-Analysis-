"""The universal SKU master reader (demand/skumaster.py) on a small workbook in a temp folder (never data/)."""
import pandas as pd

from demand import skumaster as SM

COLS = list(SM.FACT_COLS) + [c for pair in SM.STATUS.items() for c in pair]


def _row(u, code="FAB-0030", pack="Pack of 2", sourcing="Manufacturing", **ids):
    r = {c: "-" for c in COLS}
    r.update({"Universal SKU": u, "Category": "Curtains", "Pack": pack, "Sourcing (Manufacturing / Outsourcing)": sourcing,
              "Fabric Code (Proqura)": code, "Fabric Colour": "Polyester Dimout Beige", "SKU Status (Active / Non-Active)": "Active"})
    r.update(ids)
    return r


def _workbook(tmp_path):
    active = pd.DataFrame([
        _row("HM-7FT-S2", **{"Amazon SKU": "HM-7FEET", "Myntra Style ID": "111"}),
        _row("HM-7FT-S2", **{"Amazon SKU": "HM-7FT-NEW"}),                   # a second listing row: same facts
        _row("HM-8FT-S2", code="FAB-539", **{"Myntra Style ID": "111"}),      # style 111 under two universal SKUs
        _row("HM-9FT-S2", code="FAB-0010, FAB-0086"),                         # two codes in one cell
        _row("TW-1", code="Not available", sourcing="Outsourcing", pack="Pack of 1"),
    ], columns=COLS)
    path = tmp_path / "SKU Master test.xlsx"
    with pd.ExcelWriter(path) as xw:
        active.to_excel(xw, sheet_name="Active SKUs", index=False)
        active.iloc[0:0].to_excel(xw, sheet_name="Non-Active SKUs", index=False)
    return path


def test_read(tmp_path):
    u, aliases, notes = SM.read(_workbook(tmp_path))
    u = u.set_index("universal_sku")
    assert len(u) == 4
    assert u.at["HM-8FT-S2", "fabric_code"] == "FAB-0539"            # padded like the old list
    assert pd.isna(u.at["HM-9FT-S2", "fabric_code"])                 # two codes: none usable
    assert pd.isna(u.at["TW-1", "fabric_code"])
    assert u.at["HM-7FT-S2", "pieces"] == 2
    assert u.at["HM-7FT-S2", "Amazon"] == "HM-7FEET, HM-7FT-NEW"
    to_u = aliases.set_index("alias")["universal_sku"]
    assert to_u["HM-7FEET"] == "HM-7FT-S2" and to_u["HM-7FT-NEW"] == "HM-7FT-S2"
    assert "111" not in to_u.index                                    # ambiguous ID is not used for routing
    assert notes["ambiguous_ids"][0]["alias"] == "111"
    assert len(notes["two_codes"]) == 1


def test_combine_keeps_old_routes(tmp_path):
    _, aliases, _ = SM.read(_workbook(tmp_path))
    old = pd.DataFrame({"alias": ["HM-7FEET", "HM-7FT__", "OLD-ONLY", "HM-7FEET"],
                        "base_sku": ["HM-7_FEET", "HM-7_FEET", "OLD-BASE", "HM-7FEET"], "channel": ["Amazon", "Myntra", "Myntra", "base"]})
    m = SM.combine(aliases, old).set_index("alias")
    assert m.at["HM-7FEET", "base_sku"] == "HM-7FT-S2"                # the universal master wins
    assert m.at["HM-7FT__", "base_sku"] == "HM-7FT-S2"                # old-only name follows its old group onto the universal SKU
    assert m.at["HM-7FT__", "channel"] == "old master sheet"
    assert m.at["OLD-ONLY", "base_sku"] == "OLD-BASE"                 # nothing known: the old base as it was
