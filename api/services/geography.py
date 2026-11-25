"""Geography page (app.py `elif page == "Geography"`), moved verbatim."""
from __future__ import annotations

from demand import analytics as A
from demand import insights as INS

from ..cache import cached
from ..tables import to_table
from .common import EMPTY, heat_payload
from .shared import demand_for

LABELS = {"growth_4w_pct": "4w growth %", "revenue": "revenue ₹"}
FORMATS = {"growth_4w_pct": "signed1", "revenue": "int", "units": "int", "unit_share_pct": "dec2", "share_of_state_pct": "dec1"}
DISTRICT_CAPTION = ("District = the India Post district of the order's PIN code (buyer-typed city names have 9,500 spellings and are not used). "
                    "98.8% of orders match the directory exactly; 1.2% use the district of neighbouring PINs.")
INDEX_CAPTION = "Index 100 = the state buys this group at the national rate. 130 = 30% more than its size predicts (red), 70 = 30% less (blue)."
DIMS = ["category", "curtain_type", "curtain_length"]


@cached
def geography(store, filt: tuple, state: str | None, dim: str) -> dict:
    D = demand_for(store, filt)
    if D.empty:
        return EMPTY
    stt = A.state_table(D)
    cities = D.groupby("city")["quantity"].sum().sort_values(ascending=False).head(15)
    states = [s for s in stt.index if s != "UNKNOWN"]
    st_pick = state if state in states else (states[0] if states else None)
    districts = district_heat = district_heat_title = None
    if st_pick:
        ds = D[(D["state"] == st_pick) & (D["district"] != "UNKNOWN")]
        dt = A.summary(ds, "district")
        dt["share_of_state_pct"] = (dt["units"] / dt["units"].sum() * 100).round(1)
        top_cat = ds.groupby(["district", "category"])["quantity"].sum().reset_index().sort_values("quantity", ascending=False).drop_duplicates("district")
        dt["top_category"] = top_cat.set_index("district")["category"]
        best_sku = ds.groupby(["district", "main_sku"])["quantity"].sum().reset_index().sort_values("quantity", ascending=False).drop_duplicates("district")
        dt["top_sku"] = best_sku.set_index("district")["main_sku"]
        districts = to_table(dt.reset_index()[["district", "units", "share_of_state_pct", "revenue", "asp", "growth_4w_pct", "top_category", "top_sku"]],
                             LABELS, FORMATS).model_dump()
        big_d = dt.index[dt["units"] >= 400][:15]
        if len(big_d) >= 2:
            di = A.category_index_by_state(ds[ds["district"].isin(big_d)].assign(state=lambda x: x["district"]), "category", 0)
            di = di.loc[:, ds.groupby("category")["quantity"].sum().reindex(di.columns) >= 150]
            district_heat = heat_payload(di.loc[[x for x in big_d if x in di.index]], mid=100)
            district_heat_title = f"**What each district of {st_pick.title()} over- and under-buys** (index 100 = the state's own rate)"
    idx = A.category_index_by_state(D.dropna(subset=[dim]), dim, min_state_units=3000)
    idx = idx.loc[:, D.groupby(dim)["quantity"].sum().loc[idx.columns] >= 700]
    return {
        "empty": False,
        "states_table": to_table(stt.reset_index()[["state", "region", "units", "revenue", "asp", "unit_share_pct", "asins", "growth_4w_pct"]],
                                 LABELS, FORMATS).model_dump(),
        "cities": to_table(cities.rename("units").reset_index(), formats={"units": "int"}).model_dump(),
        "state_options": states, "state": st_pick,
        "districts": districts, "district_heat": district_heat, "district_heat_title": district_heat_title, "district_caption": DISTRICT_CAPTION,
        "index_heat": heat_payload(idx.loc[stt.index.intersection(idx.index)], mid=100), "index_caption": INDEX_CAPTION,
        "key_points": INS.geography(D),
        "_brief": {"key": "geo", "tables": {"state table": stt.head(20), f"{dim} index by state": idx},
                   "focus": "Explain the geographic pattern of demand and where to focus inventory placement and ads."},
    }
