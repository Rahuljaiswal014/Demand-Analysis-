"""HomeMonde demand analysis dashboard.   Run:  streamlit run app.py"""
import gc
import hmac
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from demand import analytics as A
from demand import config as cfg
from demand import forecast as F
from demand import insights as INS
from demand import fabric as FB
from demand import marketplace as MP
from demand import predict as ML
from demand import sourcing as SRC

_screen_probe = components.declare_component("screen_probe", path=str(cfg.ROOT / "demand" / "screen_probe"))

# Two layouts from one app. ?view=phone is the compact single-column view for phones (chosen automatically on a narrow
# screen, see the detector below); ?view=desktop keeps the full dashboard even on a phone.
VIEW = st.query_params.get("view", "")
PHONE = VIEW == "phone"
st.set_page_config(page_title="HomeMonde Demand" if PHONE else "HomeMonde Demand Analysis", page_icon="📈", layout="wide",
                   initial_sidebar_state="collapsed" if PHONE else "auto")
gc.collect()      # plotly figures and big frames from the previous run sit in reference cycles; free them before this run allocates
try:              # pandas 3 keeps string columns in Arrow memory, which is handed back to the OS only on request
    import pyarrow as _pa
    _pa.default_memory_pool().release_unused()
except Exception:
    pass

# Optional viewer gate for a hosted copy. Set APP_PASSWORD in Streamlit's secrets (Community Cloud), the service Environment (Render) or in .env and every
# browser session is asked for it once. Left unset, as on this machine, the dashboard opens straight away.
_GATE = cfg.setting("APP_PASSWORD")
if _GATE and not st.session_state.get("_unlocked"):
    st.title("HomeMonde Demand Analysis")
    with st.form("gate"):
        _pw = st.text_input("Password", type="password", help="Ask the HomeMonde founder's office for access.")
        if st.form_submit_button("Open dashboard"):
            if hmac.compare_digest(_pw.encode(), _GATE.encode()):
                st.session_state["_unlocked"] = True
                st.rerun()
            st.error("That password is not right.")
    st.stop()

# ------------------------------------------------------------------ chart system
# Categorical hues are assigned in this fixed order and follow the entity, never its rank.
LIGHT = dict(series=["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"],
             surface="#f6f6f3", ink="#0b0b0b", ink2="#52514e", muted="#898781", grid="#e1e0d9", axis="#c3c2b7",
             mid="#f0efec", seq=["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
DARK = dict(series=["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"],
            surface="#1a1a19", ink="#ffffff", ink2="#c3c2b7", muted="#898781", grid="#2c2c2a", axis="#383835",
            mid="#383835", seq=["#0d366b", "#1c5cab", "#3987e5", "#86b6ef", "#cde2fb"])
# Follow whatever theme the browser is actually showing (the viewer picks Light / Dark under the ⋮ menu > Settings), so the
# charts and cards always match the page. Falls back to the config file's base when the runtime theme is unavailable.
def _theme_is_dark() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:
        return st.get_option("theme.base") == "dark"


P = DARK if _theme_is_dark() else LIGHT
OTHER = P["muted"]
DIVERGING = [[0, P["series"][0]], [0.5, P["mid"]], [1, P["series"][7]]]     # blue <-> red, neutral midpoint


st.markdown("""
<style>
  /* Everything below uses Streamlit's own theme variables, so it flips the instant the viewer picks Light / Dark
     in the ⋮ menu. Chart colours (Plotly) come from P and refresh on the next rerun. */
  /* Streamlit exposes no theme CSS variables, but the text colour (currentColor) flips with the theme instantly, so every
     surface is a faint tint of it over the page: slightly darker cards on the light theme, slightly lighter on the dark one. */
  .stApp {
    --card-bg: color-mix(in srgb, currentColor 5%, transparent);
    --card-border: color-mix(in srgb, currentColor 12%, transparent);
    --muted: color-mix(in srgb, currentColor 62%, transparent);
  }
  .block-container { max-width: 1500px; padding-top: 2.2rem; padding-bottom: 4rem; }
  h1 { font-size: 1.9rem !important; font-weight: 650 !important; letter-spacing: -0.01em; padding-bottom: 0.4rem !important; }
  h3 { font-size: 1.05rem !important; font-weight: 600 !important; margin-top: 0.6rem; }
  [data-testid="stVerticalBlockBorderWrapper"] { background: var(--card-bg); border-radius: 14px !important; border-color: var(--card-border) !important; }
  [data-testid="stPlotlyChart"] { background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 14px; padding: 10px 12px 6px 12px; }
  [data-testid="stDataFrame"] { border-radius: 10px; overflow: hidden; }
  [data-testid="stMetric"] { background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 14px; padding: 14px 16px; }
  [data-testid="stMetricLabel"] p { color: var(--muted); font-size: 0.8rem; }
  [data-testid="stMetricValue"] { font-size: 1.55rem; font-weight: 650; color: var(--text-color); }
  [data-testid="stVerticalBlockBorderWrapper"] h1, [data-testid="stVerticalBlockBorderWrapper"] h2,
  [data-testid="stVerticalBlockBorderWrapper"] h3, [data-testid="stChatMessage"] h1, [data-testid="stChatMessage"] h2,
  [data-testid="stChatMessage"] h3 { font-size: 1.02rem !important; font-weight: 650 !important; padding: 0.6rem 0 0.2rem 0 !important; letter-spacing: 0; }
  [data-testid="stChatMessage"] table, [data-testid="stVerticalBlockBorderWrapper"] table { font-size: 0.86rem; }
  .card-title { font-weight: 600; font-size: 1.0rem; color: var(--text-color); margin-bottom: 2px; }
  .card-note { font-size: 0.82rem; color: var(--muted); margin-bottom: 4px; }
  [data-testid="stCaptionContainer"] { color: var(--muted); }
</style>""", unsafe_allow_html=True)

if PHONE:
    st.markdown("""
<style>
  .block-container { padding: 0.6rem 0.8rem 5rem 0.8rem !important; max-width: 100% !important; }
  .stAppDeployButton { display: none; }
  h3 { font-size: 1.25rem !important; margin-top: 0 !important; }
  .ph-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 6px 0 10px 0; }
  .ph-tile { background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 12px; padding: 10px 12px; }
  .ph-label { font-size: 0.74rem; color: var(--muted); }
  .ph-value { font-size: 1.25rem; font-weight: 650; line-height: 1.3; }
  .ph-note { font-size: 0.74rem; color: var(--muted); }
  [data-testid="stExpander"] summary p { font-size: 1rem; font-weight: 600; }
  [data-testid="stExpander"] { border-radius: 12px; }
  [data-testid="stDataFrame"] { font-size: 0.86rem; }
  .ph-qr svg { width: 168px; height: 168px; background: #fff; padding: 8px; border-radius: 10px; }
  .ph-link { display: inline-block; padding: 8px 14px; border: 1px solid var(--card-border); border-radius: 10px; margin: 4px 6px 4px 0; }
</style>""", unsafe_allow_html=True)
elif not VIEW and "screen_w" not in st.session_state:
    # First visit without an explicit view: a tiny component (demand/screen_probe) reports the window width; a phone-width
    # screen is switched to the compact view once. Any later choice (?view=desktop / ?view=phone) sticks, because the URL
    # then carries it. The probe returns None on the run that mounts it and the width on the rerun it triggers.
    _screen_w = _screen_probe(key="screen_probe", default=None)
    if _screen_w is not None:
        st.session_state["screen_w"] = int(_screen_w)
        if st.session_state["screen_w"] < 768:
            st.query_params["view"] = "phone"
            st.rerun()


def style(fig: go.Figure, height=340, legend=True, ytitle=None, xtitle=None) -> go.Figure:
    """One look for every chart: transparent so the card shows through, margins that grow to fit their labels,
    legend in its own row above the plot, recessive grid and axes."""
    fig.update_layout(
        height=height, margin=dict(l=12, r=36, t=44 if legend else 16, b=12), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family='system-ui, -apple-system, "Segoe UI", sans-serif', size=12, color=P["ink2"]),
        showlegend=legend, legend=dict(orientation="h", yanchor="bottom", y=1.03, x=0, font=dict(color=P["ink2"], size=12),
                                       bgcolor="rgba(0,0,0,0)", itemsizing="constant"),
        hoverlabel=dict(bgcolor=P["surface"], bordercolor=P["axis"], font=dict(color=P["ink"], size=12)), hovermode="x unified",
        separators=".,")
    fig.update_xaxes(showgrid=False, showline=True, linecolor=P["axis"], ticks="outside", ticklen=4, tickcolor=P["axis"],
                     tickfont=dict(color=P["muted"], size=11), title=dict(text=xtitle, font=dict(color=P["muted"], size=12), standoff=10),
                     automargin=True)
    fig.update_yaxes(gridcolor=P["grid"], zeroline=False, tickfont=dict(color=P["muted"], size=11), rangemode="tozero", automargin=True,
                     title=dict(text=ytitle, font=dict(color=P["muted"], size=12), standoff=12), tickformat="~s", ticksuffix=" ")
    return fig


_FIGS = [0]                                              # charts drawn so far in this run: a deterministic key for each, so two identical (e.g. empty) charts never collide


def show(fig):
    _FIGS[0] += 1
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False}, key=f"fig_{_FIGS[0]}")


class card:
    """A framed panel: title and optional note on top, content inside. `with card("Units per day"): show(fig)`"""

    def __init__(self, title: str | None = None, note: str | None = None):
        self.title, self.note = title, note

    def __enter__(self):
        self.box = st.container(border=True)
        self.box.__enter__()
        if self.title:
            st.markdown(f"<div class='card-title'>{self.title}</div>" + (f"<div class='card-note'>{self.note}</div>" if self.note else ""),
                        unsafe_allow_html=True)
        return self

    def __exit__(self, *exc):
        return self.box.__exit__(*exc)


def pretty(name) -> str:
    """snake_case column name -> readable header."""
    t = str(name).replace("_pct", " %").replace("pct_", "% ").replace("_", " ").strip()
    for a, b in (("asp", "avg price"), ("4w", "4 wk"), ("26w", "26 wk"), ("sku", "SKU"), ("asin", "ASIN")):
        t = re.sub(rf"\b{a}\b", b, t)
    return t[:1].upper() + t[1:]


def table(data, **kw):
    """st.dataframe with readable headers for every column the caller did not label itself."""
    cfg = dict(kw.pop("column_config", {}) or {})
    cols = getattr(data, "columns", None)
    if cols is not None and not isinstance(cols, pd.MultiIndex):
        for col in cols:
            cfg.setdefault(col, st.column_config.Column(pretty(col)))
    kw.setdefault("width", "stretch")
    return st.dataframe(data, column_config=cfg, **kw)


def lines(df: pd.DataFrame, colors: dict, height=340, ytitle="Units", width=2) -> go.Figure:
    fig = go.Figure()
    for name in df.columns:
        fig.add_scatter(x=df.index, y=df[name], name=str(name), mode="lines", line=dict(color=colors[name], width=width),
                        hovertemplate="%{y:,.0f}")
    return style(fig, height, legend=df.shape[1] > 1, ytitle=ytitle)


def hbar(s: pd.Series, color=None, height=None, fmt=",.0f", xtitle=None) -> go.Figure:
    """Ranked horizontal bars with the value written at the bar end, so the value axis itself is dropped."""
    s = s.iloc[::-1]
    lo, hi = min(float(s.min()), 0.0), max(float(s.max()), 0.0)
    pad = (hi - lo) * 0.24 or 1                                  # room for the value label even in a narrow column
    fig = go.Figure(go.Bar(x=s.values, y=[str(i) for i in s.index], orientation="h", marker=dict(color=color or P["series"][0], cornerradius=4),
                           text=[format(v, fmt) for v in s.values], textposition="outside", textfont=dict(color=P["ink2"], size=11),
                           cliponaxis=False, hovertemplate="%{y}: %{x:,.1f}<extra></extra>"))
    fig = style(fig, height or max(200, 28 * len(s) + 44), legend=False, xtitle=xtitle)
    fig.update_layout(hovermode="closest", bargap=0.32, margin=dict(b=40 if xtitle else 12))
    fig.update_xaxes(range=[lo - (pad if lo < 0 else 0), hi + pad], showticklabels=False, ticks="", showline=False, showgrid=False,
                     zeroline=lo < 0, zerolinecolor=P["axis"])
    fig.update_yaxes(showgrid=False, tickfont=dict(color=P["ink2"], size=12), ticksuffix="  ", tickformat=None, rangemode="normal")
    return fig


def heat(df: pd.DataFrame, diverging_mid=None, height=None, fmt=".0f") -> go.Figure:
    """Labelled matrix. Diverging scale (blue - neutral - red) around `diverging_mid`, else a single-hue ramp."""
    vals = df.to_numpy(dtype=float)
    top = float(np.nanmax(vals)) if vals.size and not np.isnan(vals).all() else 0.0        # an empty matrix still draws, blank, instead of failing
    if diverging_mid:
        zmax = min(max(top, diverging_mid * 1.2), 2.2 * diverging_mid)
        kw = dict(colorscale=DIVERGING, zmid=diverging_mid, zmin=max(0, 2 * diverging_mid - zmax), zmax=zmax)
    else:
        kw = dict(colorscale=[[i / 4, c] for i, c in enumerate(P["seq"])])
    def head(c):
        c = str(c)
        return pd.Period(c).strftime("%b %y") if re.fullmatch(r"\d{4}-\d{2}", c) else c

    fig = go.Figure(go.Heatmap(z=df.values, x=[head(c) for c in df.columns], y=[str(i) for i in df.index], xgap=3, ygap=3, showscale=False,
                               text=df.values, texttemplate=f"%{{text:{fmt}}}", textfont=dict(size=11),
                               hovertemplate="%{y} · %{x}: <b>%{z:.0f}</b><extra></extra>", **kw))
    fig = style(fig, height or max(240, 30 * len(df) + 70), legend=False)
    fig.update_layout(hovermode="closest", margin=dict(t=8))
    fig.update_xaxes(side="top", showline=False, ticks="", type="category", tickangle=0 if len(df.columns) <= 14 else -45,
                     tickfont=dict(color=P["ink2"], size=11))
    fig.update_yaxes(autorange="reversed", showgrid=False, rangemode="normal", type="category", tickformat=None, ticksuffix="  ", ticks="",
                     tickfont=dict(color=P["ink2"], size=12))
    return fig


def mark_forecast_start(fig: go.Figure, x, label="predicted →"):
    """Hairline where actuals end and the model takes over."""
    fig.add_vline(x=x, line=dict(color=P["axis"], width=1, dash="dot"))
    fig.add_annotation(x=x, y=1, yref="paper", text=label, showarrow=False, xanchor="left", yanchor="bottom", xshift=6,
                       font=dict(size=11, color=P["muted"]))
    return fig


def inr(v: float) -> str:
    if v >= 1e7:
        return f"₹{v / 1e7:,.2f} Cr"
    if v >= 1e5:
        return f"₹{v / 1e5:,.1f} L"
    return f"₹{v:,.0f}"


# ------------------------------------------------------------------ data
def _mtime() -> float:
    """Cache key for everything derived from the stores: changes when the orders or either reference sheet is re-ingested."""
    return max((f.stat().st_mtime for f in (cfg.ORDERS_PARQUET, cfg.FABRIC_PARQUET, cfg.OUTSOURCE_PARQUET, cfg.MARKETPLACE_PARQUET, cfg.MASTER_PARQUET)
                if f.exists()), default=0.0)


@st.cache_resource(show_spinner="Loading order store …")
def load(mtime: float):
    """The four base tables, held once for the whole server. cache_resource hands every run the same objects, where
    cache_data would keep a pickled copy and unpickle another ~600 MB for each rerun; the tables are read-only by
    convention (every page filters or copies, nothing assigns into them), which the page test checks by hashing them."""
    orders, products, weather = A.load_orders(), A.load_products(), A.load_weather()
    attrs = products[["asin", "main_sku", "curtain_type", "curtain_length_ft", "pack_size"]]
    d = A.add_context(A.demand(orders), weather).merge(attrs, on="asin", how="left")
    d["curtain_length"] = d["curtain_length_ft"].map(lambda v: f"{int(v)} ft" if pd.notna(v) else None)
    d["sourcing"] = d["asin"].map(SRC.build(products, orders)[1].set_index("asin")["sourcing"]).fillna(SRC.UNCLASSIFIED)
    # Only the Data page's reconciliation and the outsource SKU matching read the raw order lines; keeping just their columns
    # resident saves ~150 MB on the server. The analyst database is built from the full store separately.
    orders = orders[["date", "sku", "asin", "quantity", "revenue", "is_demand", "is_cancelled", "is_amazon", "source_file"]]
    return orders, d, products, weather


@st.cache_data(show_spinner="Mapping the outsource sheet …")
def sourcing_tables(mtime: float) -> tuple:
    """(outsource sheet matched to listings, sourcing per product)."""
    orders, _, products, _ = load(mtime)
    return SRC.build(products, orders)


@st.cache_data(show_spinner="Measuring stock against the forecast …")
def stock_cover(mtime: float) -> pd.DataFrame:
    _, d, products, _ = load(mtime)
    return SRC.stock_cover(d, sourcing_tables(mtime)[0], products, lifecycle(mtime))


@st.cache_data(show_spinner="Classifying lifecycle stages …")
def lifecycle(mtime: float) -> pd.DataFrame:
    _, d, products, _ = load(mtime)
    return A.lifecycle(d, products)


@st.cache_resource(show_spinner="Training the prediction model …")
def ml_model(mtime: float):
    _, d, _, weather = load(mtime)
    return ML.fit(d, weather)


@st.cache_data(show_spinner="Predicting …")
def ml_predict(mtime: float, until: str, scenario: str, growth: float) -> pd.DataFrame:
    _, d, _, weather = load(mtime)
    return ML.predict(d, weather, ML.load_normals(weather)[0], until, scenario, growth, model=ml_model(mtime))


@st.cache_data(show_spinner="Predicting by state …")
def ml_predict_state(mtime: float) -> pd.DataFrame:
    _, d, _, weather = load(mtime)
    return ML.predict(d, weather, ML.load_normals(weather)[0], "2028-12-31", model=ml_model(mtime), level="state")


@st.cache_data(show_spinner="Reading what the model learned …")
def ml_drivers(mtime: float) -> dict:
    _, d, _, weather = load(mtime)
    return ML.drivers(d, weather, ML.load_normals(weather)[0], model=ml_model(mtime))


@st.cache_data(show_spinner="Cross-validating (about 10 s) …")
def ml_validation(mtime: float) -> tuple:
    _, d, _, weather = load(mtime)
    return ML.validate_blocked(d, weather), ML.validate(d, weather)


@st.cache_resource(show_spinner="Reading the marketplace reports …")
def marketplaces(mtime: float) -> tuple:
    """(marketplace demand lines in the shape of the Amazon demand frame, product rows for marketplace-only products, every
    marketplace line). Empty frames when no marketplace report is loaded. Each marketplace line is keyed to the Amazon listing
    of the same product where there is one, so the fabric facts are the same whichever marketplace sold it."""
    orders, _, products, _ = load(mtime)
    mp = MP.resolve(MP.load(), products, MP.load_master())
    extra = MP.extra_products(mp)
    om, ps = sourcing_tables(mtime)
    sourcing = ps.set_index("asin")["sourcing"]
    if len(extra):
        sourcing = pd.concat([sourcing, SRC.product_sourcing(extra, FB.load_fabric(), om).set_index("asin")["sourcing"]])
    return MP.demand_frame(mp, products, extra, sourcing), extra, mp


def all_products(mtime: float) -> pd.DataFrame:
    """Amazon listings plus the marketplace-only products, one row each, in the shape of products.parquet."""
    products, extra = load(mtime)[2], marketplaces(mtime)[1]
    return pd.concat([products, extra[products.columns]], ignore_index=True) if len(extra) else products


@st.cache_data(show_spinner="Joining the fabric sheet …")
def fabric_map(mtime: float, fab_mtime: float) -> pd.DataFrame:
    """Fabric facts per product key: Amazon listings and marketplace-only products through the same rules."""
    ps = sourcing_tables(mtime)[1]
    extra = marketplaces(mtime)[1]
    outsourced = set(ps.loc[ps["sourcing"] == SRC.OUTSOURCED, "asin"])
    if len(extra):
        pe = SRC.product_sourcing(extra, FB.load_fabric(), sourcing_tables(mtime)[0])
        outsourced |= set(pe.loc[pe["sourcing"] == SRC.OUTSOURCED, "asin"])
    pf = FB.product_fabric(all_products(mtime), FB.load_fabric(), outsourced)
    return MP.apply_item_rules(pf, FB.load_fabric())             # Blinkit items (item id, no SKU): size and pieces from the item table


@st.cache_data(show_spinner="Listing SKUs without fabric data …")
def missing_skus(mtime: float) -> pd.DataFrame:
    _, d, products, _ = load(mtime)
    mp_d = marketplaces(mtime)[0]
    both = pd.concat([d[["date", "sku", "asin", "quantity"]], mp_d[["date", "sku", "asin", "quantity"]]], ignore_index=True) if len(mp_d) else d
    return FB.missing_skus(fabric_map(mtime, _fab_mtime()), both, all_products(mtime))


def _fab_mtime() -> float:
    return cfg.FABRIC_PARQUET.stat().st_mtime if cfg.FABRIC_PARQUET.exists() else 0.0


# the columns the fabric views read from a demand line; Amazon lines are cut to these before marketplace lines are stacked under them
FAB_COLS = ["date", "month", "week", "asin", "sku", "main_sku", "quantity", "revenue", "order_id", "category", "state", "region", "district", "sourcing"]


def fabric_demand(amz: pd.DataFrame, mp: pd.DataFrame, mkts) -> pd.DataFrame:
    """Demand lines for the fabric views: Amazon lines and the other marketplaces' lines, each tagged with its marketplace,
    for the marketplaces in `mkts`. Every other page keeps reading the Amazon frame alone."""
    parts = []
    if MP.AMAZON in mkts:
        parts.append(amz[FAB_COLS].assign(marketplace=MP.AMAZON))
    if len(mp):
        parts.append(mp.loc[mp["marketplace"].isin(mkts), FAB_COLS + ["marketplace"]])
    return pd.concat(parts, ignore_index=True) if parts else amz[FAB_COLS].iloc[0:0].assign(marketplace="")


@st.cache_data(show_spinner="Forecasting fabric requirement …")
def fabric_requirement(mtime: float, fab_mtime: float, filt: tuple, horizon: int, mkts: tuple = (MP.AMAZON,)) -> pd.DataFrame:
    """Metres per fabric code for the next `horizon` weeks on the marketplaces in `mkts`, each forecast on its own history.
    `filt` is the sidebar filter tuple (period, category, region, state, district, sourcing); it applies to every marketplace."""
    lo, hi, cats, regions, states, dists, srcs = filt
    m = MP_D
    if len(m):
        m = m[m["date"].between(pd.Timestamp(lo), pd.Timestamp(hi))]
        for col, vals in (("category", cats), ("region", regions), ("state", states), ("district", dists), ("sourcing", srcs)):
            if vals:
                m = m[m[col].isin(vals)]
    return FB.requirement(fabric_demand(D, m, mkts), fabric_map(mtime, fab_mtime), horizon)


@st.cache_data(show_spinner="Ranking …")
def ranked(mtime: float, filt: tuple, item: str, context: str, scope, n: int, min_units: int, metric: str) -> pd.DataFrame:
    return A.rank_cells(D, item, context, scope, n, min_units, metric)       # `filt` only keys the cache to the sidebar filters


@st.cache_data(show_spinner="Forecasting …")
def forecasts(mtime: float, filt: tuple, by, horizon: int) -> pd.DataFrame:
    return F.forecast(D, by, horizon)


@st.cache_data(show_spinner="Backtesting …")
def backtests(mtime: float, filt: tuple, by) -> pd.DataFrame:
    return F.rolling_backtest(D, by)


@st.cache_data(show_spinner=False)
def events() -> pd.DataFrame:
    return pd.read_csv(cfg.EVENTS_CSV, parse_dates=["date", "end_date"]) if cfg.EVENTS_CSV.exists() else pd.DataFrame()


if not cfg.ORDERS_PARQUET.exists():
    st.title("HomeMonde Demand Analysis")
    st.info(f"No data yet. Put Amazon **All Orders** reports in `{cfg.RAW_DIR}` and run `python -m demand.ingest`, or upload below.")
    up = st.file_uploader("All Orders report (.xlsx / .txt / .csv)", type=["xlsx", "txt", "tsv", "csv"])
    if up and st.button("Ingest"):
        from demand.ingest import ingest
        cfg.RAW_DIR.mkdir(parents=True, exist_ok=True)
        (cfg.RAW_DIR / up.name).write_bytes(up.getbuffer())
        ingest(log=st.write)
        st.rerun()
    st.stop()

ORDERS, D_ALL, PRODUCTS, WEATHER = load(_mtime())
MP_D, MP_EXTRA, MP_ALL = marketplaces(_mtime())                   # other marketplaces' demand lines (fabric views only); empty without reports
MKTS = [MP.AMAZON] + [m for m in MP.MARKETPLACES[1:] if m in set(MP_D["marketplace"])] if len(MP_D) else [MP.AMAZON]
CATS = D_ALL.groupby("category")["quantity"].sum().sort_values(ascending=False).index.tolist()
N_MONTHS = D_ALL["month"].nunique()                              # months of history, used in captions instead of a fixed number
HIST_SPAN = f"{D_ALL['date'].min():%b %Y} to {D_ALL['date'].max():%b %Y}"
CAT_COLOR = {c: (P["series"][i] if i < 7 else OTHER) for i, c in enumerate(CATS)} | {"Other categories": OTHER}
STAGE_COLOR = dict(zip(A.STAGES, P["series"]))


@st.cache_data(show_spinner=False)
def _ai_label() -> str:
    from demand import ai
    return ai.backend_label()


def top_n_plus_other(d: pd.DataFrame, by: str, n: int = 7) -> pd.DataFrame:
    """Weekly units for the n largest groups, the rest folded into one 'Other' series."""
    w = A.weekly_matrix(d, by).T
    order = w.sum().sort_values(ascending=False).index
    out = w[order[:n]].copy()
    if len(order) > n:
        out[f"Other {by.replace('_', ' ')}s" if by != "category" else "Other categories"] = w[order[n:]].sum(axis=1)
    return out


def key_points(markdown: str, title: str = "Key points"):
    """Rule-based read-out of the page (demand/insights.py): free, instant, always in step with the numbers."""
    if markdown:
        with st.container(border=True):
            st.markdown(f"<div class='card-title'>{title}</div><div class='card-note'>computed from the figures on this page, no AI</div>",
                        unsafe_allow_html=True)
            st.markdown(markdown)


def ai_brief(tables: dict, focus: str, key: str):
    """Button that asks Claude to narrate the tables on this page."""
    if st.button("✨ Go deeper with Claude", key=f"brief_{key}", help="Runs through: " + _ai_label()):
        from demand import ai
        try:
            with st.spinner("Claude is reading the numbers …"):
                st.session_state[f"brief_out_{key}"] = ai.brief(tables, focus)
        except Exception as e:                       # friendly_error re-raises anything that is not an API problem
            st.session_state[f"brief_out_{key}"] = "⚠️ " + ai.friendly_error(e)
    if out := st.session_state.get(f"brief_out_{key}"):
        with st.container(border=True):
            st.markdown(out)


def app_url() -> str:
    """The address this dashboard is being viewed at, without query parameters (for the share card and QR code)."""
    try:
        return str(st.context.url).split("?")[0].rstrip("/") + "/"
    except Exception:
        return "http://localhost:8501/"


def share_card(compact: bool = False):
    """QR code and home-screen steps so the dashboard can be handed to someone on a phone."""
    import segno
    url = app_url()
    qr = segno.make(url + "?view=phone", error="m").svg_inline(scale=4, dark="#111", light="#fff", border=0)
    steps = ("**Android:** open the link in Chrome → ⋮ menu → *Add to Home screen*.  \n"
             "**iPhone:** open it in Safari → Share → *Add to Home Screen*.  \n"
             "It then opens full-screen from its own icon, like an app, and always shows the latest pushed data.")
    if compact:
        st.markdown(f"<div class='ph-qr'>{qr}</div>", unsafe_allow_html=True)
        st.markdown(f"Scan to open on another phone, or share this link:  \n`{url}?view=phone`")
        st.markdown(steps)
    else:
        c1, c2 = st.columns([1, 3])
        c1.markdown(f"<div class='ph-qr'>{qr}</div>", unsafe_allow_html=True)
        c2.markdown(f"**Phone link:** `{url}?view=phone` · the same address without `?view=phone` opens this desktop view.  \n" + steps +
                    "  \nAnyone opening it needs the app password (and, on a private Community Cloud app, an invited e-mail).")


if PHONE:
    lo, hi = D_ALL["date"].min().date(), D_ALL["date"].max().date()
    st.markdown("### HomeMonde · Demand")
    st.caption(f"Amazon.in sales {lo:%d %b %Y} – {hi:%d %b %Y}")
    c = st.columns([3, 2])
    period = c[0].segmented_control("Period", ["4 wk", "8 wk", "13 wk", "Year"], default="8 wk", key="ph_period", label_visibility="collapsed")
    cat_pick = c[1].selectbox("Category", ["All categories"] + CATS, key="ph_cat", label_visibility="collapsed")
    weeks = {"4 wk": 4, "8 wk": 8, "13 wk": 13}.get(period or "8 wk")
    one_cat = cat_pick != "All categories"
    # D = the full history (category-filtered), which the cached forecast helpers read; DP = the chosen period for the figures shown
    D = D_ALL[D_ALL["category"] == cat_pick] if one_cat else D_ALL
    DP = D if weeks is None else D[D["date"] > pd.Timestamp(hi) - pd.Timedelta(weeks=weeks)]
    FILT = (str(lo), str(hi), ((cat_pick,) if one_cat else ()), (), (), (), ())   # same cache key as the desktop view with that category filter
    TITLES = PRODUCTS.set_index("asin")["title"]
    if DP.empty:
        st.warning("No sales in this period for that category.")
        st.stop()

    s = A.summary(DP.assign(all="all"), "all").iloc[0]
    g4 = A.summary(D.assign(all="all"), "all").iloc[0].get("growth_4w_pct", float("nan"))
    days = max(DP["date"].nunique(), 1)
    tiles = [("Units", f"{s.units:,.0f}", f"{s.units / days:,.0f} a day"), ("Revenue", inr(s.revenue), f"₹{s.asp:,.0f} avg price"),
             ("Orders", f"{s.orders:,.0f}", f"{int(s.asins):,} products"),
             ("Last 4 wk vs prior 4", ("n/a" if pd.isna(g4) else f"{g4:+.1f}%"), "units, latest 8 weeks")]
    st.markdown("<div class='ph-grid'>" + "".join(f"<div class='ph-tile'><div class='ph-label'>{l}</div><div class='ph-value'>{v}</div>"
                                                 f"<div class='ph-note'>{n}</div></div>" for l, v, n in tiles) + "</div>", unsafe_allow_html=True)

    daily = A.daily_series(DP)
    fig = go.Figure()
    fig.add_scatter(x=daily.index, y=daily["units"], name="Daily", mode="lines", line=dict(color=P["muted"], width=1), opacity=0.5, hovertemplate="%{y:,.0f}")
    fig.add_scatter(x=daily.index, y=daily["units"].rolling(7, center=True).mean(), name="7-day average", mode="lines",
                    line=dict(color=P["series"][0], width=2.5), hovertemplate="%{y:,.0f}")
    fig = style(fig, 250, legend=False, ytitle=None)
    fig.update_layout(margin=dict(l=4, r=8, t=8, b=48))         # the chart card's padding eats the bottom of the plot; keep the labels well inside
    fig.update_xaxes(tickformat="%d %b")                       # one-line date labels: the year would wrap under them and be cut off
    show(fig)
    st.caption("Units per day (grey) and the 7-day average (blue)")

    key_points(INS.overview(DP))

    cat = A.summary(DP, "category")
    with st.expander(f"Top sellers · {len(cat)} categor{'y' if len(cat) == 1 else 'ies'}", expanded=True):
        top = A.summary(DP, "main_sku").head(10)
        top["growth_4w_pct"] = A.summary(D, "main_sku").get("growth_4w_pct", pd.Series(dtype=float)).reindex(top.index)
        first_asin = DP.drop_duplicates("main_sku").set_index("main_sku")["asin"]
        top = top.assign(product=top.index.map(lambda k: str(TITLES.get(first_asin.get(k), ""))[:40]))
        table(top.reset_index()[["main_sku", "units", "growth_4w_pct", "product"]], hide_index=True, height=38 * (len(top) + 1) + 4, row_height=38,
              column_config={"main_sku": st.column_config.TextColumn("SKU", pinned=True, width="medium"),
                             "units": st.column_config.NumberColumn("Units", format="localized"),
                             "growth_4w_pct": st.column_config.NumberColumn("4 wk %", format="%+.0f"),
                             "product": st.column_config.TextColumn("Product", width="large")})
        if len(cat) > 1:
            show(hbar(cat["units"], color=[CAT_COLOR.get(c_, OTHER) for c_ in cat.index[::-1]], height=max(160, 26 * len(cat) + 40)))

    tt = A.trend_table(D, "main_sku")
    if tt.empty:
        rising, falling = tt, tt
    else:
        rising, falling = tt[tt["direction"] == "Rising"].head(6), tt[tt["direction"] == "Falling"].tail(6)
    with st.expander(f"Rising and falling · {len(rising)} up, {len(falling)} down, last 8 weeks"):
        for label, part in (("Rising", rising), ("Falling", falling)):
            st.markdown(f"**{label}**")
            if part.empty:
                st.caption("None with a clear trend.")
            else:
                table(part.reset_index()[["main_sku", "units_recent", "growth_pct_per_week"]], hide_index=True, height=38 * (len(part) + 1) + 4,
                      row_height=38, column_config={"main_sku": st.column_config.TextColumn("SKU", pinned=True),
                                                    "units_recent": st.column_config.NumberColumn("Units 8 wk", format="localized"),
                                                    "growth_pct_per_week": st.column_config.NumberColumn("% / week", format="%+.1f")})

    reg = A.summary(DP[DP["region"] != "Unknown"], "region")
    with st.expander("Where it sells"):
        show(hbar(reg["units"], height=max(160, 26 * len(reg) + 40)))
        st.caption("Units by region in the period")
        states = A.summary(DP[DP["state"] != "UNKNOWN"], "state").head(8)
        show(hbar(states["units"], height=max(160, 26 * len(states) + 40)))
        st.caption("Top 8 states")

    if cfg.OUTSOURCE_PARQUET.exists():
        sc = stock_cover(_mtime())
        if one_cat:
            sc = sc[sc["category"] == cat_pick]
        alert = sc[sc["status"].isin(["Out of stock", "Critical", "Reorder now"])]
        alert = alert.assign(_o=alert["status"].map({"Out of stock": 0, "Critical": 1, "Reorder now": 2})).sort_values(["_o", "weekly_rate"], ascending=[True, False])
        with st.expander(f"Stock alerts, outsourced · {len(alert)} SKUs"):
            if alert.empty:
                st.caption("No outsourced SKU is out of stock or due for reorder.")
            else:
                table(alert[["sku", "status", "available", "cover_weeks", "reorder_festive"]], hide_index=True, height=min(520, 38 * (len(alert) + 1) + 4), row_height=38,
                      column_config={"sku": st.column_config.TextColumn("SKU", pinned=True), "available": st.column_config.NumberColumn("Stock", format="localized"),
                                     "cover_weeks": st.column_config.NumberColumn("Cover wk", format="%.1f"),
                                     "reorder_festive": st.column_config.NumberColumn("Reorder", format="localized")})
                st.caption("Reorder = units to order now to cover the lead time plus review period (festive scenario).")

    if cfg.FABRIC_PARQUET.exists():
        try:
            req = fabric_requirement(_mtime(), _fab_mtime(), FILT, 12, tuple(MKTS))
        except ValueError:                                   # too little history in this slice to forecast
            req = pd.DataFrame()
        with st.expander("Fabric needed, next 12 weeks"):
            if req.empty:
                st.caption("No fabric figures available for this selection.")
            else:
                r = req[req.index != FB.UNKNOWN].head(10).reset_index()
                table(r[["key", "fabric_type", "festive_m", "baseline_m"]], hide_index=True, height=38 * (len(r) + 1) + 4, row_height=38,
                      column_config={"key": st.column_config.TextColumn("Fabric code", pinned=True), "fabric_type": st.column_config.TextColumn("Type"),
                                     "festive_m": st.column_config.NumberColumn("Festive m", format="localized"),
                                     "baseline_m": st.column_config.NumberColumn("Baseline m", format="localized")})
                if FB.UNKNOWN in req.index:
                    st.caption(f"Plus {req.loc[FB.UNKNOWN, 'festive_m']:,.0f} m for products whose fabric code is not on the sheet.")

    try:
        fc = forecasts(_mtime(), FILT, "category", 12)
    except ValueError:
        fc = pd.DataFrame()
    with st.expander("Forecast, next 12 weeks"):
        if fc.empty:
            st.caption("Not enough history to forecast this selection.")
        else:
            f = fc.groupby("group")[["baseline", "festive_scenario"]].sum().sort_values("festive_scenario", ascending=False).round(0).reset_index()
            table(f, hide_index=True, height=38 * (len(f) + 1) + 4, row_height=38,
                  column_config={"group": st.column_config.TextColumn("Category", pinned=True), "baseline": st.column_config.NumberColumn("Baseline", format="localized"),
                                 "festive_scenario": st.column_config.NumberColumn("Festive", format="localized")})
            st.caption("Units over the next 12 weeks: baseline, and with the festive uplift seen last year.")

    import shutil as _sh
    with st.expander("Ask the analyst"):
        if not (cfg.ANTHROPIC_API_KEY or _sh.which("claude")):
            st.caption("Claude features are switched off on this copy (no API key).")
        else:
            from demand import ai
            q = st.text_input("Question", placeholder="e.g. Which curtains grew most in Maharashtra?", key="ph_q")
            if st.button("Ask", key="ph_ask", width="stretch") and q.strip():
                if "analyst" not in st.session_state or st.session_state.get("analyst_mtime") != _mtime():
                    with st.spinner("Preparing the analyst …"):
                        st.session_state.analyst, st.session_state.analyst_mtime, st.session_state.chat = ai.Analyst(), _mtime(), []
                try:
                    with st.spinner("Thinking …"):
                        st.session_state.ph_answer = ai.split_followups(st.session_state.analyst.ask(q.strip()))[0]
                except Exception as e:
                    st.session_state.ph_answer = "⚠️ " + ai.friendly_error(e)
            if ans := st.session_state.get("ph_answer"):
                st.markdown(ans)

    with st.expander("Share this app"):
        share_card(compact=True)
    st.markdown("<a class='ph-link' href='?view=desktop' target='_self'>Open the full desktop view</a>", unsafe_allow_html=True)
    st.caption("Filters, every page and the AI suggestions are in the desktop view; it also works on a phone, just wider.")
    st.stop()


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### HomeMonde · Demand")
    PAGES = ["Overview", "AI suggestions", "AI analyst", "Demand calendar", "Most & least ordered", "Products", "Geography", "Trends", "Season & climate", "Lifecycle",
             "Forecast & suggestions", "Future years (ML)", "Fabric consumption", "Outsourced stock", "Monthly reports", "Data"]
    _want = st.query_params.get("page", "")                      # ?page=Geography opens that view directly (shareable links)
    page = st.radio("View", PAGES, index=PAGES.index(_want) if _want in PAGES else 0, label_visibility="collapsed")
    st.divider()
    lo, hi = D_ALL["date"].min().date(), D_ALL["date"].max().date()
    period = st.date_input("Period", (lo, hi), min_value=lo, max_value=hi)
    f_cats = st.multiselect("Category", CATS, placeholder="All categories")
    f_regions = st.multiselect("Region", sorted(D_ALL["region"].unique()), placeholder="All regions")
    f_states = st.multiselect("State", sorted(D_ALL["state"].unique()), placeholder="All states")
    _pool = D_ALL[D_ALL["state"].isin(f_states)] if f_states else D_ALL
    f_districts = st.multiselect("District", sorted(_pool["district"].unique()), placeholder="All districts")
    _src = [x for x in (SRC.IN_HOUSE, SRC.OUTSOURCED, SRC.BOTH, SRC.UNCLASSIFIED) if x in set(D_ALL["sourcing"].unique())]
    f_sourcing = st.multiselect("Sourcing", _src, placeholder="In-house and outsourced",
                                help="In-house = on the fabric sheet; Outsourced = on the outsource sheet; the rest by SKU range.") if len(_src) > 1 else []
    st.caption(f"Data: {lo:%d %b %Y} – {hi:%d %b %Y} · Amazon.in, cancellations and MCF transfers excluded")
    st.markdown("<a href='?view=phone' target='_self'>📱 Phone view</a>", unsafe_allow_html=True)

start, end = (period if isinstance(period, tuple) and len(period) == 2 else (lo, hi))
mask = D_ALL["date"].between(pd.Timestamp(start), pd.Timestamp(end))
if f_cats:
    mask &= D_ALL["category"].isin(f_cats)
if f_regions:
    mask &= D_ALL["region"].isin(f_regions)
if f_states:
    mask &= D_ALL["state"].isin(f_states)
if f_districts:
    mask &= D_ALL["district"].isin(f_districts)
if f_sourcing:
    mask &= D_ALL["sourcing"].isin(f_sourcing)
D = D_ALL if bool(mask.all()) else D_ALL[mask]          # no filter, no copy: the unfiltered view is the common case
FILT = (str(start), str(end), tuple(f_cats), tuple(f_regions), tuple(f_states), tuple(f_districts), tuple(f_sourcing))
TITLES = PRODUCTS.set_index("asin")["title"]
if len(MP_EXTRA):
    TITLES = pd.concat([TITLES, MP_EXTRA.set_index("asin")["title"]])
SKU_TITLE = D_ALL.drop_duplicates("sku").set_index("sku")["asin"].map(TITLES)
if len(MP_D):
    _mp_t = MP_D.drop_duplicates("main_sku").set_index("main_sku")["asin"].map(TITLES)
    SKU_TITLE = pd.concat([SKU_TITLE, _mp_t[~_mp_t.index.isin(SKU_TITLE.index)]])
ITEM_LEVELS = {"SKU (aliases merged)": "main_sku", "SKU (raw, as in report)": "sku", "Design family": "family", "Category": "category"}

# ------------------------------------------------------------------ monthly reports
# Month-wise views ignore the sidebar period (the month picker replaces it) but keep every other sidebar filter.
_m2 = pd.Series(True, index=D_ALL.index)
for _col, _vals in (("category", f_cats), ("region", f_regions), ("state", f_states), ("district", f_districts), ("sourcing", f_sourcing)):
    if _vals:
        _m2 &= D_ALL[_col].isin(_vals)
D_M = D_ALL if bool(_m2.all()) else D_ALL[_m2]
_m3 = pd.Series(True, index=MP_D.index)
for _col, _vals in (("category", f_cats), ("region", f_regions), ("state", f_states), ("district", f_districts), ("sourcing", f_sourcing)):
    if _vals:
        _m3 &= MP_D[_col].isin(_vals)
MP_M = MP_D if bool(_m3.all()) else MP_D[_m3]
FILT_NF = (tuple(f_cats), tuple(f_regions), tuple(f_states), tuple(f_districts), tuple(f_sourcing))
MONTHS = sorted(D_M["month"].unique())
ALL_MONTHS = "All months"
def month_name(m: str) -> str:
    return ALL_MONTHS if m == ALL_MONTHS else pd.Period(m).strftime("%B %Y")


def month_tag(m: str) -> str:
    """File-name friendly: 2026-09, or all-months."""
    return "all-months" if m == ALL_MONTHS else m


NO_CODE = "(no code: size rule)"               # short label for products the fabric sheet does not list, in the monthly tables
ORDER_LINE_COLS = ["date", "order_id", "sku", "main_sku", "asin", "product_name", "category", "family", "quantity", "unit_price", "revenue",
                   "state", "district", "city", "pin", "region", "fulfillment", "order_status", "sourcing"]


@st.cache_data(show_spinner="Preparing the month's tables …")
def monthly_datasets(mtime: float, fab_mtime: float, filt_nf: tuple, month: str, mkts: tuple = (MP.AMAZON,)) -> dict:
    """Every dataset the tool can hand out for one month (or all months): name -> DataFrame. Grouped tables carry a `month`
    column when all months are asked for, so one file holds the month-by-month figures."""
    d = D_M if month == ALL_MONTHS else D_M[D_M["month"] == month]
    by_m = ["month"] if month == ALL_MONTHS else []
    title = TITLES
    out = {}
    out["Order lines"] = d[[c for c in ORDER_LINE_COLS if c in d.columns]].sort_values("date")
    sku = d.groupby(by_m + ["main_sku"]).agg(units=("quantity", "sum"), revenue=("revenue", "sum"), orders=("order_id", "nunique"),
                                             category=("category", "first"), asin=("asin", "first")).reset_index()
    sku["title"] = sku["asin"].map(title).str[:80]
    out["Sales by SKU"] = sku.sort_values(by_m + ["units"], ascending=[True] * len(by_m) + [False])
    out["Sales by SKU and state"] = (d.groupby(by_m + ["main_sku", "state"]).agg(units=("quantity", "sum"), revenue=("revenue", "sum")).reset_index()
                                      .sort_values(by_m + ["units"], ascending=[True] * len(by_m) + [False]))
    for name, col in (("Sales by category", "category"), ("Sales by state", "state"), ("Sales by district", "district"), ("Sales by region", "region")):
        g = d.groupby(by_m + [col]).agg(units=("quantity", "sum"), revenue=("revenue", "sum"), orders=("order_id", "nunique"),
                                        products=("asin", "nunique")).reset_index()
        g["unit_share_pct"] = (g["units"] / g.groupby(by_m)["units"].transform("sum") * 100).round(2) if by_m else (g["units"] / g["units"].sum() * 100).round(2)
        out[name] = g.sort_values(by_m + ["units"], ascending=[True] * len(by_m) + [False])
    out["Daily units"] = d.groupby("date").agg(units=("quantity", "sum"), revenue=("revenue", "sum"), orders=("order_id", "nunique")).reset_index()
    if cfg.FABRIC_PARQUET.exists():
        # fabric tables take in every marketplace asked for; the sales tables above stay Amazon.in
        mp_m = MP_M if month == ALL_MONTHS else MP_M[MP_M["month"] == month]
        d_f = fabric_demand(d, mp_m, mkts)
        dm = FB.with_metres(d_f, fabric_map(mtime, fab_mtime))
        known = dm.dropna(subset=["metres"])
        fc = known.groupby(by_m + ["fabric_key"]).agg(metres=("metres", "sum"), units=("quantity", "sum"), products=("asin", "nunique"),
                                                      fabric_type=("fabric_type", "first"), fabric_family=("fabric_family", "first"),
                                                      colours=("colour", "nunique")).reset_index().rename(columns={"fabric_key": "fabric_code"})
        fc["metres"] = fc["metres"].round(1)
        fc["fabric_code"] = fc["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
        out["Fabric by fabric code"] = fc.sort_values(by_m + ["metres"], ascending=[True] * len(by_m) + [False])
        fs = known.groupby(by_m + ["main_sku"]).agg(fabric_code=("fabric_key", "first"), fabric_type=("fabric_type", "first"), fabric_family=("fabric_family", "first"),
                                                    colour=("colour", "first"), metres_per_unit=("metres_per_unit", "first"), units=("quantity", "sum"),
                                                    metres=("metres", "sum"), category=("category", "first"), fabric_source=("fabric_source", "first"),
                                                    asin=("asin", "first")).reset_index()
        fs["metres"] = fs["metres"].round(1)
        fs["fabric_code"] = fs["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
        fs["title"] = fs["asin"].map(title).str[:80]
        out["Fabric by SKU"] = fs.sort_values(by_m + ["metres"], ascending=[True] * len(by_m) + [False])
        if len(mkts) > 1:
            allu = dm.groupby(by_m + ["marketplace"])["quantity"].sum().rename("units_all")      # every marketplace, with or without a fabric figure yet
            fm = known.groupby(by_m + ["marketplace"]).agg(metres=("metres", "sum"), units_with_fabric_figure=("quantity", "sum"), products=("asin", "nunique"),
                                                           fabric_codes=("fabric_key", lambda s: s[~s.isin([FB.UNKNOWN, "(none)"])].nunique()))
            fm = fm.reindex(allu.index).fillna(0).join(allu).reset_index()
            fm["metres"] = fm["metres"].round(1)
            fm["units_with_fabric_figure_%"] = (fm["units_with_fabric_figure"] / fm["units_all"] * 100).round(1)
            out["Fabric by marketplace"] = fm.sort_values(by_m + ["metres"], ascending=[True] * len(by_m) + [False])
            fmc = known.pivot_table(index=by_m + ["fabric_key"], columns="marketplace", values="metres", aggfunc="sum", fill_value=0).round(1)
            fmc.insert(0, "total_metres", fmc.sum(axis=1).round(1))
            fmc = fmc.reset_index().rename(columns={"fabric_key": "fabric_code"})
            fmc["fabric_code"] = fmc["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
            out["Fabric by fabric code and marketplace"] = fmc.sort_values(by_m + ["total_metres"], ascending=[True] * len(by_m) + [False])
            fms = dm.groupby(by_m + ["marketplace", "main_sku"]).agg(units=("quantity", "sum"), metres=("metres", "sum"), fabric_code=("fabric_key", "first"),
                                                                     fabric_type=("fabric_type", "first"), fabric_family=("fabric_family", "first"), colour=("colour", "first"),
                                                                     metres_per_unit=("metres_per_unit", "first"), category=("category", "first"),
                                                                     fabric_source=("fabric_source", "first"), asin=("asin", "first")).reset_index()
            fms["metres"] = fms["metres"].round(1)
            fms["fabric_code"] = fms["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
            fms["title"] = fms["asin"].map(title).astype(str).str[:80]
            out["Fabric by marketplace and SKU"] = fms.sort_values(by_m + ["marketplace", "metres"], ascending=[True] * len(by_m) + [True, False])
        piv = FB.with_metres(fabric_demand(D_M, MP_M, mkts), fabric_map(mtime, fab_mtime)).dropna(subset=["metres"]).pivot_table(
            index="fabric_key", columns="month", values="metres", aggfunc="sum", fill_value=0).round(0)
        piv.insert(0, "total_metres", piv.sum(axis=1))
        piv = piv.sort_values("total_metres", ascending=False).reset_index().rename(columns={"fabric_key": "fabric_code"})
        piv["fabric_code"] = piv["fabric_code"].replace(FB.UNKNOWN, NO_CODE)
        out["Fabric by fabric code and month"] = piv
    prod = PRODUCTS[PRODUCTS["asin"].isin(d["asin"].unique())][["asin", "main_sku", "title", "category", "family", "first_sale", "last_sale"]].copy()
    prod["units_in_period"] = prod["asin"].map(d.groupby("asin")["quantity"].sum()).fillna(0).astype(int)
    out["Products sold"] = prod.sort_values("units_in_period", ascending=False)
    if cfg.OUTSOURCE_PARQUET.exists():
        out["Outsourced stock (latest snapshot)"] = stock_cover(mtime)
    return out


@st.cache_data(show_spinner="Building the Excel workbook …")
def monthly_workbook(mtime: float, fab_mtime: float, filt_nf: tuple, month: str, mkts: tuple = (MP.AMAZON,)) -> bytes:
    """One workbook with every dataset for the month. For all months the order lines are left out (hundreds of thousands of rows)."""
    import io
    ds = monthly_datasets(mtime, fab_mtime, filt_nf, month, mkts)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in ds.items():
            if month == ALL_MONTHS and name == "Order lines":
                continue
            frame = df.copy()
            for c in frame.columns:
                if pd.api.types.is_datetime64_any_dtype(frame[c]):          # Excel cells cannot carry a time zone
                    frame[c] = pd.to_datetime(frame[c]).dt.tz_localize(None)
            frame.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
    return buf.getvalue()


def fabric_month_block(month: str, key: str, mkts: tuple):
    """Fabric consumption of one month (or all months) on the marketplaces in `mkts`: by fabric code, by SKU, by marketplace, and the
    code x month grid, each downloadable."""
    ds = monthly_datasets(_mtime(), _fab_mtime(), FILT_NF, month, mkts)
    if "Fabric by fabric code" not in ds:
        st.info("No fabric sheet loaded.")
        return
    fc, fs, piv = ds["Fabric by fabric code"], ds["Fabric by SKU"], ds["Fabric by fabric code and month"]
    tag = month_tag(month)
    k = st.columns(4)
    k[0].metric("Metres consumed", f"{fc['metres'].sum():,.0f} m")
    k[1].metric("Units with a fabric figure", f"{fc['units'].sum():,.0f}")
    k[2].metric("Fabric codes used", f"{fc.loc[fc['fabric_code'] != NO_CODE, 'fabric_code'].nunique():,}")
    k[3].metric("SKUs", f"{fs['main_sku'].nunique():,}")
    if "Fabric by marketplace" in ds:
        fm = ds["Fabric by marketplace"]
        with card(f"By marketplace · {month_name(month)}", "metres with a fabric figure per marketplace, and how much of each marketplace's units that covers"):
            c1, c2 = st.columns([2, 3])
            with c1:
                show(hbar(fm.groupby("marketplace")["metres"].sum().sort_values(), height=max(160, 30 * fm["marketplace"].nunique() + 60)))
            with c2:
                table(fm, hide_index=True, height=max(160, 36 * (len(fm) + 1) + 4), column_config={
                    "metres": st.column_config.NumberColumn("Metres", format="localized"), "units_with_fabric_figure": st.column_config.NumberColumn("Units with figure", format="localized"),
                    "units_all": st.column_config.NumberColumn("Units sold", format="localized"), "units_with_fabric_figure_%": st.column_config.NumberColumn("Covered %", format="%.1f"),
                    "fabric_codes": st.column_config.NumberColumn("Codes")})
            st.download_button("Download fabric code x marketplace (CSV)", ds["Fabric by fabric code and marketplace"].to_csv(index=False).encode(),
                               f"fabric_by_code_and_marketplace_{tag}.csv", "text/csv", key=f"{key}_dl_mkt")
    c1, c2 = st.columns([2, 3])
    with c1:
        with card(f"By fabric code · {month_name(month)}", "metres = units sold × metres per unit from the sheet"):
            table(fc, hide_index=True, height=420, column_config={"metres": st.column_config.NumberColumn("Metres", format="localized"),
                                                                 "units": st.column_config.NumberColumn("Units", format="localized")})
            st.download_button("Download by fabric code (CSV)", fc.to_csv(index=False).encode(), f"fabric_by_code_{tag}.csv", "text/csv", key=f"{key}_dl_code")
    with c2:
        with card(f"By SKU · {month_name(month)}", "every SKU with a fabric figure, largest consumption first"):
            table(fs, hide_index=True, height=420, column_config={"main_sku": st.column_config.TextColumn("SKU", pinned=True),
                                                                 "metres": st.column_config.NumberColumn("Metres", format="localized"),
                                                                 "units": st.column_config.NumberColumn("Units", format="localized"),
                                                                 "metres_per_unit": st.column_config.NumberColumn("m / unit", format="%.2f"),
                                                                 "title": st.column_config.TextColumn("Product", width="large")})
            st.download_button("Download by SKU (CSV)", fs.to_csv(index=False).encode(), f"fabric_by_sku_{tag}.csv", "text/csv", key=f"{key}_dl_sku")
    with card("Every fabric code, month by month", "metres per month across the whole history; sidebar place and category filters apply"):
        mcfg = {"fabric_code": st.column_config.TextColumn("Fabric code", pinned=True), "total_metres": st.column_config.NumberColumn("Total", format="localized")}
        for c in piv.columns[2:]:
            mcfg[c] = st.column_config.NumberColumn(pd.Period(c).strftime("%b %y"), format="localized")
        table(piv, hide_index=True, height=min(560, 36 * (len(piv) + 1) + 4), column_config=mcfg)
        st.download_button("Download the month-by-month grid (CSV)", piv.to_csv(index=False).encode(), "fabric_by_code_and_month.csv", "text/csv", key=f"{key}_dl_grid")


def with_title(df: pd.DataFrame, item: str, col: str | None = None) -> pd.DataFrame:
    """Add a readable product title next to a sku / main_sku column."""
    col = col or item
    if item not in ("main_sku", "sku") or col not in df.columns:
        return df
    out = df.copy()
    out.insert(out.columns.get_loc(col) + 1, "title" if col == item else f"{col}_title", out[col].map(SKU_TITLE).str[:70])
    return out


if D.empty:
    st.warning("No sales match these filters.")
    st.stop()


# ================================================================== pages
if page == "Overview":
    st.title("Demand overview")
    s = A.summary(D.assign(all="all"), "all").iloc[0]
    days = D["date"].nunique()
    k = st.columns(6)
    k[0].metric("Units", f"{s.units:,.0f}")
    k[1].metric("Revenue", inr(s.revenue))
    k[2].metric("Orders", f"{s.orders:,.0f}")
    k[3].metric("Avg selling price", f"₹{s.asp:,.0f}")
    k[4].metric("Units / day", f"{s.units / days:,.0f}")
    k[5].metric("Last 4 wks vs prior 4", f"{s.get('growth_4w_pct', float('nan')):+.1f}%")

    daily = A.daily_series(D)
    fig = go.Figure()
    fig.add_scatter(x=daily.index, y=daily["units"], name="Daily units", mode="lines", line=dict(color=P["muted"], width=1), opacity=0.55,
                    hovertemplate="%{y:,.0f}")
    fig.add_scatter(x=daily.index, y=daily["units"].rolling(7, center=True).mean(), name="7-day average", mode="lines",
                    line=dict(color=P["series"][0], width=2.5), hovertemplate="%{y:,.0f}")
    ev = A.demand_events(D)
    for _, e in (ev[ev["type"] == "Spike"] if not ev.empty else ev).iterrows():
        fig.add_vrect(x0=e["start"] - pd.Timedelta(hours=12), x1=e["end"] + pd.Timedelta(hours=12), fillcolor=P["series"][3], opacity=0.16, line_width=0)
    shown = [e for _, e in events().iterrows() if daily.index.min() <= e["date"] <= daily.index.max()]
    for i, e in enumerate(shown):                                  # three staggered rows so neighbouring festivals never collide
        fig.add_vline(x=e["date"], line=dict(color=P["axis"], width=1, dash="dot"))
        late = (e["date"] - daily.index.min()) / (daily.index.max() - daily.index.min()) > 0.85
        fig.add_annotation(x=e["date"], y=1.0, yref="paper", yshift=-2 - 13 * (i % 3), text=e["event"], showarrow=False, yanchor="top",
                           xanchor="right" if late else "left", xshift=-4 if late else 4, font=dict(size=10, color=P["muted"]))
    st.subheader("Units per day")
    show(style(fig, 380, ytitle="Units / day"))
    st.caption("Shaded bands are detected demand spikes (≥40% above the weekday-adjusted 4-week norm). Festival labels come from `data/reference/events.csv`.")

    c1, c2 = st.columns(2)
    cat = A.summary(D, "category")
    with c1:
        st.subheader("Units by category")
        show(hbar(cat["units"], color=[CAT_COLOR[c] for c in cat.index[::-1]], height=max(200, 28 * len(cat) + 44)))
    with c2:
        st.subheader("Units by region")
        show(hbar(A.summary(D[D["region"] != "Unknown"], "region")["units"], height=max(200, 28 * len(cat) + 44)))
    key_points(INS.overview(D))
    ai_brief({"category summary": cat, "state summary (top 12)": A.state_table(D).head(12), "demand spikes and slumps": ev,
              "category seasonal index by month (100 = own average)": A.seasonal_profile(D)},
             "Give an executive read-out of demand for the selected period.", "overview")

elif page == "Demand calendar":
    st.title("What is in demand, where, in which month")
    if WEATHER.empty:
        st.warning("No weather loaded, so future months cannot be predicted. Run `python -m demand.weather` once.")
        st.stop()
    c = st.columns([2, 3, 3, 2, 1])
    lvl_label = c[0].selectbox("Place", list(ML.PLACE_LEVELS))
    level = ML.PLACE_LEVELS[lvl_label]
    place = None
    by_units = lambda col, frame: frame.groupby(col)["quantity"].sum().sort_values(ascending=False).index.tolist()
    if level == "district":
        st_pick = c[1].selectbox("State", [s for s in by_units("state", D_ALL) if s != "UNKNOWN"])
        place = c[2].selectbox("District", [x for x in by_units("district", D_ALL[D_ALL["state"] == st_pick]) if x != "UNKNOWN"])
    elif level:
        place = c[1].selectbox(lvl_label, [x for x in by_units(level, D_ALL) if x.upper() != "UNKNOWN"])
    item_label = c[3].selectbox("Show", ["Category", "SKU"])
    top = c[4].number_input("Top", 3, 15, 5)
    item = "category" if item_label == "Category" else "main_sku"
    base = D_ALL[D_ALL["category"].isin(f_cats)] if f_cats else D_ALL
    pred_state = ml_predict_state(_mtime())
    if f_cats:
        pred_state = pred_state[pred_state["category"].isin(f_cats)]
    cal = ML.demand_calendar(base, pred_state, level, place, item, int(top))
    if cal.empty:
        st.warning("No sales for this place.")
        st.stop()
    where = place or "All India"
    here_units = (base if level is None else base[base[level] == place])["quantity"].sum()
    st.caption(f"**{where}** · {here_units:,.0f} units in the {N_MONTHS} months of history ({HIST_SPAN})"
               + (" · district location from PIN code via the India Post directory" if level == "district" else ""))

    def grid(kind):
        g = cal[cal["kind"] == kind]
        label = g["item"].map(lambda v: f"{v} · {str(SKU_TITLE.get(v, ''))[:38]}" if item == "main_sku" else v)
        cell = label + "  (" + g["units"].map("{:,.0f}".format) + ")"
        t = g.assign(cell=cell).pivot(index="rank", columns="month", values="cell")
        t.columns = [pd.Period(m).strftime("%b %y") for m in t.columns]
        return t

    st.subheader("Actual: top sellers each month")
    table(grid("actual"))
    st.subheader("Predicted: expected top sellers each month")
    fut = grid("predicted")
    table(fut.iloc[:, :16])
    notes = ["Future months come from the ML model (weather normals + festival calendar, 0% growth assumed); units in brackets."]
    if level == "district":
        notes.append("The model predicts at state level; a district gets its historical share of its state, category by category.")
    if item == "main_sku":
        notes.append("SKUs are the category prediction split by each SKU's share over the last 12 weeks (only SKUs sold in the last 28 days), "
                     "so the *order* of SKUs inside a category stays as it is today; what changes month to month is the category mix. "
                     "New launches and stock-outs will change it.")
    st.caption(" ".join(notes))

    pm = ML.place_monthly(base, pred_state, level, place)
    cats = [c_ for c_ in CATS if c_ in pm.columns]
    if True:                                                     # full-width rows: 23 months need the room
        st.subheader("Units per month")
        tot = pm[cats].sum(axis=1)
        fig = go.Figure()
        a, p_ = tot[pm["kind"] == "actual"], tot[pm["kind"] == "predicted"].iloc[:16]
        fig.add_scatter(x=a.index, y=a.values, name="Actual", mode="lines+markers", line=dict(color=P["ink2"], width=2), marker=dict(size=6))
        fig.add_scatter(x=p_.index, y=p_.values, name="Predicted", mode="lines+markers", line=dict(color=P["series"][0], width=2), marker=dict(size=6))
        show(mark_forecast_start(style(fig, 320, ytitle="Units / month"), p_.index[0]))
        st.subheader("When each category runs hot or cold")
        keep = [c_ for c_ in cats if pm[c_].sum() >= max(60, 0.004 * pm[cats].sum().sum())]
        yr = pm.loc[pm.index[:N_MONTHS + 12], keep]
        idx = (yr.div(yr.mean()) * 100).T
        idx.columns = [pd.Period(m).strftime("%b %y") for m in idx.columns]
        show(heat(idx, diverging_mid=100))
    st.caption(f"Heatmap: index 100 = that category's average month in this place; the first {N_MONTHS} columns are actual, the rest predicted.")

    key_points(INS.calendar(pm, where), "What to expect and when to order")
    ai_brief({f"top {item_label} per month, actual and predicted ({where})": cal,
              f"units by month and category ({where})": pm.iloc[:N_MONTHS + 12]},
             f"For {where}: say which products are in demand in which months, what to stock and when (production lead time about 6-8 weeks), "
             "which months need the most and the least inventory, and what is uncertain. Treat 'predicted' rows as model estimates.", "calendar")

elif page == "Most & least ordered":
    st.title("Most and least ordered")
    c = st.columns([2, 2, 2, 2])
    level = c[0].selectbox("Item", list(ITEM_LEVELS))
    contexts = {"Month": "month", "Week": "week", "Date": "date", "Season": "season", "Temperature band": "temp_band", "Rain": "rain_band"}
    ctx_label = c[1].selectbox("By", list(contexts))
    scope_label = c[2].selectbox("Within", ["All India", "Region", "State", "District"],
                                 help="District comes from the PIN code. Pick a state in the sidebar first to keep the table readable.")
    metric_label = c[3].selectbox("Rank by", ["Units", "Over-index (lift)"], disabled=ctx_label == "Date",
                                  help="Units names the biggest sellers. Over-index shows what is distinctively strong or weak in that "
                                       "region / season / climate: 100 = sells there exactly as it does everywhere.")
    item, context = ITEM_LEVELS[level], contexts[ctx_label]
    scope = {"All India": None, "Region": "region", "State": "state", "District": "district"}[scope_label]
    metric = "lift" if metric_label.startswith("Over") and ctx_label != "Date" else "units"
    c = st.columns([2, 2, 4])
    min_units = c[0].number_input("Item must have sold at least (units, in selection)", 1, 5000, 300 if metric == "lift" else 50, step=50)
    n = c[1].number_input("Show top / bottom", 1, 25, 5)
    if item == "sku":
        c[2].warning("Raw SKUs split one listing across aliases (%-OOS, -NEW, %-8EYT): a SKU can look like it died when sales just moved to its alias.", icon="⚠️")
    if context == "date" and scope in ("state", "district"):
        st.info("Date x State / District is too fine to be meaningful (most cells are 0-2 units). Use Region, or Month x State / District.")
        st.stop()

    rk = ranked(_mtime(), FILT, item, context, scope, int(n), int(min_units), metric)
    if rk.empty:
        st.warning("Nothing qualifies. Lower the minimum units.")
        st.stop()
    ex = A.extremes(rk, item)
    st.subheader(f"Winner and laggard per {ctx_label.lower()}" + (f" and {scope_label.lower()}" if scope else ""))
    table(with_title(with_title(ex, item, f"most_{item}"), item, f"least_{item}"), hide_index=True, height=380)
    st.caption("An item only competes in periods between its first and last sale, so unlaunched or discontinued items are not counted as "
               "'least ordered'. Ties at the bottom go to the bigger product. `zero_sellers` = competing items that sold nothing in that cell.")

    st.subheader("Look inside one cell")
    keys = [k for k in (scope, context) if k]
    labels = rk[keys].astype(str).agg(" · ".join, axis=1)
    cells = labels.drop_duplicates().tolist()
    pick = st.selectbox("Cell", cells, index=len(cells) - 1)
    sel = rk[labels == pick]
    c1, c2 = st.columns(2)
    for col, side, label in ((c1, "Most", "Most ordered"), (c2, "Least", "Least ordered")):
        with col:
            st.markdown(f"**{label}**")
            table(with_title(sel[sel["side"] == side][["rank", item, "units", "lift", "item_total_units"]], item), hide_index=True)

    st.subheader("When and where each item peaks")
    pk = A.item_peaks(D, item, int(min_units))
    table(with_title(pk, item), hide_index=True, height=380)
    st.caption("Best / weakest month are by units within the item's selling life. Over-indexed region / season / temperature band show where it sells "
               "disproportionately (lift 150 = 50% more than its overall share would predict).")
    ai_brief({"winner and laggard per cell": ex.tail(60), "item peaks (top 40)": pk.head(40)},
             f"Explain which {level} are most and least ordered by {ctx_label.lower()}" + (f" within each {scope_label.lower()}" if scope else "") +
             ", what pattern that shows, and what to do about the laggards.", "ranks")

elif page == "Forecast & suggestions":
    st.title("Forecast and suggestions")
    levels = {"Total": None, "Category": "category", "Region": "region", "Curtain type": "curtain_type", "SKU (aliases merged)": "main_sku"}
    c = st.columns([2, 2, 4])
    lvl = c[0].selectbox("Forecast level", list(levels))
    horizon = c[1].slider("Weeks ahead", 4, 16, 12)
    by = levels[lvl]
    try:
        fc = forecasts(_mtime(), FILT, by, horizon)
    except ValueError as e:
        st.warning(str(e))
        st.stop()
    hist = A.weekly_matrix(D.assign(_all="All") if by is None else D.dropna(subset=[by]), by or "_all")
    order = hist.iloc[:, -8:].sum(axis=1).sort_values(ascending=False).index
    have = set(fc["group"])
    groups = [g for g in order if g in have]
    grp = c[2].selectbox(lvl, groups, format_func=lambda g: f"{g} · {str(SKU_TITLE.get(g, ''))[:70]}" if by == "main_sku" else str(g)) if by else "All"
    one, h = fc[fc["group"] == grp].set_index("week"), hist.loc[grp].iloc[-30:]

    fig = go.Figure()
    fig.add_scatter(x=list(one.index) + list(one.index[::-1]), y=list(one["high"]) + list(one["low"][::-1]), fill="toself", line=dict(width=0),
                    fillcolor="rgba(42,120,214,0.15)", name="80% band", hoverinfo="skip")
    fig.add_scatter(x=h.index, y=h.values, name="Actual", mode="lines", line=dict(color=P["ink2"], width=2))
    fig.add_scatter(x=one.index, y=one["baseline"], name="Baseline forecast", mode="lines", line=dict(color=P["series"][0], width=2))
    if (one["festive_multiplier"] != 1).any():
        fig.add_scatter(x=one.index, y=one["festive_scenario"], name="Festive scenario (2025 uplift)", mode="lines",
                        line=dict(color=P["series"][1], width=2, dash="dot"))
    show(style(fig, 380, ytitle="Units / week"))
    k = st.columns(4)
    k[0].metric(f"Baseline, next {horizon} wks", f"{one['baseline'].sum():,.0f}")
    k[1].metric("Festive scenario", f"{one['festive_scenario'].sum():,.0f}")
    k[2].metric(f"Last {horizon} wks actual", f"{hist.loc[grp].iloc[-horizon:].sum():,.0f}")
    k[3].metric("Method", one["method"].iloc[0])
    key_points(INS.forecast(one.reset_index(), float(hist.loc[grp].iloc[-horizon:].sum()), horizon))
    st.caption("Baseline = damped-trend smoothing of recent weeks with an 80% band. The festive scenario applies the uplift seen at the same "
               "distance from Diwali in 2025 (Diwali 2026: 8 Nov, from `events.csv`), including the sale opening four weeks before Diwali week. "
               "It rests on one observation of one festive season. Treat it as the upside case, not a prediction.")

    if by:
        st.subheader(f"All {lvl.lower()} forecasts · next {horizon} weeks")
        tot = fc.groupby("group").agg(baseline=("baseline", "sum"), low=("low", "sum"), high=("high", "sum"),
                                      festive_scenario=("festive_scenario", "sum"), method=("method", "first"))
        tot[f"last_{horizon}w_actual"] = hist.iloc[:, -horizon:].sum(axis=1)
        tot["change_pct"] = ((tot["baseline"] / tot[f"last_{horizon}w_actual"].clip(lower=1) - 1) * 100).round(1)
        tot = tot.round(0).sort_values("baseline", ascending=False).reset_index().rename(columns={"group": by})
        table(with_title(tot, by), hide_index=True, height=320)

    with st.expander("How accurate is this? (backtest on your own history)"):
        if st.toggle("Run the backtest", key="run_bt"):                  # an expander's body always executes, so gate the work
            table(backtests(_mtime(), FILT, by), hide_index=True)
        st.markdown("The model is run as of four past dates and scored on the 8 weeks that followed. **wape_pct** is the week-by-week error, "
                    "**period_total_error_pct** the error on the 8-week total, **bias_pct** above 0 means it over-forecast. "
                    "At SKU level most items sell a handful of units a week, so weekly error is large: plan SKUs on multi-week totals, and "
                    "trust the top sellers' forecasts far more than the tail's.")

    st.subheader("Suggested actions")
    key_points(INS.actions(D, lifecycle(_mtime()), forecasts(_mtime(), FILT, "category", 12)), "Action list")
    st.caption("Above: rule-based, free and instant. Below: Claude reads the forecast, lifecycle, regional over-index and climate sensitivity "
               f"and writes a reasoned plan. Runs through: {_ai_label()}.")
    if st.button("✨ Ask Claude for a 12-week plan", type="primary"):
        from demand import ai
        lc = lifecycle(_mtime())
        cols = ["main_sku", "title", "category", "stage", "units_last_4w", "growth_vs_category_pct_wk", "recent_vs_peak_share", "stockout_suspected", "longest_gap_days"]
        tables = {
            "forecast by category (12-week totals)": F.forecast(D, "category").groupby("group")[["baseline", "festive_scenario"]].sum(),
            "forecast by region (12-week totals)": F.forecast(D, "region").groupby("group")[["baseline", "festive_scenario"]].sum(),
            "category: last 8 weeks direction": A.trend_table(D, "category"),
            "growth-stage products": lc[lc["stage"] == "Growth"].nlargest(20, "units_last_4w")[cols],
            "largest declining products": lc[lc["stage"] == "Decline"].nlargest(20, "units_total")[cols],
            "category over-index by region (100 = national rate)": A.category_index_by_state(D.assign(state=D["region"]), "category", 0),
            "category index by season (100 = own average)": A.season_index(D_ALL),
            "weather sensitivity by category": A.weather_sensitivity(D_ALL, WEATHER),
            "SKU peaks (top 30)": A.item_peaks(D, "main_sku", 300).head(30),
        }
        try:
            with st.spinner("Claude is drafting the plan …"):
                st.session_state["suggestions"] = ai.suggestions(tables)
        except Exception as e:
            st.session_state["suggestions"] = "⚠️ " + ai.friendly_error(e)
    if out := st.session_state.get("suggestions"):
        with st.container(border=True):
            st.markdown(out)

elif page == "Products":
    st.title("What is selling")
    levels = {"Product (ASIN)": "asin", "Design family": "family", "Category": "category", "Curtain type": "curtain_type",
              "Curtain length": "curtain_length", "Pack size": "pack_size"}
    level = st.segmented_control("Level", list(levels), default="Product (ASIN)") or "Product (ASIN)"
    by = levels[level]
    if by == "asin":
        ptab = A.product_table(D, PRODUCTS)
        view = ptab[["asin", "title", "category", "family", "units", "revenue", "asp", "unit_share_pct", "last_4w", "prev_4w", "growth_4w_pct"]]
    else:
        ptab = A.summary(D.dropna(subset=[by]), by).reset_index()
        view = ptab
    table(view, hide_index=True, height=380, column_config={
        "revenue": st.column_config.NumberColumn("revenue ₹", format="localized"), "units": st.column_config.NumberColumn(format="localized"),
        "unit_share_pct": st.column_config.ProgressColumn("unit share %", min_value=0, max_value=float(view["unit_share_pct"].max()), format="%.2f"),
        "growth_4w_pct": st.column_config.NumberColumn("4w growth %", format="%+.1f"), "title": st.column_config.TextColumn(width="large")})

    c1, c2 = st.columns([1, 1])
    with c1:
        st.subheader("Concentration")
        pa = A.pareto(D)
        n80 = int((pa["cum_share_pct"] < 80).sum() + 1)
        fig = go.Figure(go.Scatter(x=pa["rank"], y=pa["cum_share_pct"], mode="lines", line=dict(color=P["series"][0], width=2),
                                   hovertemplate="Top %{x:,} products: %{y:.1f}% of units<extra></extra>"))
        fig.add_hline(y=80, line=dict(color=P["axis"], width=1, dash="dot"))
        show(style(fig, 300, legend=False, ytitle="Cumulative % of units", xtitle="Products ranked by units"))
        st.caption(f"**{n80:,}** of {len(pa):,} products make 80% of units; {int((D.groupby('asin')['quantity'].sum() < 10).sum()):,} sold fewer than 10.")
    with c2:
        st.subheader(f"Movers · last {cfg.TREND_WEEKS} weeks")
        tr = A.trend_table(D, by if by != "asin" else "asin", min_units=80)
        if tr.empty:
            st.info("Select at least 8 complete weeks to see movers.")
        else:
            if by == "asin":
                tr = tr.join(PRODUCTS.set_index("asin")["title"])
            movers = pd.concat([tr[tr["direction"] == "Rising"].head(8), tr[tr["direction"] == "Falling"].tail(8)])
            table(movers.reset_index(), hide_index=True, height=300,
                         column_config={"growth_pct_per_week": st.column_config.NumberColumn("% / week", format="%+.1f")})

    st.subheader("Product drill-down")
    opts = A.product_table(D, PRODUCTS).head(500)
    pick = st.selectbox("Product", opts["asin"], format_func=lambda a: f"{a} · {opts.set_index('asin').at[a, 'title'][:90]}")
    dp = D[D["asin"] == pick]
    w = A.weekly_matrix(dp.assign(k="Units"), "k").T
    w = w.reindex(A.complete_weeks(D), fill_value=0)
    c1, c2 = st.columns([2, 1])
    with c1:
        show(lines(w, {"Units": P["series"][0]}, 280, ytitle="Units / week"))
    with c2:
        show(hbar(dp.groupby("state")["quantity"].sum().sort_values(ascending=False).head(8), height=280))
    lc_row = lifecycle(_mtime()).set_index("asin").loc[pick]
    st.caption(f"Stage **{lc_row['stage']}** · SKUs: {PRODUCTS.set_index('asin').at[pick, 'skus']} · "
               f"median price ₹{dp['unit_price'].median():,.0f} · {'⚠️ possible stock-out gap of ' + str(int(lc_row['longest_gap_days'])) + ' days' if lc_row['stockout_suspected'] else 'no long sales gaps'}")

elif page == "Geography":
    st.title("Where it sells")
    stt = A.state_table(D)
    c1, c2 = st.columns([1, 1])
    with c1:
        st.subheader("Units by state")
        show(hbar(stt["units"].head(15)))
    with c2:
        st.subheader("Top cities")
        show(hbar(D.groupby("city")["quantity"].sum().sort_values(ascending=False).head(15)))
    st.subheader("State table")
    table(stt.reset_index()[["state", "region", "units", "revenue", "asp", "unit_share_pct", "asins", "growth_4w_pct"]], hide_index=True,
                 height=300, column_config={"growth_4w_pct": st.column_config.NumberColumn("4w growth %", format="%+.1f"),
                                                             "revenue": st.column_config.NumberColumn("revenue ₹", format="localized")})
    st.subheader("Districts")
    st_pick = st.selectbox("State", [s for s in stt.index if s != "UNKNOWN"], key="geo_state")
    ds = D[(D["state"] == st_pick) & (D["district"] != "UNKNOWN")]
    dt = A.summary(ds, "district")
    dt["share_of_state_pct"] = (dt["units"] / dt["units"].sum() * 100).round(1)
    top_cat = ds.groupby(["district", "category"])["quantity"].sum().reset_index().sort_values("quantity", ascending=False).drop_duplicates("district")
    dt["top_category"] = top_cat.set_index("district")["category"]
    best_sku = ds.groupby(["district", "main_sku"])["quantity"].sum().reset_index().sort_values("quantity", ascending=False).drop_duplicates("district")
    dt["top_sku"] = best_sku.set_index("district")["main_sku"]
    c1, c2 = st.columns([2, 3])
    with c1:
        show(hbar(dt["units"].head(12)))
    with c2:
        table(dt.reset_index()[["district", "units", "share_of_state_pct", "revenue", "asp", "growth_4w_pct", "top_category", "top_sku"]],
                     hide_index=True, height=380,
                     column_config={"growth_4w_pct": st.column_config.NumberColumn("4w growth %", format="%+.1f"),
                                    "revenue": st.column_config.NumberColumn("revenue ₹", format="localized")})
    big_d = dt.index[dt["units"] >= 400][:15]
    if len(big_d) >= 2:
        di = A.category_index_by_state(ds[ds["district"].isin(big_d)].assign(state=lambda x: x["district"]), "category", 0)
        di = di.loc[:, ds.groupby("category")["quantity"].sum().reindex(di.columns) >= 150]
        st.markdown(f"**What each district of {st_pick.title()} over- and under-buys** (index 100 = the state's own rate)")
        show(heat(di.loc[[x for x in big_d if x in di.index]], diverging_mid=100))
    st.caption("District = the India Post district of the order's PIN code (buyer-typed city names have 9,500 spellings and are not used). "
               "98.8% of orders match the directory exactly; 1.2% use the district of neighbouring PINs.")

    st.subheader("What each state over- and under-buys")
    dim = st.segmented_control("Compare by", ["category", "curtain_type", "curtain_length"], default="category", format_func=pretty) or "category"
    idx = A.category_index_by_state(D.dropna(subset=[dim]), dim, min_state_units=3000)
    idx = idx.loc[:, D.groupby(dim)["quantity"].sum().loc[idx.columns] >= 700]
    show(heat(idx.loc[stt.index.intersection(idx.index)], diverging_mid=100))
    st.caption("Index 100 = the state buys this group at the national rate. 130 = 30% more than its size predicts (red), 70 = 30% less (blue).")
    key_points(INS.geography(D))
    ai_brief({"state table": stt.head(20), f"{dim} index by state": idx}, "Explain the geographic pattern of demand and where to focus inventory placement and ads.", "geo")

elif page == "Trends":
    st.title("When demand rises and falls")
    dim = st.segmented_control("Break down by", ["category", "region", "curtain_type", "curtain_length"], default="category", format_func=pretty) or "category"
    wk = top_n_plus_other(D.dropna(subset=[dim]), dim)
    colors = {c: (CAT_COLOR.get(c) if dim == "category" else None) or (OTHER if str(c).startswith("Other ") else P["series"][i % 8]) for i, c in enumerate(wk.columns)}
    mode = st.segmented_control("Scale", ["Indexed (own average = 100)", "Units per week"], default="Indexed (own average = 100)",
                                help="Curtains are ~80% of units, so on a units scale every other line is flat along the bottom. "
                                     "Indexed puts each group on its own average so their shapes can be compared.") or "Indexed (own average = 100)"
    plot = wk if mode == "Units per week" else wk / wk.mean() * 100
    show(lines(plot, colors, 400, ytitle="Units / week" if mode == "Units per week" else "Index"))
    st.caption("Only complete Monday–Sunday weeks. Use the indexed view to compare the shape of small and large groups on one axis.")

    c1, c2 = st.columns([1, 2])
    with c1:
        st.subheader("Day-of-week pattern")
        wd = A.weekday_profile(D)
        fig = go.Figure(go.Bar(x=wd.index, y=wd.values, marker=dict(color=P["series"][0], cornerradius=4), text=[f"{v:.0f}" for v in wd.values],
                               textposition="outside", hovertemplate="%{x}: %{y:.0f}<extra></extra>"))
        fig.add_hline(y=100, line=dict(color=P["axis"], width=1))
        show(style(fig, 300, legend=False, ytitle="Index (avg day = 100)"))
    with c2:
        st.subheader(f"Direction over the last {cfg.TREND_WEEKS} weeks")
        tr = A.trend_table(D.dropna(subset=[dim]), dim)
        table(tr.reset_index(), hide_index=True, height=300,
                     column_config={"growth_pct_per_week": st.column_config.NumberColumn("% / week", format="%+.1f")})
    st.subheader("Detected demand events")
    ev = A.demand_events(D)
    if not ev.empty:
        ev = ev.assign(start=ev["start"].dt.strftime("%d %b %Y"), end=ev["end"].dt.strftime("%d %b %Y"))
    if ev.empty:
        st.info("No spikes or slumps in this selection.")
    else:
        table(ev, hide_index=True)
    key_points(INS.trends(D, dim))
    ai_brief({"weekly units": wk.tail(16), "recent direction": tr, "events": ev, "weekday index": wd.to_frame("index")},
             "Explain what is rising, what is falling, and whether the moves look seasonal, event-driven or structural.", "trends")

elif page == "Season & climate":
    st.title("Season and climate")
    st.info(f"History is {N_MONTHS} months ({HIST_SPAN}): each calendar month has been seen once, so the seasonal shape is a single observation. "
            "The weather model below does not have that limit: it compares states with each other inside the same week.", icon="ℹ️")
    dim = st.segmented_control("Group", ["category", "curtain_type", "curtain_length"], default="category", format_func=pretty) or "category"
    dd = D_ALL.dropna(subset=[dim])                       # climate needs the full period and every state
    if f_cats:
        dd = dd[dd["category"].isin(f_cats)]
    big = dd.groupby(dim)["quantity"].sum()
    dd = dd[dd[dim].isin(big[big >= 700].index)]

    st.subheader("Seasonal shape · units per day by month")
    show(heat(A.seasonal_profile(dd, dim), diverging_mid=100))
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("By Indian season")
        show(heat(A.season_index(dd, dim), diverging_mid=100))
    with c2:
        st.subheader("Demand by temperature band")
        tr = A.temperature_response(dd, WEATHER, dim)
        if tr.empty:
            st.info("Weather not loaded. Run `python -m demand.weather`.")
        else:
            show(heat(tr, diverging_mid=100))
    st.caption("Index 100 = normal for that group. Temperature bands are weekly mean daily-max at each state's main city, net of state size and national week effects.")

    st.subheader("Weather sensitivity")
    ws = A.weather_sensitivity(dd, WEATHER, dim)
    if ws.empty:
        st.info("Not enough weather or volume for a regression on this selection.")
    else:
        eff = ws["per_1C_hotter_pct"].sort_values(ascending=False)
        show(hbar(eff, color=[P["series"][7] if v > 0 else P["series"][0] for v in eff.iloc[::-1]], fmt="+.1f", xtitle="% change in weekly units per +1°C"))
        table(ws.reset_index(), hide_index=True)
        st.caption("Two-way fixed effects (state + week) on log weekly units across the larger states. |t| ≥ 2.5 moderate, ≥ 4 strong; "
                   "standard errors are not clustered, so treat borderline values with caution.")

    st.subheader("State explorer")
    c1, c2 = st.columns(2)
    stt = c1.selectbox("State", A.state_table(D_ALL).index[:20])
    grp = c2.selectbox(dim.replace("_", " ").title(), big.sort_values(ascending=False).index)
    sw = A.weekly_matrix(dd[(dd["state"] == stt) & (dd[dim] == grp)].assign(k="Units"), "k").T.reindex(A.complete_weeks(D_ALL), fill_value=0)
    show(lines(sw, {"Units": P["series"][0]}, 230, ytitle=f"{grp} units / week"))
    if not WEATHER.empty:
        wx = WEATHER[WEATHER["state"] == stt].set_index("date").resample("W-MON", label="left", closed="left").agg({"temp_max": "mean", "rain_mm": "sum"})
        wx = wx.reindex(sw.index)
        c1, c2 = st.columns(2)
        with c1:
            show(lines(wx[["temp_max"]].rename(columns={"temp_max": "Max temp °C"}), {"Max temp °C": P["series"][7]}, 200, ytitle="°C"))
        with c2:
            show(lines(wx[["rain_mm"]].rename(columns={"rain_mm": "Rain mm"}), {"Rain mm": P["series"][2]}, 200, ytitle="mm / week"))
    key_points(INS.climate(dd, ws, dim))
    ai_brief({"seasonal index by month": A.seasonal_profile(dd, dim), "index by season": A.season_index(dd, dim), "weather sensitivity": ws,
              "demand index by temperature band": tr},
             "Explain how season and weather affect each group, which effects are trustworthy, and what that implies for inventory timing by region.", "climate")

elif page == "Lifecycle":
    st.title("Product lifecycle")
    lc = lifecycle(_mtime())
    if f_cats:
        lc = lc[lc["category"].isin(f_cats)]
    ss = A.stage_summary(lc)
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Products per stage")
        show(hbar(ss["asins"], color=[STAGE_COLOR[s] for s in ss.index[::-1]]))
    with c2:
        st.subheader("Share of last 4 weeks' units")
        show(hbar(ss["share_of_recent_units_pct"], color=[STAGE_COLOR[s] for s in ss.index[::-1]], fmt=".1f"))
    with st.expander("How stages are assigned"):
        st.markdown(f"""
- **Dormant** – no sale in the last {cfg.DORMANT_DAYS} days.  **Launch** – first sale within the last {cfg.LAUNCH_DAYS} days.
- **Sporadic** – under {cfg.SPORADIC_UNITS_26W} units in 26 weeks; too little signal for a trend.
- **Growth / Decline** – the product's *share of its category* moved by ≥ {cfg.GROWTH_PCT_WK:g}% per week over the last {cfg.TREND_WEEKS} weeks
  (and the slope is statistically distinguishable from noise), or it now sells under 40% of its peak share. Using share keeps a
  category-wide seasonal dip from marking every product as declining.  **Mature** – everything else.
- Products already on sale when the data begins have an unknown true age (`launch_date_known = False`).
- ⚠️ *Stock-out suspected* marks steady sellers with a ≥{cfg.STOCKOUT_GAP_DAYS}-day zero-sales gap that later resumed. Until FBA inventory is
  loaded, a "Decline" on such a product may be supply, not demand. Thresholds live in `demand/config.py`.""")

    pick_stage = st.pills("Stage", A.STAGES, default="Growth") or "Growth"
    cols = ["asin", "title", "category", "stage", "units_last_4w", "units_total", "growth_vs_category_pct_wk", "growth_pct_wk", "trend_t_stat",
            "recent_vs_peak_share", "age_days", "launch_date_known", "days_since_sale", "stockout_suspected", "longest_gap_days"]
    rows = lc[lc["stage"] == pick_stage].sort_values("units_total" if pick_stage == "Dormant" else "units_last_4w", ascending=False)
    table(rows[cols], hide_index=True, height=360, column_config={
        "title": st.column_config.TextColumn(width="large"), "growth_vs_category_pct_wk": st.column_config.NumberColumn("vs category %/wk", format="%+.1f"),
        "growth_pct_wk": st.column_config.NumberColumn("units %/wk", format="%+.1f")})

    if not rows.empty:
        pick = st.selectbox("Sales curve", rows["asin"].head(300), format_func=lambda a: f"{a} · {rows.set_index('asin').at[a, 'title'][:90]}")
        w = A.weekly_matrix(D_ALL[D_ALL["asin"] == pick].assign(k="Units"), "k").T.reindex(A.complete_weeks(D_ALL), fill_value=0)
        show(lines(w, {"Units": STAGE_COLOR[pick_stage]}, 260, ytitle="Units / week"))
    key_points(INS.lifecycle(lc))
    ai_brief({"stage summary": ss, "top growth products": lc[lc["stage"] == "Growth"].nlargest(15, "units_last_4w")[cols],
              "largest declining products": lc[lc["stage"] == "Decline"].nlargest(15, "units_total")[cols],
              "recent launches": lc[lc["stage"] == "Launch"].nlargest(10, "units_last_4w")[cols]},
             "Assess the health of the product portfolio by lifecycle stage and recommend actions per stage.", "lifecycle")

elif page == "Future years (ML)":
    st.title("Prediction for the coming months and years")
    if WEATHER.empty:
        st.warning("No weather loaded. Run `python -m demand.weather` once (needs internet), then reload.")
        st.stop()
    c = st.columns([2, 4, 2])
    until = c[0].selectbox("Predict until", ["2027-12-31", "2028-12-31"], index=1, format_func=lambda v: f"Dec {v[:4]}")
    growth = c[1].slider("Assumed underlying growth, % per year", -30, 50, 0, 5,
                         help="Year-on-year growth cannot be measured until a month repeats (September 2026 will be the first), so it is your input, "
                              "not the model's. One hint from the data: ordinary days in Sep 2025 and in Aug 2026 both ran at about 1,100 units. "
                              "0 = the business repeats its 2025-26 level under normal weather and the festival calendar.")
    weather_note = ML.load_normals(WEATHER)[1]
    pred = ml_predict(_mtime(), until, "revert", float(growth))
    if f_cats:
        pred = pred[pred["category"].isin(f_cats)]
    if f_regions:
        pred = pred[pred["region"].isin(f_regions)]
    pred = pred[pred["region"] != "Unknown"]
    hist = D_ALL[(D_ALL["region"] != "Unknown") & D_ALL["category"].isin(pred["category"].unique()) & D_ALL["region"].isin(pred["region"].unique())]
    hist_m = hist.groupby(["region", "month"])["quantity"].sum().unstack("region")
    pred_m = pred.groupby(["region", "month"])["units"].sum().unstack("region")
    regions = hist_m.sum().sort_values(ascending=False).index.tolist()
    REGION_COLOR = {r: P["series"][i] for i, r in enumerate(sorted(D_ALL["region"].unique()))}

    st.subheader("Units per month, all selected regions")
    fig = go.Figure()
    fig.add_scatter(x=hist_m.index, y=hist_m.sum(axis=1), name="Actual", mode="lines+markers", line=dict(color=P["ink2"], width=2), marker=dict(size=6))
    fig.add_scatter(x=pred_m.index, y=pred_m.sum(axis=1), name="Predicted", mode="lines+markers", line=dict(color=P["series"][0], width=2), marker=dict(size=6))
    show(mark_forecast_start(style(fig, 360, ytitle="Units / month"), pred_m.index[0]))

    st.subheader("By region")
    fig = go.Figure()
    for r in regions:
        fig.add_scatter(x=hist_m.index, y=hist_m[r], name=r, legendgroup=r, mode="lines", line=dict(color=REGION_COLOR[r], width=2))
        fig.add_scatter(x=pred_m.index, y=pred_m[r], name=f"{r} (predicted)", legendgroup=r, showlegend=False, mode="lines",
                        line=dict(color=REGION_COLOR[r], width=2, dash="dot"))
    show(mark_forecast_start(style(fig, 420, ytitle="Units / month"), pred_m.index[0]))
    st.caption("Solid = actual, dotted = predicted. The model works from weather and the festival calendar, not from 'same month last year': "
               "September 2025 held the opening of the festive sale, September 2026 will not (Diwali moves from 20 Oct to 8 Nov), "
               "so the two Septembers are predicted to differ.")

    yearly = pred.assign(period=pred["month"].str[:4]).groupby(["region", "period"]).agg(units=("units", "sum"), revenue=("revenue", "sum"))
    months_in = pred.groupby(pred["month"].str[:4])["month"].nunique()
    yu = yearly["units"].unstack("period").round(0)
    yu.columns = [f"{p} ({months_in[p]} mo)" for p in yu.columns]
    yu.loc["ALL"] = yu.sum()
    c1, c2 = st.columns([2, 3])
    with c1:
        st.subheader("Predicted units by year")
        table(yu.style.format("{:,.0f}"))
        st.caption(f"For scale: the {N_MONTHS} months of history total {hist['quantity'].sum():,.0f} units for this selection.")
    with c2:
        st.subheader("Seasonal shape by region (first full year)")
        full = [p for p, n in months_in.items() if n == 12]
        if full:
            fy = pred[pred["month"].str[:4] == full[0]].groupby(["region", "month"])["units"].sum().unstack("month")
            fy.columns = [pd.Period(m).strftime("%b") for m in fy.columns]
            show(heat((fy.div(fy.mean(axis=1), axis=0) * 100).loc[[r for r in regions if r in fy.index]], diverging_mid=100, height=280))
            st.caption("Index 100 = that region's average month. Shows which months each region runs hot or cold.")

    st.subheader("Region x category detail")
    detail = pred.pivot_table(index=["region", "category"], columns="month", values="units", aggfunc="sum").round(0)
    table(detail, height=320)
    st.download_button("Download prediction (CSV)", pred.to_csv(index=False).encode(), "homemonde_prediction_by_region_month.csv", "text/csv")

    st.subheader("What the model has learned")
    dr = ml_drivers(_mtime())
    t1, t2, t3 = st.tabs(["Temperature", "Rain", "Around Diwali"])
    with t1:
        show(heat(dr["temperature"], diverging_mid=100))
        st.caption("Demand index of each category as the weekly mean daily-max temperature changes, other things typical (100 = the category's average over this range).")
    with t2:
        show(heat(dr["rain"], diverging_mid=100))
        st.caption("Index versus a dry week.")
    with t3:
        show(heat(dr["diwali"], diverging_mid=100))
        st.caption("Index versus an ordinary week, from the single festive season in the data (Diwali 20 Oct 2025): the lift starts four weeks before Diwali week, "
                   "when the Amazon festive sale opened on 22 Sep, peaks one to two weeks before Diwali, and demand dips right after. Future Diwali dates come from `events.csv`: 8 Nov 2026, 29 Oct 2027, 17 Oct 2028.")
    st.warning("One year cannot separate 'sells in the heat' from 'was launched or advertised in summer'. Mattress Protector and Sofa/Chair Cover took off "
               "in May-July 2026, so the model reads them as strongly heat- and rain-driven. That may be true (waterproof protectors in the monsoon) or an "
               "artefact of timing; believe it only after a second summer. The curtain, bedsheet, comforter and duvet-cover responses agree with the "
               "separate state-versus-state regression on the Season & climate page and are better founded.", icon="⚠️")

    with st.expander("How accurate is it? (validation)"):
        if st.toggle("Run the validation", key="run_mlval"):
            blocked, tail = ml_validation(_mtime())
            st.markdown("**Test 1: 4-week blocks held out across the year** (conditions inside the range the model has seen)")
            table(blocked)
            st.markdown(f"**Test 2: the last 12 weeks held out** ({tail['holdout']}): the model must predict a monsoon it has never seen")
            table(tail["wape"])
            st.markdown("Figures are WAPE: total absolute error as a % of actual units (lower is better). Read together: the model explains part of the "
                        "seasonal movement (test 1) but adds nothing over a plain average when pushed into unseen conditions (test 2). "
                        "Treat months beyond the first half-year as a reasoned scenario, not a measured forecast.")

    st.subheader("Written outlook")
    st.markdown(ML.outlook_text(pred, hist, growth, weather_note))
    ai_brief({"predicted units by region and year": yu, "predicted units by region and month": pred_m.round(0),
              "predicted units by category and year": pred.assign(y=pred["month"].str[:4]).pivot_table(index="category", columns="y", values="units", aggfunc="sum").round(0),
              "actual units by region and month (history)": hist_m, "learned temperature response (index)": dr["temperature"],
              "learned Diwali response (index)": dr["diwali"], "lifecycle stage summary": A.stage_summary(lifecycle(_mtime()))},
             f"Write the theoretical demand outlook for the coming years, region by region. Assumptions in force: underlying growth {growth:+d}% "
             f"a year, future weather = {weather_note} Festive uplift as seen in the two weeks before Diwali 2025. Explain the "
             "reasoning behind each region's seasonal shape (climate and festival timing, including Diwali moving from November 2026 to October "
             "in 2027 and 2028), what it means for production and inventory timing, and be explicit about which statements are well supported "
             f"and which are theoretical given only {N_MONTHS} months of history (no month has repeated yet).", "outlook")

elif page == "AI suggestions":
    st.title("AI suggestions")
    from demand import ai, plays
    st.caption(f"Each plan is written by Claude from a curated set of evidence tables (shown under the plan), in a fixed format so plans can be "
               f"compared week to week. Plans are saved, so they are still here when you come back. Runs through: {_ai_label()}.")
    lc_all = lifecycle(_mtime())

    def show_plan(key: str, label: str, build, button: str):
        """One suggestion block: saved plan if there is one, a button to (re)generate, the evidence underneath."""
        saved = ai.load_note(key)
        c1, c2 = st.columns([3, 1])
        c1.markdown(f"#### {label}" + (f"  \n<span class='card-note'>generated {saved[1]}</span>" if saved else ""), unsafe_allow_html=True)
        go_now = c2.button(("↻ Regenerate" if saved else button), key=f"go_{key}", type="secondary" if saved else "primary", width="stretch")
        if go_now:
            tables, goal = build()
            try:
                with st.status("Claude is building the plan (usually 40-90 seconds) …", expanded=False) as status:
                    text = ai.plan(tables, goal, key)
                    status.update(label="Plan ready", state="complete")
                st.rerun()                               # redraw from the saved note so the timestamp and buttons are current
            except Exception as e:
                st.error(ai.friendly_error(e))
        if saved:
            with st.container(border=True):
                st.markdown(saved[0])
            cc = st.columns([1, 1, 4])
            cc[0].download_button("Download (.md)", saved[0].encode("utf-8"), f"{key}.md", "text/markdown", key=f"dl_{key}")
            with st.expander("Evidence Claude was given"):
                for name, df in build()[0].items():
                    st.markdown(f"**{name}**")
                    table(df, height=min(300, 38 * (len(df) + 1) + 4))
        else:
            st.info("No plan yet. Click the button to have Claude write one.")

    t1, t2, t3, t4, t5, t6 = st.tabs(["This week's priorities", "Festive season plan", "Plan for a place", "Check a product", "Fabric purchase plan",
                                      "Outsourced stock plan"])
    with t1:
        show_plan("weekly_priorities", "What to act on this week", lambda: plays.weekly_priorities(D_ALL, lc_all, PRODUCTS), "✨ Write this week's priorities")
    with t2:
        show_plan("festive_plan", "Festive stock plan (Diwali 8 Nov 2026)", lambda: plays.festive_plan(D_ALL, lc_all, PRODUCTS), "✨ Write the festive plan")
    with t3:
        c = st.columns([1, 2, 2])
        lv = c[0].selectbox("Level", ["State", "Region", "District"], key="pl_level")
        by_units = lambda col, frame: [x for x in frame.groupby(col)["quantity"].sum().sort_values(ascending=False).index if x.upper() != "UNKNOWN"]
        if lv == "District":
            stp = c[1].selectbox("State", by_units("state", D_ALL), key="pl_state")
            plc = c[2].selectbox("District", by_units("district", D_ALL[D_ALL["state"] == stp]), key="pl_dist")
        else:
            plc = c[1].selectbox(lv, by_units(lv.lower(), D_ALL), key="pl_place")
        show_plan(f"place_{lv.lower()}_{plc}", f"Plan for {plc.title() if lv != 'District' else plc}",
                  lambda: plays.place_plan(D_ALL, lc_all, PRODUCTS, ml_predict_state(_mtime()), lv.lower(), plc), "✨ Write the plan for this place")
    with t4:
        top_skus = D_ALL.groupby("main_sku")["quantity"].sum().sort_values(ascending=False).head(600).index
        sku = st.selectbox("SKU (aliases merged)", top_skus, format_func=lambda k: f"{k} · {str(SKU_TITLE.get(k, ''))[:80]}", key="pc_sku")
        show_plan(f"product_{sku}", f"Verdict on {sku}", lambda: plays.product_check(D_ALL, lc_all, PRODUCTS, sku), "✨ Check this product")
    with t5:
        if cfg.FABRIC_PARQUET.exists():
            show_plan("fabric_plan", "Fabric to buy for the next 12 weeks", lambda: plays.fabric_plan(D_ALL, lc_all, PRODUCTS), "✨ Write the fabric purchase plan")
        else:
            st.info("Load the fabric sheet first (see the Data page).")
    with t6:
        if cfg.OUTSOURCE_PARQUET.exists():
            show_plan("outsource_plan", "Outsourced range: what to reorder, run down and clear",
                      lambda: plays.outsource_plan(D_ALL, lc_all, PRODUCTS), "✨ Write the outsourced stock plan")
        else:
            st.info("Load the outsource sheet first (see the Data page).")

    st.divider()
    key_points(INS.actions(D_ALL, lc_all, forecasts(_mtime(), FILT, "category", 12)), "Rule-based action list (no AI, always current)")

elif page == "AI analyst":
    st.title("Ask the analyst")
    from demand import ai
    st.caption(f"Ask in plain language. Claude queries your cleaned data (sales, products, lifecycle, weather, forecast, prediction) and shows "
               f"every query it ran. Runs through: {_ai_label()}.")
    if "analyst" not in st.session_state or st.session_state.get("analyst_mtime") != _mtime():
        with st.spinner("Preparing the analyst's database …"):
            st.session_state.analyst, st.session_state.analyst_mtime, st.session_state.chat = ai.Analyst(), _mtime(), []
    chat = st.session_state.chat

    view = [f"period {start} to {end}"] + ([f"categories {', '.join(f_cats)}"] if f_cats else []) + ([f"regions {', '.join(f_regions)}"] if f_regions else []) \
        + ([f"states {', '.join(f_states)}"] if f_states else []) + ([f"districts {', '.join(f_districts)}"] if f_districts else [])
    filtered = bool(f_cats or f_regions or f_states or f_districts or (start, end) != (lo, hi))
    use_view = st.toggle("Scope questions to my sidebar filters", value=filtered, disabled=not filtered,
                         help="When on, Claude is told which period / category / place you are looking at and answers within it.")

    def render(turn):
        text, followups = ai.split_followups(turn["text"])
        st.markdown(text)
        if turn.get("queries"):
            with st.expander(f"How this was worked out · {len(turn['queries'])} quer{'y' if len(turn['queries']) == 1 else 'ies'}"):
                for q in turn["queries"]:
                    st.code(q, language="sql")
                frame = ai.query_frame(turn["queries"][-1])
                if frame is not None and len(frame):
                    st.markdown("**Rows behind the last query**")
                    table(frame, hide_index=True, height=min(320, 38 * (len(frame) + 1) + 4))
        return followups

    if not chat:
        st.markdown("##### Start with one of these, or type your own question below")
        cols = st.columns(3)
        for i, (label, q) in enumerate(ai.STARTERS.items()):
            if cols[i % 3].button(label, key=f"starter_{i}", width="stretch"):
                st.session_state.pending_q = q
                st.rerun()

    followups = []
    for i, turn in enumerate(chat):
        with st.chat_message(turn["role"]):
            if turn["role"] == "user":
                st.markdown(turn["text"])
            else:
                followups = render(turn)

    typed = st.chat_input("Ask about products, places, months, weather, lifecycle, forecast …")
    question = typed or st.session_state.pop("pending_q", None)
    if question:
        chat.append({"role": "user", "text": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            queries = []
            with st.status("Thinking …", expanded=True) as status:
                def on_query(sql):
                    queries.append(sql)
                    status.update(label=f"Running query {len(queries)} …")
                    st.code(sql, language="sql")
                try:
                    asked = (f"[User's current view: {'; '.join(view)}]\n" if use_view and filtered else "") + question
                    answer = st.session_state.analyst.ask(asked, on_query)
                except Exception as e:
                    answer = "⚠️ " + ai.friendly_error(e)
                status.update(label=f"Answered · {len(queries)} quer{'y' if len(queries) == 1 else 'ies'}", state="complete", expanded=False)
            turn = {"role": "assistant", "text": answer, "queries": queries}
            chat.append(turn)
        st.rerun()                                    # redraw from history so follow-up buttons appear under the new answer

    if followups:
        st.markdown("<div class='card-note'>Suggested next questions</div>", unsafe_allow_html=True)
        for i, q in enumerate(followups):                         # one per row so the whole question is readable
            if st.button("↳ " + q, key=f"fu_{len(chat)}_{i}"):
                st.session_state.pending_q = q
                st.rerun()
    if chat:
        c = st.columns([1, 1, 5])
        transcript = "\n\n".join(("**You:** " if t["role"] == "user" else "**Analyst:** ") + ai.split_followups(t["text"])[0] for t in chat)
        c[0].download_button("Download chat", transcript.encode("utf-8"), "analyst_chat.md", "text/markdown")
        if c[1].button("New conversation"):
            st.session_state.pop("analyst")
            st.rerun()

elif page == "Fabric consumption":
    st.title("Fabric consumption")
    if not cfg.FABRIC_PARQUET.exists():
        st.warning("No fabric sheet loaded. Put `Fabric Consumption*.xlsx` in the project folder and run `python -m demand.ingest`.")
        st.stop()
    pf = fabric_map(_mtime(), _fab_mtime())
    if len(MKTS) > 1:
        _pick = st.pills("Marketplaces", MKTS, selection_mode="multi", default=MKTS, key="fab_mkts",
                         help="Every figure on this page is for the marketplaces picked here. Amazon.in comes from the order store; the others from "
                              "the marketplace reports (see the Data page). The sidebar filters apply to all of them.")
        MK = tuple(m for m in MKTS if m in (_pick or []))
        if not MK:
            st.info("Pick at least one marketplace.")
            st.stop()
    else:
        MK = (MP.AMAZON,)
    MP_F = MP_M[MP_M["date"].between(pd.Timestamp(start), pd.Timestamp(end))] if len(MP_M) else MP_M
    D_F = fabric_demand(D, MP_F, MK)                         # Amazon lines + the other marketplaces' lines, each tagged with its marketplace
    dm = FB.with_metres(D_F, pf)
    cov = FB.coverage(D_F, pf)
    known = dm.dropna(subset=["metres"])
    if known.empty:
        _nosku_u = int(dm.loc[dm["asin"].astype(str).str.startswith(MP.NOSKU_KEY), "quantity"].sum()) if len(dm) else 0
        if _nosku_u:
            st.info(f"{_nosku_u:,} units in this selection are items the report knows by item id only, and none of them has a size and pieces (or a base SKU) in "
                    f"`{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}` yet, so there are no metres. Fill that table in and run `python -m demand.ingest`, "
                    "or add another marketplace to the picker.")
        else:
            st.info("The products in this view consume no in-house fabric (outsourced, or not on the fabric sheet). Change the filters to see fabric consumption.")
        st.stop()
    total_m = known["metres"].sum()
    inferred_m = known.loc[known["fabric_source"].isin(FB.INFERRED), "metres"].sum()
    old_m = known.loc[known["fabric_source"] == FB.OLD_RULE, "metres"].sum()
    k = st.columns(5)
    k[0].metric("Fabric consumed", f"{total_m:,.0f} m", help="On " + ", ".join(MK) + ("" if len(MK) == 1 else
                ". The 'By marketplace' tab splits it; the sales pages of this tool stay Amazon.in."))
    k[1].metric("From the sheet", f"{total_m - inferred_m - old_m:,.0f} m",
                help=f"Plus {old_m:,.0f} m for products on the old SKU list: fabric code from the list, metres by the sheet's size rule. "
                     "Those metres are booked under their fabric code in every table below.")
    k[2].metric("By size rule (code unknown)", f"{inferred_m:,.0f} m")
    k[3].metric("Units with a fabric figure", f"{cov.loc['ALL', 'known_%']:.1f}%")
    k[4].metric("Fabric codes in use", f"{known.loc[~known['fabric_code'].isin([FB.UNKNOWN, '(none)']), 'fabric_code'].nunique()}")
    st.caption("Metres = units sold x the sheet's metres per unit (metres per piece x pieces per SKU). Products the sheet does not list get metres "
               "from its own size rule (curtain metres depend only on length; cushion, pillow and bolster covers on cover size) and are shown "
               "separately as **code unknown**; where the old fabric SKU list names their code, they count under that code. "
               "Outsourced products (see *Outsourced stock*) are bought in finished and consume no in-house fabric."
               + (" Lines from Flipkart, Myntra, the website, Ajio and Blinkit are tied to the Amazon listing of the same product through the Master SKU "
                  "sheet, so a product consumes the same metres whichever marketplace sold it." if len(MKTS) > 1 else ""))
    key_points(INS.fabric(dm, fabric_requirement(_mtime(), _fab_mtime(), FILT, 12, MK), cov))

    FAB_TABS = ["By fabric code"] + (["By marketplace"] if len(MKTS) > 1 else []) + ["By type & family", "Over time", "Requirement (next 12 weeks)",
                                                                                     "Long range (ML)", "By place", "Coverage & sheet", "SKUs without fabric data", "By month"]
    _tab = st.query_params.get("tab", "")                        # ?page=Fabric consumption&tab=SKUs without fabric data opens that tab
    tabs = st.tabs(FAB_TABS, default=_tab if _tab in FAB_TABS else None)
    T = dict(zip(FAB_TABS, tabs))
    with T["By fabric code"]:
        bf = FB.by_fabric(dm)
        if bf.empty:
            st.info(f"No fabric code in this selection: all {total_m:,.0f} m are size-rule estimates (fabric code unknown). "
                    + ("Blinkit items are known by item id only; give an item a `base_sku` in the item table to book its metres under a fabric code. " if "Blinkit" in MK else "")
                    + "The *By marketplace* and *By month* tabs show these metres.")
        else:
            c1, c2 = st.columns([2, 3])
            with c1:
                st.subheader("Top 15 fabric codes, metres")
                show(hbar(bf["metres"].head(15)))
            with c2:
                st.subheader("All fabric codes")
                table(bf.reset_index(), hide_index=True, height=520, column_config={
                    "metres": st.column_config.NumberColumn("metres", format="localized"), "growth_4w_%": st.column_config.NumberColumn("4 wk growth %", format="%+.1f")})
            st.subheader("Look up a fabric code")
            code = st.selectbox("Fabric code", bf.index.tolist(), key="fab_code")
            x = known[known["fabric_code"] == code]
            c1, c2 = st.columns([3, 2])
            with c1:
                w = A.weekly_matrix(x.assign(quantity=x["metres"], k="m"), "k").T.reindex(A.complete_weeks(D), fill_value=0)
                show(lines(w.rename(columns={"m": "metres / week"}), {"metres / week": P["series"][0]}, 260, ytitle="Metres / week"))
            with c2:
                prods = x.groupby(["main_sku"]).agg(units=("quantity", "sum"), metres=("metres", "sum")).sort_values("metres", ascending=False).round(0)
                prods["title"] = prods.index.map(SKU_TITLE).astype(str).str[:60]
                table(prods.reset_index(), hide_index=True, height=260)
            st.caption(f"{code}: {x['fabric_type'].iloc[0]} · {x['fabric_family'].iloc[0]} · colours: {', '.join(sorted(x['colour'].dropna().unique()))} · "
                       f"{x['asin'].nunique()} products" + (f" · by marketplace: " + ", ".join(f"{m} {v:,.0f} m" for m, v in x.groupby("marketplace")["metres"].sum()
                                                                                                 .sort_values(ascending=False).items()) if len(MK) > 1 else ""))
    if "By marketplace" in T:
        with T["By marketplace"]:
            # every marketplace picked gets a row, including one whose lines have no fabric figure yet (Blinkit until its items are mapped)
            bm = known.groupby("marketplace").agg(metres=("metres", "sum"), units_with_figure=("quantity", "sum"), products=("asin", "nunique"),
                                                  fabric_codes=("fabric_code", lambda s_: s_[~s_.isin([FB.UNKNOWN, "(none)"])].nunique()))
            bm = bm.reindex([m for m in MK if m in set(dm["marketplace"])]).fillna(0)
            bm["units_sold"] = dm.groupby("marketplace")["quantity"].sum().reindex(bm.index).fillna(0).astype(int)
            bm["covered_%"] = (bm["units_with_figure"] / bm["units_sold"].replace(0, np.nan) * 100).round(1)
            bm["share_of_metres_%"] = (bm["metres"] / bm["metres"].sum() * 100).round(1)
            bm["metres_per_unit"] = (bm["metres"] / bm["units_with_figure"].replace(0, np.nan)).round(2)
            c1, c2 = st.columns([2, 3])
            with c1:
                st.subheader("Metres by marketplace")
                show(hbar(bm["metres"].sort_values(), height=max(200, 34 * len(bm) + 60)))
            with c2:
                st.subheader("Units, coverage and codes")
                table(bm.round(0).reset_index(), hide_index=True, height=max(200, 36 * (len(bm) + 1) + 4), column_config={
                    "marketplace": st.column_config.TextColumn("Marketplace", pinned=True), "metres": st.column_config.NumberColumn("Metres", format="localized"),
                    "units_with_figure": st.column_config.NumberColumn("Units with a fabric figure", format="localized"),
                    "units_sold": st.column_config.NumberColumn("Units sold", format="localized"), "covered_%": st.column_config.NumberColumn("Covered %", format="%.1f"),
                    "share_of_metres_%": st.column_config.NumberColumn("Share of metres %", format="%.1f"), "fabric_codes": st.column_config.NumberColumn("Fabric codes"),
                    "metres_per_unit": st.column_config.NumberColumn("m / unit", format="%.2f")})
                st.caption("Covered % = units that reached a fabric figure (sheet, old list, size rule or item rule). The rest are outsourced, not on either fabric "
                           "list, or (Blinkit) items whose size the item table does not give yet.")
                st.download_button("Download this table (CSV)", bm.round(2).to_csv().encode(), "fabric_by_marketplace.csv", "text/csv", key="fab_mkt_dl_sum")
            _tag = f"{start}_to_{end}"
            st.subheader("Download each marketplace's fabric consumption by SKU")
            _first = lambda s_: s_.dropna().iloc[0] if s_.notna().any() else None
            sk = dm.groupby(["marketplace", "main_sku"]).agg(units=("quantity", "sum"), metres=("metres", "sum"), category=("category", "first"),
                                                              fabric_code=("fabric_code", _first), fabric_type=("fabric_type", _first), fabric_family=("fabric_family", _first),
                                                              colour=("colour", _first), size=("size", _first), metres_per_unit=("metres_per_unit", _first),
                                                              fabric_source=("fabric_source", "first"), asin=("asin", "first")).reset_index()
            sk["metres"] = sk["metres"].round(1)
            sk["title"] = sk["asin"].map(TITLES).astype(str).str[:80]
            sk = sk.sort_values(["marketplace", "metres", "units"], ascending=[True, False, False])
            _b = st.columns(len(MK) + 1)
            for _i, _m in enumerate(MK):
                _part = sk[sk["marketplace"] == _m]
                _b[_i].download_button(f"{_m} CSV", _part.to_csv(index=False).encode(), f"fabric_by_sku_{_m.lower()}_{_tag}.csv", "text/csv",
                                       key=f"fab_mkt_dl_{_m}", width="stretch", help=f"{len(_part):,} SKUs, {_part['units'].sum():,.0f} units, {_part['metres'].sum():,.0f} m")
            _b[-1].download_button("All, one file", sk.to_csv(index=False).encode(), f"fabric_by_sku_all_marketplaces_{_tag}.csv", "text/csv",
                                   key="fab_mkt_dl_all", width="stretch", help="Every marketplace in one CSV, with a marketplace column")
            st.caption("One row per SKU and marketplace for the sidebar period and filters: units sold, metres, fabric code, type, family, colour, size, metres per "
                       "unit and where the figure came from (`fabric_source`). SKUs without a fabric figure are included with their units and `not in sheet`, so "
                       "each file is the whole marketplace, not only the covered part.")
            _nosku = dm[dm["asin"].str.startswith(MP.NOSKU_KEY, na=False)]
            if len(_nosku):
                _it = MP.items_table()
                _u = _nosku.groupby("asin").agg(units=("quantity", "sum"), metres=("metres", "sum"), fabric_source=("fabric_source", "first"),
                                                 metres_per_unit=("metres_per_unit", "first"))
                _it = _it.merge(_u, left_on="asin", right_index=True, how="inner").sort_values("units", ascending=False)
                _it["metres"] = _it["metres"].round(0)
                _done = _it[_it["metres_per_unit"].notna()]
                with st.expander(f"Items sold without a SKU on the report · {len(_it)} items, {_it['units'].sum():,} units · {_done['metres'].sum():,.0f} m from "
                                 f"{len(_done)} items with a size rule, {len(_it) - len(_done)} items still without metres", expanded=False):
                    table(_it[["marketplace", "item_id", "upc", "product_name", "category", "fabric_product", "size", "pieces", "metres_per_unit", "units", "metres", "status", "basis", "base_sku"]],
                          hide_index=True, height=min(560, 36 * (len(_it) + 1) + 4), column_config={
                              "item_id": st.column_config.TextColumn("Item id"), "upc": st.column_config.TextColumn("UPC"),
                              "product_name": st.column_config.TextColumn("Item as named on the report", width="large"),
                              "fabric_product": st.column_config.TextColumn("Sheet product"), "metres_per_unit": st.column_config.NumberColumn("m / unit", format="%.2f"),
                              "units": st.column_config.NumberColumn("Units", format="localized"), "metres": st.column_config.NumberColumn("Metres", format="localized"),
                              "basis": st.column_config.TextColumn("Basis", width="large"), "base_sku": st.column_config.TextColumn("Base SKU (optional)")})
                    st.download_button("Download the item table (CSV)", _it.drop(columns=["asin"]).to_csv(index=False).encode(), "marketplace_items.csv", "text/csv", key="fab_mkt_dl_nosku")
                    st.markdown("These lines name the item but carry no SKU the Master or fabric sheet knows, so they are read through the item table "
                                f"`{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}` instead. The tool pre-fills a size and pieces only where the item name "
                                "states them unambiguously; a name that gives two lengths (e.g. *7 Ft* and a code ending *4.5FT*) is left blank. Metres = the fabric sheet's "
                                "metres per piece for that product and size × pieces, shown as **item: size rule** with the fabric code unknown. *Size not on the fabric "
                                "sheet* means the sheet has no rule for that size. To fix any row, write the size the sheet uses (e.g. `7 Feet`, `78 x 72 Inch`) and the "
                                "pieces, or better a `base_sku`, which ties the item to that SKU's exact fabric code and metres; then run `python -m demand.ingest`.")
            _kc = known[~known["fabric_code"].isin([FB.UNKNOWN, "(none)"])]
            st.subheader("Top 20 fabric codes by marketplace, metres")
            pc = _kc.pivot_table(index="fabric_code", columns="marketplace", values="metres", aggfunc="sum", fill_value=0)
            pc = pc.reindex(columns=[m for m in MK if m in pc.columns])
            pc = pc.loc[pc.sum(axis=1).sort_values(ascending=False).index[:20]]
            show(heat(pc.round(0), diverging_mid=None, height=max(360, 24 * len(pc) + 80)))
            c1, c2 = st.columns(2)
            with c1:
                st.subheader("Fabric type mix by marketplace (% of metres)")
                pt = known.pivot_table(index="marketplace", columns="fabric_type", values="metres", aggfunc="sum", fill_value=0)
                pt = pt.reindex([m for m in MK if m in pt.index])
                show(heat((pt.div(pt.sum(axis=1), axis=0) * 100).round(0), diverging_mid=None, height=max(220, 40 * len(pt) + 80)))
            with c2:
                st.subheader("Category mix by marketplace (% of metres)")
                pcat = known.pivot_table(index="category", columns="marketplace", values="metres", aggfunc="sum", fill_value=0)
                pcat = pcat.reindex(columns=[m for m in MK if m in pcat.columns])
                pcat = (pcat.div(pcat.sum(axis=0), axis=1) * 100).round(0)
                show(heat(pcat.loc[pcat.max(axis=1).sort_values(ascending=False).index], diverging_mid=None, height=max(220, 26 * len(pcat) + 80)))
            st.subheader("Metres by month and marketplace")
            pm = known.pivot_table(index="month", columns="marketplace", values="metres", aggfunc="sum", fill_value=0).round(0)
            pm = pm.reindex(columns=[m for m in MK if m in pm.columns])
            pm.insert(0, "total_metres", pm.sum(axis=1))
            table(pm.reset_index(), hide_index=True, height=min(520, 36 * (len(pm) + 1) + 4),
                  column_config={c_: st.column_config.NumberColumn(c_, format="localized") for c_ in pm.columns})
            _span = dm.groupby("marketplace")["date"].agg(["min", "max"])
            st.caption("Reports cover: " + "; ".join(f"{m_} {_span.at[m_, 'min']:%b %Y} – {_span.at[m_, 'max']:%b %Y}" for m_ in MK if m_ in _span.index)
                       + ". A month before a marketplace's first report shows 0 for it, which means no report, not no sales.")
            st.subheader("Every fabric code by marketplace")
            pall = _kc.pivot_table(index="fabric_code", columns="marketplace", values="metres", aggfunc="sum", fill_value=0).round(0)
            pall = pall.reindex(columns=[m for m in MK if m in pall.columns])
            pall.insert(0, "total_metres", pall.sum(axis=1))
            _first = _kc.drop_duplicates("fabric_code").set_index("fabric_code")
            pall.insert(0, "fabric_family", _first["fabric_family"].reindex(pall.index))
            pall.insert(0, "fabric_type", _first["fabric_type"].reindex(pall.index))
            pall = pall.sort_values("total_metres", ascending=False)
            table(pall.reset_index(), hide_index=True, height=min(600, 35 * (len(pall) + 1) + 4), column_config={
                "fabric_code": st.column_config.TextColumn("Fabric code", pinned=True), "total_metres": st.column_config.NumberColumn("Total metres", format="localized")}
                | {m: st.column_config.NumberColumn(m, format="localized") for m in MK})
            st.download_button("Download fabric code x marketplace (CSV)", pall.to_csv().encode(), "fabric_codes_by_marketplace.csv", "text/csv", key="fab_mkt_dl")
            st.subheader("How each marketplace's SKUs were matched")
            _mp_scope = MP_ALL[MP_ALL["marketplace"].isin(MK) & MP_ALL["date"].between(pd.Timestamp(start), pd.Timestamp(end))]
            if len(_mp_scope):
                ms_ = MP.mapping_summary(_mp_scope, pf).reset_index()
                table(ms_, hide_index=True, height=36 * (len(ms_) + 1) + 4, column_config={
                    "marketplace": st.column_config.TextColumn("Marketplace", pinned=True), "lines": st.column_config.NumberColumn("Lines", format="localized"),
                    "units": st.column_config.NumberColumn("Units", format="localized"), "products": st.column_config.NumberColumn("Products"),
                    "units_master_sheet": st.column_config.NumberColumn("Units: SKU in Master sheet", format="localized"),
                    "units_item_id": st.column_config.NumberColumn("Units: SKU via item id", format="localized",
                                                                   help="Blinkit Sales Summary lines: the SKU Blinkit's own order data gives the same item id"),
                    "units_not_in_master": st.column_config.NumberColumn("Units: SKU not in Master", format="localized"),
                    "units_no_sku": st.column_config.NumberColumn("Units: no SKU on report", format="localized"),
                    "units_amazon_listing": st.column_config.NumberColumn("Units tied to an Amazon listing", format="localized"),
                    "units_with_fabric_figure": st.column_config.NumberColumn("Units with a fabric figure", format="localized"),
                    "fabric_figure_%": st.column_config.NumberColumn("Fabric figure %", format="%.1f")})
                st.download_button("Download the matching summary (CSV)", ms_.to_csv(index=False).encode(), "marketplace_sku_matching.csv", "text/csv", key="fab_mkt_dl_match")
                _items = MP.info().get("items_without_sku")
                st.caption("A seller SKU is read through the Master SKU sheet to its base SKU, then tied to the Amazon listing that sells the same product "
                           "(seller SKU, base SKU or any alias of the base), so it gets the fabric facts that listing already has; products never sold on Amazon "
                           "go through the fabric sheet by SKU and the size rule on their own. **Not in Master** = the seller SKU is used as it is. "
                           "**No SKU on report** = Blinkit, which works by item id and UPC: those items are read through the item table "
                           f"`{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}` (see the item section above)"
                           + (f"; {_items[1]} of {_items[0]} items are tied to a base SKU." if _items else "."))
    with T["By type & family"]:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Metres by fabric type")
            show(hbar(FB.by_fabric(dm, "fabric_type")["metres"]))
        with c2:
            st.subheader("Metres by fabric family")
            show(hbar(FB.by_fabric(dm, "fabric_family")["metres"]))
        st.subheader("Metres by product type")
        table(FB.by_fabric(dm, "product_type").reset_index(), hide_index=True, height=380,
              column_config={"growth_4w_%": st.column_config.NumberColumn("4 wk growth %", format="%+.1f")})
    with T["Over time"]:
        dim = st.segmented_control("Series", ["fabric_type", "fabric_family", "fabric_code"], default="fabric_type", format_func=pretty, key="fab_dim")
        mm = FB.monthly(dm, dim, top=None)                       # every row of the series, not only the largest
        _known_k = known if dim != "fabric_code" else known[~known["fabric_code"].isin([FB.UNKNOWN, "(none)"])]
        wkm = A.weekly_matrix(_known_k.assign(quantity=_known_k["metres"]), dim).T
        months = [pd.Period(c).strftime("%b %y") for c in mm.columns]
        mm.columns = months
        if dim != "fabric_code":
            top = wkm.sum().sort_values(ascending=False).index[:8]
            show(lines(wkm[top], {c: P["series"][i % 8] for i, c in enumerate(top)}, 380, ytitle="Metres / week"))
            st.subheader("Metres by month")
            mm.insert(0, "total_metres", mm.sum(axis=1))
            table(mm.reset_index(), hide_index=True, column_config={c: st.column_config.NumberColumn(c, format="localized") for c in months}
                  | {"total_metres": st.column_config.NumberColumn("Total metres", format="localized")})
        else:
            # every fabric code on the sheet, with its details, including codes nothing in this view consumed
            sheet = FB.load_fabric()
            first = lambda s: s.dropna().mode().iat[0] if s.notna().any() else None
            info = sheet.groupby("fabric_code").agg(fabric_type=("fabric_type", first), fabric_family=("fabric_family", first),
                                                    colours=("colour", lambda s: ", ".join(sorted(s.dropna().unique()))), skus_on_sheet=("sku", "size"))
            allc = info.join(bf[["units", "products"]]).join(mm, how="left")
            allc[["units", "products"] + months] = allc[["units", "products"] + months].fillna(0)
            allc.insert(4, "total_metres", allc[months].sum(axis=1))
            f = st.columns([2, 2, 2, 2, 2])
            p_type = f[0].multiselect("Fabric type", sorted(allc["fabric_type"].dropna().unique()), placeholder="All types", key="fot_type")
            p_fam = f[1].multiselect("Fabric family", sorted(allc["fabric_family"].dropna().unique()), placeholder="All families", key="fot_fam")
            find = f[2].text_input("Search code or colour", placeholder="e.g. FAB-0030 or Beige", key="fot_find").strip().upper()
            order = f[3].selectbox("Order by", ["Total metres (high to low)", "Fabric code (A to Z)", f"Latest month ({months[-1]})", "Fabric type, then metres"], key="fot_order")
            f[4].markdown("<div style='height:1.9rem'></div>", unsafe_allow_html=True)      # line the toggle up with the inputs beside it
            used_only = f[4].toggle("Consumed only", value=False, key="fot_used", help="Hide fabric codes with no consumption in this view.")
            view = allc
            if p_type:
                view = view[view["fabric_type"].isin(p_type)]
            if p_fam:
                view = view[view["fabric_family"].isin(p_fam)]
            if find:
                view = view[view.index.str.upper().str.contains(find, regex=False) | view["colours"].str.upper().str.contains(find, regex=False)]
            if used_only:
                view = view[view["total_metres"] > 0]
            view = (view.sort_index() if order.startswith("Fabric code") else view.sort_values(months[-1], ascending=False) if order.startswith("Latest")
                    else view.sort_values(["fabric_type", "total_metres"], ascending=[True, False]) if order.startswith("Fabric type")
                    else view.sort_values("total_metres", ascending=False))
            top = [c for c in view.index if c in wkm.columns and view.at[c, "total_metres"] > 0][:8] if not order.startswith("Total") else \
                  [c for c in view.index if c in wkm.columns][:8]
            if top:
                with card("Metres per week", f"the first {len(top)} fabric codes of the table below (a chart of all {len(view)} would be unreadable)"):
                    show(lines(wkm[top], {c: P["series"][i % 8] for i, c in enumerate(top)}, 360, ytitle="Metres / week"))
            st.subheader(f"Metres by month, all fabric codes ({len(view)} of {len(allc)})")
            st.markdown(f"<div class='card-note'>{view['total_metres'].sum():,.0f} m in this view · {int((view['total_metres'] > 0).sum())} codes consumed · "
                        f"{int((view['total_metres'] == 0).sum())} on the sheet with no consumption here</div>", unsafe_allow_html=True)
            table(view.reset_index(), hide_index=True, height=min(720, 35 * (len(view) + 1) + 4), column_config={
                "fabric_code": st.column_config.TextColumn("Fabric code", pinned=True), "colours": st.column_config.TextColumn("Colours", width="medium"),
                "skus_on_sheet": st.column_config.NumberColumn("SKUs on sheet"), "units": st.column_config.NumberColumn("Units sold", format="localized"),
                "products": st.column_config.NumberColumn("Products sold"), "total_metres": st.column_config.NumberColumn("Total metres", format="localized")}
                | {c: st.column_config.NumberColumn(c, format="localized") for c in months})
            st.download_button("Download this table (CSV)", view.round(0).to_csv().encode(), "fabric_codes_metres_by_month.csv", "text/csv")
            st.caption("One row per fabric code on the fabric sheet, with its type, family, colours and metres consumed each month. The sidebar filters "
                       "(period, category, place, sourcing) change the metres; the filters above choose which codes are listed.")
    with T["Requirement (next 12 weeks)"]:
        horizon = st.slider("Weeks ahead", 4, 16, 12, key="fab_h")
        req = fabric_requirement(_mtime(), _fab_mtime(), FILT, horizon, MK)
        _skip = req.attrs.get("not_forecast", [])
        if req.empty:
            st.info("Need at least 16 complete weeks of history to forecast" + (f" (too little for: {', '.join(_skip)})." if _skip else "."))
        else:
            coded = req[req.index != FB.UNKNOWN]
            c = st.columns(3)
            c[0].metric(f"Baseline, next {horizon} wks (coded)", f"{coded['baseline_m'].sum():,.0f} m")
            c[1].metric("Festive scenario (coded)", f"{coded['festive_m'].sum():,.0f} m")
            c[2].metric("Code unknown (new ranges)", f"{req.loc[FB.UNKNOWN, 'festive_m'] if FB.UNKNOWN in req.index else 0:,.0f} m",
                        help="Products whose metres come from the size rule because they are not in the fabric sheet yet.")
            st.subheader("Metres needed per fabric code")
            table(req.reset_index().rename(columns={"key": "fabric_code"}), hide_index=True, height=480,
                  column_config={"baseline_m": st.column_config.NumberColumn("baseline m", format="localized"),
                                 "festive_m": st.column_config.NumberColumn("festive m", format="localized"),
                                 f"last_{horizon}w_actual_m": st.column_config.NumberColumn(f"last {horizon} wk actual m", format="localized")}
                  | {c_: st.column_config.NumberColumn(c_.replace("festive_m_", "festive m, "), format="localized") for c_ in req.columns if c_.startswith("festive_m_")})
            st.download_button("Download requirement (CSV)", req.to_csv().encode(), "fabric_requirement.csv", "text/csv")
            st.caption(f"Product-level weekly forecast (baseline and the Diwali-aligned festive scenario) x metres per unit. With {cfg.PRODUCTION_WEEKS} weeks "
                       "of production, fabric for the festive weeks must already be in hand; treat the festive column as the upside case."
                       + (" Each marketplace is forecast on its own history and the metres are added up (a *festive m* column per marketplace); "
                          "pooled, a marketplace whose reports start later would read as sudden growth." if len(req.attrs.get("marketplaces", [])) > 1 else "")
                       + (f" Not forecast, too little history (under 16 complete weeks): {', '.join(_skip)}; their demand comes on top of these figures."
                          if _skip else ""))
    with T["Long range (ML)"]:
        st.subheader("Metres per month by fabric code, next 12 months (ML prediction)")
        pred = ml_predict(_mtime(), "2027-12-31", "revert", 0.0)
        lr = FB.monthly_requirement(pred, D, pf)
        lr.columns = ["fabric type"] + [pd.Period(c).strftime("%b %y") for c in lr.columns[1:]]
        table(lr.head(25))
        st.caption("Category-level ML prediction (climate normals + festival calendar, 0% growth) split across products by their last-12-week share, "
                   "then x metres per unit. The product mix inside each category is held at today's; the month-to-month shape comes from the model."
               + (" Amazon.in only: the prediction model is trained on the Amazon order history." if len(MKTS) > 1 else ""))
    with T["By place"]:
        lvl = st.segmented_control("Level", ["region", "state", "district"], default="region", format_func=pretty, key="fab_place")
        g = known[known[lvl].str.upper() != "UNKNOWN"].groupby(lvl)["metres"].sum().sort_values(ascending=False)
        _no_place = [m for m in MK if m in ("Flipkart", "Ajio")] + (["Blinkit"] if "Blinkit" in MK and lvl == "district" else [])
        if _no_place:
            st.caption("No address in the report, so left out of this tab: " + ", ".join(_no_place)
                       + ". Flipkart's and Ajio's exports carry no delivery address; Blinkit gives the city and state only.")
        if g.empty:
            st.info("No sales with a known place in this selection. Pick a marketplace whose report carries an address (Amazon, Myntra, the website, or Blinkit by state).")
        else:
            c1, c2 = st.columns([1, 1])
            with c1:
                st.subheader(f"Metres by {lvl}")
                show(hbar(g.head(15)))
            with c2:
                st.subheader(f"Fabric type mix by {lvl} (metres)")
                piv = known[known[lvl].isin(g.head(10).index)].pivot_table(index=lvl, columns="fabric_type", values="metres", aggfunc="sum", fill_value=0)
                show(heat((piv.div(piv.sum(axis=1), axis=0) * 100).round(0).loc[g.head(10).index.intersection(piv.index)], diverging_mid=None, height=330))
    with T["Coverage & sheet"]:
        st.subheader("Units with a fabric figure, by category")
        table(cov.reset_index())
        miss = pf[pf["fabric_source"].isin(["not in sheet", "inferred: size rule", FB.ITEM_RULE, FB.OLD_RULE, FB.OLD_NOSIZE])].copy()
        _units_all = D_ALL.groupby("asin")["quantity"].sum()
        if len(MP_D):
            _units_all = _units_all.add(MP_D[MP_D["marketplace"].isin(MK)].groupby("asin")["quantity"].sum(), fill_value=0)
        miss["units_year"] = miss["asin"].map(_units_all).fillna(0)
        miss = miss[miss["units_year"] > 0].sort_values("units_year", ascending=False)
        st.subheader(f"Products not in the sheet ({len(miss):,}) - add these to the sheet to sharpen the numbers")
        table(miss[["main_sku", "asin", "category", "fabric_source", "size", "pieces", "metres_per_unit", "units_year", "title"]].head(300), hide_index=True, height=380,
              column_config={"title": st.column_config.TextColumn(width="large")})
        st.download_button("Download the full list (CSV)", miss.to_csv(index=False).encode(), "products_missing_from_fabric_sheet.csv", "text/csv")
        _fab_all = FB.load_fabric()
        _fab_old = int((_fab_all["row_source"] == "old list").sum())
        st.caption(f"Sheet loaded: {cfg.FABRIC_PARQUET.stat().st_mtime and pd.Timestamp(cfg.FABRIC_PARQUET.stat().st_mtime, unit='s'):%d %b %Y %H:%M} · "
                   f"{len(_fab_all) - _fab_old:,} SKUs on the sheet · {_fab_old:,} more from the old fabric SKU list (code only, metres by size rule) · "
                   f"{_fab_all['fabric_code'].nunique()} fabric codes. Update a workbook and run `python -m demand.ingest` to refresh.")
    with T["SKUs without fabric data"]:
        ms = missing_skus(_mtime())
        if f_cats:
            ms = ms[ms["category"].isin(f_cats)]
        k = st.columns(4)
        k[0].metric("SKUs without fabric data", f"{len(ms):,}", help="Every SKU name; a listing sold under two SKUs counts twice."
                    + (" Units count sales on every marketplace loaded." if len(MKTS) > 1 else ""))
        k[1].metric("Listings (ASINs)", f"{ms['asin'].nunique():,}")
        k[2].metric("Units sold in the year", f"{ms['units_year'].sum():,.0f}",
                    help=f"{ms['units_year'].sum() / max(D_ALL['quantity'].sum() + (MP_D['quantity'].sum() if len(MP_D) else 0), 1) * 100:.1f}% of all units")
        k[3].metric("Selling in the last 8 weeks", f"{int((ms['units_8w'] > 0).sum()):,}")
        c1, c2, c3 = st.columns([5, 6, 6])
        with c1:
            with card("By category", "SKUs and units in the year"):
                bc = ms.groupby("category").agg(skus=("sku", "size"), units_year=("units_year", "sum")).sort_values("units_year", ascending=False)
                table(bc.reset_index(), hide_index=True, height=248, column_config={"skus": st.column_config.NumberColumn("SKUs"),
                                                                                    "units_year": st.column_config.NumberColumn("Units", format="localized")})
        with c2:
            with card("By priority", "1 = 100+ units in the last 8 weeks, 2 = 20-99, 3 = 1-19"):
                bp = ms.groupby(["priority", "fabric_data"]).size().unstack(fill_value=0).reindex(FB.PRIORITY, fill_value=0)
                bp = bp.rename(columns={"Estimated (no fabric code)": "Estimated"})
                bp["SKUs"] = bp.sum(axis=1)
                bp["Units (8 wk)"] = ms.groupby("priority")["units_8w"].sum().reindex(FB.PRIORITY, fill_value=0)
                table(bp.reset_index(), hide_index=True, height=248)
        with c3:
            with card("Largest ranges", "units in the year, top 8 design ranges"):
                br = ms.groupby("sku_range")["units_year"].sum().sort_values(ascending=False).head(8)
                show(hbar(br, height=236))
        f = st.columns([2, 2, 2, 3])
        pick_cat = f[0].multiselect("Category", bc.index.tolist(), placeholder="All categories", key="ms_cat")
        pick_pri = f[1].multiselect("Priority", FB.PRIORITY, placeholder="All priorities", key="ms_pri")
        pick_kind = f[2].multiselect("Fabric data", sorted(ms["fabric_data"].unique()), placeholder="Estimated and none", key="ms_kind")
        find = f[3].text_input("Search SKU, range or ASIN", placeholder="e.g. HM162-173 or B0GG8RZDJ6", key="ms_find").strip().upper()
        view = ms
        if pick_cat:
            view = view[view["category"].isin(pick_cat)]
        if pick_pri:
            view = view[view["priority"].isin(pick_pri)]
        if pick_kind:
            view = view[view["fabric_data"].isin(pick_kind)]
        if find:
            view = view[view["sku"].str.upper().str.contains(find, regex=False) | view["asin"].str.upper().str.contains(find, regex=False)]
        st.markdown(f"<div class='card-note'>Showing {len(view):,} of {len(ms):,} SKUs · {view['units_year'].sum():,.0f} units in the year · "
                    f"{view['units_8w'].sum():,.0f} in the last 8 weeks</div>", unsafe_allow_html=True)
        table(view[["sku", "category", "fabric_data", "priority", "units_year", "units_8w", "estimated_size", "estimated_metres_per_unit", "asin", "title"]],
              hide_index=True, height=520, row_height=28, column_config={
                  "sku": st.column_config.TextColumn("SKU", pinned=True), "fabric_data": st.column_config.TextColumn("Fabric data"),
                  "units_year": st.column_config.NumberColumn("Units (year)", format="localized"), "units_8w": st.column_config.NumberColumn("Units (8 wk)", format="localized"),
                  "estimated_size": st.column_config.TextColumn("Est. size"), "estimated_metres_per_unit": st.column_config.NumberColumn("Est. m / unit", format="%.2f"),
                  "asin": st.column_config.TextColumn("ASIN"), "title": st.column_config.TextColumn("Title", width="large")})
        b = st.columns([2, 2, 6])
        b[0].download_button("Download this view (CSV)", view.to_csv(index=False).encode(), "skus_without_fabric_data.csv", "text/csv", width="stretch")
        b[1].download_button("Download SKU names (TXT)", "\n".join(view["sku"]).encode(), "skus_without_fabric_data.txt", "text/plain", width="stretch")
        st.caption("**Estimated** = the tool works out metres from the sheet's size rule (curtain length, cover size) but has no fabric code. "
                   "**No data** = no fabric figure at all. Outsourced products are left out: they are bought in finished and need no fabric data. "
                   "Add these SKUs to the fabric sheet and run `python -m demand.ingest`; they then drop off this list.")
    with T["By month"]:
        _fm = st.selectbox("Month", [ALL_MONTHS] + MONTHS[::-1], index=1 if MONTHS else 0, format_func=month_name, key="fab_month")
        st.caption("Pick a month to see exactly what was consumed in it; *All months* lists every month side by side. "
                   "The **Monthly reports** page has the same month picker for every other dataset and one Excel workbook per month.")
        fabric_month_block(_fm, key="fab", mkts=MK)
    ai_brief({"12-week fabric requirement": fabric_requirement(_mtime(), _fab_mtime(), FILT, 12, MK).head(25), "top fabric codes": FB.by_fabric(dm).head(20),
              "metres by fabric type": FB.by_fabric(dm, "fabric_type"), "coverage": cov}
             | ({"metres by marketplace": known.groupby("marketplace")["metres"].sum().round(0).to_frame()} if len(MK) > 1 else {}),
             "Explain the fabric consumption picture: which fabrics matter most, what is rising or falling, what to buy for the next 12 weeks, "
             "and how much of the picture is missing because products are not in the sheet.", "fabric")

elif page == "Outsourced stock":
    st.title("Outsourced stock")
    if not cfg.OUTSOURCE_PARQUET.exists():
        st.warning("No outsource sheet loaded. Put `Outsource*.xlsx` in the project folder and run `python -m demand.ingest`.")
        st.stop()
    om, ps = sourcing_tables(_mtime())
    sc = stock_cover(_mtime())
    if f_cats:
        sc = sc[sc["category"].isin(f_cats)]
    if sc.empty:
        st.warning("No outsourced SKUs in the selected categories.")
        st.stop()
    snap = pd.Timestamp(sc["snapshot"].iloc[0])
    share = SRC.sourcing_summary(D, ps)
    STATUS_COLOR = dict(zip(SRC.STATUS_ORDER, [P["series"][7], P["series"][1], P["series"][3], P["series"][2], P["series"][0], P["series"][6], OTHER]))
    at_risk = sc[sc["status"].isin(["Out of stock", "Critical", "Reorder now"])]
    slow = sc[sc["status"].isin(["Overstock", "Idle stock"])]

    k = st.columns(6)
    k[0].metric("SKUs on the sheet", f"{len(sc):,}")
    k[1].metric("Ready stock", f"{sc['ready'].sum():,.0f}")
    k[2].metric("Virtual quantity", f"{sc['virtual'].sum():,.0f}")
    k[3].metric("SKUs at risk", f"{len(at_risk):,}", help="Selling SKUs that are out of stock, under 2 weeks of cover, or run out within the lead time + 2 weeks.")
    k[4].metric("Demand, 12 wks", f"{sc['fc_12w_festive'].sum():,.0f}", help=f"Festive scenario; baseline {sc['fc_12w_baseline'].sum():,.0f} units.")
    k[5].metric("Units to reorder", f"{sc['reorder_festive'].sum():,.0f}", help=f"Festive scenario; baseline {sc['reorder_baseline'].sum():,.0f} units.")
    st.caption(f"Stock snapshot of **{snap:%d %b %Y}** against demand. **Ready** = finished stock in hand; **virtual** = quantity kept available to sell "
               f"(it can exceed ready when the maker holds or can supply more); cover is measured on the larger of the two. Sales data ends "
               f"{D_ALL['date'].max():%d %b %Y}, so demand from the snapshot on is the product-level forecast. Stock already at Amazon fulfilment "
               f"centres is not on the sheet. Lead time assumed: {cfg.OUTSOURCE_LEAD_WEEKS} weeks; reorder covers lead time + {cfg.OUTSOURCE_REVIEW_WEEKS} weeks. "
               + ("Category filter applied. " if f_cats else "") + "Place and period filters do not apply to stock.")
    key_points(INS.outsource(sc, share, cfg.OUTSOURCE_LEAD_WEEKS))

    SHOW = ["sku", "category", "status", "ready", "virtual", "available", "units_8w", "weekly_rate", "fc_12w_baseline", "fc_12w_festive", "cover_weeks",
            "stockout_date", "reorder_baseline", "reorder_festive", "demand_basis", "stage", "title"]
    SHOW = [c for c in SHOW if c in sc.columns]
    STOCK_CFG = {"cover_weeks": st.column_config.NumberColumn("Cover (weeks)", format="%.1f", help="Weeks until available stock runs out along the festive forecast"),
                 "stockout_date": st.column_config.DateColumn("Runs out", format="DD MMM YYYY"),
                 "fc_12w_baseline": st.column_config.NumberColumn("Forecast 12 wk"), "fc_12w_festive": st.column_config.NumberColumn("Forecast 12 wk (festive)"),
                 "units_8w": st.column_config.NumberColumn("Sold last 8 wk"), "weekly_rate": st.column_config.NumberColumn("Forecast / week", format="%.1f"),
                 "reorder_baseline": st.column_config.NumberColumn("Reorder"), "reorder_festive": st.column_config.NumberColumn("Reorder (festive)"),
                 "title": st.column_config.TextColumn("Title", width="large"), "last_sale": st.column_config.DateColumn("Last sale", format="DD MMM YYYY")}

    def stock_table(frame: pd.DataFrame, cols=SHOW, height=460):
        x = frame[cols].copy()
        if "status" in x:
            x["status"] = x["status"].astype(str)
        if "title" in x:
            x["title"] = x["title"].astype(str).str[:70].replace("nan", "")
        table(x, hide_index=True, height=height, column_config=STOCK_CFG)

    tabs = st.tabs(["Stock health", "Reorder list", "Overstock & idle", "Ready vs virtual", "In-house vs outsourced", "Mapping & sheet"])
    with tabs[0]:
        ss = SRC.status_summary(sc)
        c1, c2 = st.columns([2, 3])
        with c1:
            st.subheader("SKUs by stock status")
            fig = hbar(ss["skus"], height=300)
            fig.update_traces(marker_color=[STATUS_COLOR[x] for x in ss.index[::-1]])
            show(fig)
        with c2:
            st.subheader("Available stock against the next 12 weeks' demand, by category")
            bc = SRC.by_category(sc)
            bc = bc[(bc["available"] > 0) | (bc["fc_12w_festive"] > 0)].iloc[::-1]
            fig = go.Figure()
            fig.add_bar(y=bc.index, x=bc["ready"], name="Ready stock", orientation="h", marker=dict(color=P["series"][0], cornerradius=3),
                        hovertemplate="%{x:,.0f}")
            fig.add_bar(y=bc.index, x=bc["virtual"], name="Virtual quantity", orientation="h", marker=dict(color=P["seq"][1], cornerradius=3),
                        hovertemplate="%{x:,.0f}")
            fig.add_bar(y=bc.index, x=bc["fc_12w_festive"], name="Demand, next 12 weeks (festive)", orientation="h",
                        marker=dict(color=P["series"][1], cornerradius=3), hovertemplate="%{x:,.0f}")
            fig = style(fig, max(300, 58 * len(bc) + 70), xtitle="Units")
            fig.update_layout(barmode="group", bargap=0.28, bargroupgap=0.08, hovermode="y unified")
            fig.update_xaxes(showgrid=True, gridcolor=P["grid"], tickformat="~s", showline=False)
            fig.update_yaxes(showgrid=False, tickformat=None, ticksuffix="  ", rangemode="normal", tickfont=dict(color=P["ink2"], size=12))
            show(fig)
        st.subheader("What each status holds")
        table(ss.reset_index().astype({"status": str}), hide_index=True,
              column_config={"fc_12w_festive": st.column_config.NumberColumn("Forecast 12 wk (festive)"), "units_8w": st.column_config.NumberColumn("Sold last 8 wk")})
        st.subheader("By category")
        table(SRC.by_category(sc).reset_index(), hide_index=True,
              column_config={"cover_weeks": st.column_config.NumberColumn("Cover (weeks)", format="%.1f"),
                             "fc_12w_baseline": st.column_config.NumberColumn("Forecast 12 wk"), "fc_12w_festive": st.column_config.NumberColumn("Forecast 12 wk (festive)"),
                             "units_8w": st.column_config.NumberColumn("Sold last 8 wk"), "reorder_festive": st.column_config.NumberColumn("Reorder (festive)")})
    with tabs[1]:
        st.subheader(f"Selling SKUs short of cover ({len(at_risk)})")
        if at_risk.empty:
            st.success("Every selling SKU is covered beyond the lead time.")
        else:
            c = st.columns(3)
            c[0].metric("Demand at risk, next 12 wks", f"{at_risk['fc_12w_festive'].sum():,.0f} units")
            c[1].metric("Available for it", f"{at_risk['available'].sum():,.0f} units")
            c[2].metric("To reorder (festive / baseline)", f"{at_risk['reorder_festive'].sum():,.0f} / {at_risk['reorder_baseline'].sum():,.0f}")
            top = at_risk.sort_values("fc_12w_festive", ascending=False).head(15).set_index("sku").iloc[::-1]
            fig = go.Figure()
            fig.add_bar(y=top.index, x=top["available"], name="Available now", orientation="h", marker=dict(color=P["series"][0], cornerradius=3),
                        hovertemplate="%{x:,.0f}")
            fig.add_bar(y=top.index, x=top["fc_12w_festive"], name="Demand, next 12 weeks (festive)", orientation="h",
                        marker=dict(color=P["series"][1], cornerradius=3), hovertemplate="%{x:,.0f}")
            fig = style(fig, 30 * len(top) * 2 // 2 + 110, xtitle="Units")
            fig.update_layout(barmode="group", bargap=0.3, hovermode="y unified")
            fig.update_xaxes(showgrid=True, gridcolor=P["grid"], showline=False)
            fig.update_yaxes(showgrid=False, tickformat=None, ticksuffix="  ", rangemode="normal", tickfont=dict(color=P["ink2"], size=11))
            with card("Largest exposures", "15 at-risk SKUs with the most forecast demand"):
                show(fig)
            stock_table(at_risk.sort_values(["status", "fc_12w_festive"], ascending=[True, False]))
            st.download_button("Download reorder list (CSV)", at_risk[SHOW].to_csv(index=False).encode(), "outsource_reorder_list.csv", "text/csv")
            st.caption(f"Reorder = forecast demand over the lead time ({cfg.OUTSOURCE_LEAD_WEEKS} weeks) plus {cfg.OUTSOURCE_REVIEW_WEEKS} weeks, minus what is "
                       "available. Per-product forecasts are rough (about 70% weekly error in backtests), so read the quantities as order-of-magnitude "
                       "and the ranking as the message. Where sales stopped before the data ends while the SKU was still selling, the forecast reads "
                       "that as no demand, so the rate of its last selling weeks is used instead (see *Demand basis*). An 'Out of stock' SKU may still "
                       "have units at Amazon.")
    with tabs[2]:
        st.subheader(f"Stock that is not moving ({len(slow)} SKUs, {slow['available'].sum():,.0f} units)")
        if slow.empty:
            st.success("No overstocked or idle SKUs.")
        else:
            c1, c2 = st.columns(2)
            with c1:
                with card("Overstock by category", "units available in SKUs with more than 26 weeks of cover"):
                    g = sc[sc["status"] == "Overstock"].groupby("category")["available"].sum().sort_values(ascending=False)
                    if len(g):
                        show(hbar(g, color=P["series"][0]))
                    else:
                        st.caption("None.")
            with c2:
                with card("Idle stock by category", "units available in SKUs with no sales in the last 8 weeks"):
                    g = sc[sc["status"] == "Idle stock"].groupby("category")["available"].sum().sort_values(ascending=False)
                    if len(g):
                        show(hbar(g, color=P["series"][6]))
                    else:
                        st.caption("None.")
            stock_table(slow.sort_values("available", ascending=False), [c for c in SHOW if not c.startswith("reorder") and c != "stockout_date"] + ["last_sale"])
            st.caption("Overstock is judged against the forecast, which for a slow product is small and uncertain: a SKU that sells 2 a week with 80 in "
                       "hand shows 40 weeks of cover. Idle SKUs with a listing are candidates to reprice, bundle or relist; those with no sales at all "
                       "in the data may simply not be listed on Amazon.")
    with tabs[3]:
        rel = np.select([(sc["ready"] == 0) & (sc["virtual"] == 0), sc["ready"] == sc["virtual"], (sc["ready"] == 0) & (sc["virtual"] > 0),
                         (sc["virtual"] == 0) & (sc["ready"] > 0), sc["virtual"] > sc["ready"]],
                        ["Both zero", "Virtual = ready", "Virtual only (nothing in hand)", "Ready only (virtual is 0)", "Virtual above ready"], "Virtual below ready")
        rt = sc.assign(relation=rel).groupby("relation").agg(skus=("sku", "size"), ready=("ready", "sum"), virtual=("virtual", "sum"),
                                                             units_8w=("units_8w", "sum"), fc_12w_festive=("fc_12w_festive", "sum")).sort_values("skus", ascending=False)
        c1, c2 = st.columns([2, 3])
        with c1:
            st.subheader("How the two columns relate")
            show(hbar(rt["skus"], height=300))
        with c2:
            st.subheader("Stock and demand in each group")
            table(rt.reset_index(), hide_index=True, column_config={"fc_12w_festive": st.column_config.NumberColumn("Forecast 12 wk (festive)"),
                                                                    "units_8w": st.column_config.NumberColumn("Sold last 8 wk")})
        dep = sc[(sc["virtual"] > sc["ready"]) & (sc["fc_12w_festive"] > sc["ready"])].copy()
        dep["demand_beyond_ready"] = (dep[["fc_12w_festive", "virtual"]].min(axis=1) - dep["ready"]).clip(lower=0).round(0)
        st.subheader(f"Demand that depends on the maker ({len(dep)} SKUs, {dep['demand_beyond_ready'].sum():,.0f} units)")
        stock_table(dep.sort_values("demand_beyond_ready", ascending=False),
                    ["sku", "category", "ready", "virtual", "demand_beyond_ready", "fc_12w_festive", "cover_weeks_ready_only", "cover_weeks", "status", "title"], 380)
        unl = sc[(sc["virtual"] == 0) & (sc["ready"] > 0)]
        st.subheader(f"Stock in hand that is not offered ({len(unl)} SKUs, {unl['ready'].sum():,.0f} units)")
        stock_table(unl.sort_values("ready", ascending=False), ["sku", "category", "ready", "virtual", "units_8w", "units_year", "last_sale", "match", "title"], 320)
        st.caption("Reading used here: ready is physical finished stock, virtual is the quantity the business keeps available to sell. If virtual is "
                   "instead *extra* stock on top of ready, set `OUTSOURCE_AVAILABLE=sum` in `.env` and cover will be measured on ready + virtual.")
    with tabs[4]:
        c1, c2 = st.columns([3, 2])
        with c1:
            st.subheader("Units per week by sourcing")
            wk = A.weekly_matrix(D, "sourcing").T
            order = [x for x in (SRC.IN_HOUSE, SRC.OUTSOURCED, SRC.UNCLASSIFIED, SRC.BOTH) if x in wk.columns]
            show(lines(wk[order], dict(zip(order, [P["series"][0], P["series"][1], OTHER, P["series"][3]])), 340, ytitle="Units / week"))
        with c2:
            st.subheader("Share of units outsourced, by category")
            sh = share.drop(index="ALL")
            sh = sh.loc[sh["outsourced_%"] >= 0.5, "outsourced_%"].sort_values(ascending=False) if "outsourced_%" in sh else pd.Series(dtype=float)
            if len(sh):
                show(hbar(sh, color=P["series"][1], fmt=".0f", height=340, xtitle="% of the category's units"))
                st.caption("Categories not shown are made in-house.")
            else:
                st.caption("No outsourced sales in this view.")
        st.subheader("Units by category and sourcing")
        table(share.reset_index().rename(columns={"category": "category"}), hide_index=True,
              column_config={"outsourced_%": st.column_config.NumberColumn("Outsourced %", format="%.1f")})
        mo = D.pivot_table(index="sourcing", columns="month", values="quantity", aggfunc="sum", fill_value=0)
        st.subheader("Units by month")
        mo.columns = [pd.Period(c).strftime("%b %y") for c in mo.columns]
        table(mo.style.format("{:,.0f}"))
        st.caption("Use the **Sourcing** filter in the sidebar to see any other page (geography, season, lifecycle, forecast) for outsourced or "
                   "in-house products only. This tab follows all sidebar filters.")
    with tabs[5]:
        mt = om["match"].value_counts().rename("skus").to_frame()
        mt["ready"], mt["virtual"] = om.groupby("match")["ready"].sum(), om.groupby("match")["virtual"].sum()
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("How sheet SKUs were tied to listings")
            table(mt.reset_index(), hide_index=True)
        with c2:
            st.subheader("How products were classified")
            pc = ps.assign(units=ps["asin"].map(D_ALL.groupby("asin")["quantity"].sum()).fillna(0))
            pc["basis"] = pc["sourcing_basis"].str.replace(r" \(SKU prefix .*\)", "", regex=True)
            table(pc.groupby(["sourcing", "basis"]).agg(products=("asin", "size"), units_year=("units", "sum")).reset_index(), hide_index=True)
        loose = om[om["match"] == "same SKU, different punctuation"]
        if len(loose):
            st.subheader(f"Matched after ignoring punctuation ({len(loose)}) - worth aligning the sheet's spelling with Seller Central")
            table(loose[["sku", "sold_as", "asin", "ready", "virtual"]].rename(columns={"sku": "sku_in_sheet", "sold_as": "sku_on_amazon"}), hide_index=True, height=260)
        nos = om[om["asin"].isna()]
        st.subheader(f"Sheet SKUs with no sales in the data ({len(nos)}, {SRC.available(nos).sum():,.0f} units available)")
        table(nos[["sku", "prefix", "ready", "virtual"]].sort_values("virtual", ascending=False), hide_index=True, height=260)
        both = ps[ps["sourcing"] == SRC.BOTH]
        if len(both):
            st.subheader(f"On both sheets ({len(both)}) - made in-house or bought in?")
            table(both[["main_sku", "asin", "category"]], hide_index=True)
        unc = ps[ps["sourcing"] == SRC.UNCLASSIFIED].assign(units_year=lambda t: t["asin"].map(D_ALL.groupby("asin")["quantity"].sum()).fillna(0))
        unc = unc.groupby("prefix").agg(products=("asin", "size"), units_year=("units_year", "sum"), category=("category", lambda x: x.mode().iloc[0]),
                                        example=("main_sku", "first")).sort_values("units_year", ascending=False)
        st.subheader(f"Ranges on neither sheet ({int(unc['products'].sum())} products, {unc['units_year'].sum():,.0f} units in the year)")
        table(unc.reset_index().rename(columns={"prefix": "sku_range"}), hide_index=True, height=260)
        ch = SRC.stock_changes(SRC.load_history())
        if len(ch):
            st.subheader(f"Stock change since the previous snapshot ({pd.Timestamp(ch.attrs['from']):%d %b} to {pd.Timestamp(ch.attrs['to']):%d %b %Y})")
            table(ch.reset_index(), hide_index=True, height=300)
        st.download_button("Download the full stock table (CSV)", sc.astype({"status": str}).to_csv(index=False).encode(), "outsource_stock.csv", "text/csv")
        st.caption(f"Snapshots kept: {SRC.load_history()['snapshot'].nunique()}. Each time the workbook is updated and `python -m demand.ingest` is run, the new "
                   "stock is added to the history, so stock movement and sell-through build up over time.")
    ai_brief({"stock by status": SRC.status_summary(sc), "stock by category": SRC.by_category(sc),
              "at-risk SKUs (top 25 by forecast)": at_risk.sort_values("fc_12w_festive", ascending=False)[SHOW[:-1]].head(25).astype({"status": str}),
              "overstock and idle (top 20 by stock)": slow.sort_values("available", ascending=False)[SHOW[:-1]].head(20).astype({"status": str}),
              "units by category and sourcing": share},
             "Explain the outsourced stock position: what will run out and when, what is over-bought, what to reorder first, and how much of "
             "the conclusion rests on the forecast and on the reading of 'virtual quantity'.", "outsource")


elif page == "Monthly reports":
    st.title("Monthly reports")
    c = st.columns([2, 5])
    month = c[0].selectbox("Month", [ALL_MONTHS] + MONTHS[::-1], index=1 if MONTHS else 0, format_func=month_name, key="rep_month")
    c[1].caption("One month of everything the tool knows, in the shape the team works with: sales, fabric consumption, products and stock. "
                 "Sidebar place, category and sourcing filters apply; the sidebar period does not, the month picker replaces it.")
    ds = monthly_datasets(_mtime(), _fab_mtime(), FILT_NF, month, tuple(MKTS))
    d_m = ds["Order lines"]
    k = st.columns(5)
    k[0].metric("Units", f"{d_m['quantity'].sum():,.0f}")
    k[1].metric("Revenue", inr(d_m["revenue"].sum()))
    k[2].metric("Orders", f"{d_m['order_id'].nunique():,}")
    k[3].metric("Products sold", f"{d_m['asin'].nunique():,}")
    k[4].metric("Fabric consumed", f"{ds['Fabric by fabric code']['metres'].sum():,.0f} m" if "Fabric by fabric code" in ds else "n/a",
                help="All marketplaces with a report loaded: " + ", ".join(MKTS) + ". The sales figures beside it are Amazon.in.")

    st.subheader("Download centre")
    c1, c2 = st.columns([3, 2])
    pick = c1.selectbox("Dataset", list(ds), key="rep_dataset")
    frame = ds[pick]
    c2.markdown(f"<div class='card-note' style='padding-top:1.9rem'>{len(frame):,} rows · {len(frame.columns)} columns</div>", unsafe_allow_html=True)
    table(frame.head(500), hide_index=True, height=380)
    if len(frame) > 500:
        st.caption(f"Showing the first 500 of {len(frame):,} rows; the download has all of them.")
    b = st.columns([2, 3, 4])
    b[0].download_button(f"Download {pick} (CSV)", frame.to_csv(index=False).encode(), f"{pick.lower().replace(' ', '_')}_{month_tag(month)}.csv", "text/csv",
                         width="stretch", key="rep_dl_csv")
    b[1].download_button(f"Download everything for {month_name(month)} (Excel)", monthly_workbook(_mtime(), _fab_mtime(), FILT_NF, month, tuple(MKTS)),
                         f"homemonde_{month_tag(month)}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch", key="rep_dl_xlsx",
                         help="One sheet per dataset" + (". Order lines are left out of the all-months workbook; download them per month." if month == ALL_MONTHS else ""))
    st.caption("Datasets: order lines (one row per order line), sales by SKU / SKU and state / category / state / district / region, daily units, "
               "fabric consumption by fabric code and by SKU, the fabric code × month grid, products sold, and the latest outsourced stock snapshot."
               + (" Fabric tables cover every marketplace loaded (" + ", ".join(MKTS) + "); sales tables are Amazon.in." if len(MKTS) > 1 else ""))

    st.subheader("Fabric consumption")
    fabric_month_block(month, key="rep", mkts=tuple(MKTS))

elif page == "Data":
    st.title("Data")
    d_all = ORDERS
    c = st.columns(4)
    c[0].metric("Order lines stored", f"{len(d_all):,}")
    c[1].metric("Demand lines", f"{int(d_all['is_demand'].sum()):,}")
    c[2].metric("Cancelled lines", f"{int(d_all['is_cancelled'].sum()):,}")
    c[3].metric("Non-Amazon (MCF) lines", f"{int((~d_all['is_amazon']).sum()):,}")
    st.markdown(f"**Claude features run through:** {_ai_label()}  \n"
                "**Anthropic API key:** " + ("found (used only if `AI_BACKEND=api` is set, or on a computer without Claude Code)"
                                             if cfg.ANTHROPIC_API_KEY else "not set (only needed for `AI_BACKEND=api`)"))
    if cfg.FABRIC_PARQUET.exists():
        _fab_all = FB.load_fabric()
        _fab_sheet = _fab_all[_fab_all["row_source"] == "sheet"]
        st.markdown(f"**Fabric sheet:** loaded ({len(_fab_sheet):,} SKUs, {_fab_sheet['fabric_code'].nunique()} fabric codes)")
        _oli = FB.old_list_info()
        if _oli:
            _line = (f"**Old fabric SKU list:** loaded ({_oli.get('rows', 0):,} SKUs; {_oli.get('rows_added', 0):,} added with a fabric code the sheet "
                     f"does not carry, {_oli.get('already_on_sheet', 0):,} already on the sheet)")
            for r in _oli.get("recoded", []):
                _line += f"  \n· its code {r['old_list']} is the sheet's {r['sheet']} ({r['skus']} SKUs): the sheet's code is used"
            if _oli.get("padded_codes"):
                _line += "  \n· codes written with fewer digits were read as " + ", ".join(f"{a} → {b}" for a, b in _oli["padded_codes"])
            st.markdown(_line)
        else:
            st.markdown("**Old fabric SKU list:** none. Optional: put `Old Fabric SKU*.xlsx` (SKU, product name, fabric code) in `data/raw` and run `python -m demand.ingest`.")
    else:
        st.markdown("**Fabric sheet:** not loaded. Put `Fabric Consumption*.xlsx` in the project folder and run `python -m demand.ingest`.")
    if cfg.OUTSOURCE_PARQUET.exists():
        _o = SRC.load_outsource()
        st.markdown(f"**Outsource sheet:** loaded ({len(_o):,} SKUs, ready {_o['ready'].sum():,.0f}, virtual {_o['virtual'].sum():,.0f}, "
                    f"stock as of {pd.Timestamp(_o['snapshot'].iloc[0]):%d %b %Y}; {SRC.load_history()['snapshot'].nunique()} snapshot(s) kept)")
    else:
        st.markdown("**Outsource sheet:** not loaded. Put `Outsource*.xlsx` in the project folder and run `python -m demand.ingest`.")
    _mi = MP.info()
    _rep = {k: v for k, v in _mi.get("reports", {}).items() if "marketplace" in v}
    if _rep:
        _line = f"**Marketplace reports:** {len(_rep)} files loaded, read into the fabric views next to Amazon.in (the sales pages stay Amazon.in)"
        _byk = pd.DataFrame([dict(v, file=k) for k, v in _rep.items()])
        for _m, _g in sorted(_byk.groupby("marketplace"), key=lambda kv: -kv[1]["units"].sum()):
            _fmts = ", ".join(sorted(set(_g.get("format", pd.Series(dtype=str)).dropna()) - {""}))
            _line += (f"  \n· {_m}: {_g['units'].sum():,} demand units, {pd.Timestamp(_g['from'].min()):%d %b %Y} – {pd.Timestamp(_g['to'].max()):%d %b %Y}, "
                      f"{len(_g)} file{'s' if len(_g) > 1 else ''}" + (f" ({_fmts})" if _fmts else ""))
        for _k, _v in _mi.get("reports", {}).items():
            if "skipped" in _v:
                _line += f"  \n· `{_k}` skipped: {_v['skipped']}"
        if _mi.get("master"):
            _m = _mi["master"]
            _line += (f"  \n· Master SKU sheet `{_m['name']}`: {_m['aliases']:,} seller SKUs over {_m['bases']:,} base SKUs"
                      + (f"; {len(_m['conflicts'])} seller SKUs listed under two base SKUs (the first tab's kept; the join tries every alias, so no line is lost)"
                         if _m.get("conflicts") else ""))
        if _mi.get("items_without_sku"):
            _n, _f = _mi["items_without_sku"]
            _line += (f"  \n· {_n} items are named on a report without a SKU (website lines; Blinkit too if its export lacks the Skus column) and are read "
                      f"through `{cfg.MARKETPLACE_ITEMS_CSV.relative_to(cfg.ROOT).as_posix()}`: {_mi.get('items_by_rule', 0)} get metres by the size rule, {_f} are tied "
                      "to a base SKU, the rest need a size or a base SKU (see the Fabric page, *By marketplace* tab)")
        st.markdown(_line)
        with st.expander("Marketplace report files"):
            _files = _byk[["marketplace", "file", "format", "from", "to", "rows", "units"]].sort_values(["marketplace", "from"]) if "format" in _byk.columns else _byk
            table(_files, hide_index=True, height=min(520, 36 * (len(_files) + 1) + 4))
            st.caption("One marketplace's files must not cover the same orders twice; the date ranges show it. Buyer names, phones, e-mails and "
                       "street addresses are removed from the copies the tool keeps.")
        if len(MP_ALL):
            with st.expander("How the marketplace SKUs were matched to products"):
                table(MP.mapping_summary(MP_ALL, fabric_map(_mtime(), _fab_mtime())).reset_index(), hide_index=True)
                st.caption("Seller SKU → base SKU through the Master SKU sheet → the Amazon listing of the same product (so it shares that listing's fabric facts); "
                           "products never sold on Amazon are read through the fabric sheet and the size rule on their own.")
                _nm = MP_ALL[MP_ALL["is_demand"] & (MP_ALL["sku_match"] == "not in master")]
                if len(_nm):
                    _nm = _nm.groupby(["marketplace", "seller_sku"]).agg(units=("quantity", "sum"), product_name=("product_name", "first")).reset_index().sort_values("units", ascending=False)
                    st.markdown(f"**Seller SKUs not in the Master sheet** ({len(_nm)} SKUs, {_nm['units'].sum():,} units): add them to the Master sheet to tie them to their base SKU.")
                    table(_nm.head(200), hide_index=True, height=min(400, 36 * (len(_nm) + 1) + 4), column_config={"product_name": st.column_config.TextColumn(width="large")})
                    st.download_button("Download the full list (CSV)", _nm.to_csv(index=False).encode(), "marketplace_skus_not_in_master.csv", "text/csv", key="dl_nm")
    else:
        st.markdown("**Marketplace reports:** none. Optional: put the Flipkart / Myntra / website / Ajio / Blinkit sales exports and the `Master SKU Sheet.xlsx` in "
                    f"`{cfg.MARKETPLACE_DIR.relative_to(cfg.ROOT).as_posix()}` and run `python -m demand.ingest` to read fabric consumption per marketplace.")
    st.subheader("Reconciliation with the Excel workbook")
    rec = d_all.assign(month=d_all["date"].dt.strftime("%Y-%m")).groupby("month").apply(lambda g: pd.Series({
        "rows in sheet": len(g), "units in sheet (sum of quantity)": g["quantity"].sum(),
        "- non-Amazon / MCF units": g.loc[~g["is_amazon"], "quantity"].sum(),
        "- cancelled rows": int(g["is_cancelled"].sum()),
        "= demand units used": g.loc[g["is_demand"], "quantity"].sum(),
        "demand revenue ₹": g["revenue"].sum()}), include_groups=False)
    rec.loc["TOTAL"] = rec.sum()
    table(rec.style.format("{:,.0f}"))
    st.caption("'Units in sheet' is what a SUM of the quantity column gives in Excel for that month's sheet. The tool's demand figure is lower only by "
               "the non-Amazon (MCF) rows; cancelled rows already carry quantity 0. Verified row-for-row against the workbook: 0 difference in every month.")

    st.subheader("Share on phones")
    share_card()

    st.subheader("Add a new report")
    st.markdown("Download **Reports → Fulfilment / Orders → All Orders** from Seller Central for the new month and upload it here "
                f"(or drop it into `{cfg.RAW_DIR}` and run `python -m demand.ingest`). Re-uploading a month is safe: newer order statuses replace older ones. "
                "A Flipkart, Myntra, website, Ajio or Blinkit sales export (or a new Master SKU sheet) can be uploaded the same way: the tool recognises it by "
                f"its columns and files it under `{cfg.MARKETPLACE_DIR.relative_to(cfg.ROOT).as_posix()}`.")
    up = st.file_uploader("All Orders report, or a marketplace sales export", type=["xlsx", "txt", "tsv", "csv"],
                          help="On the hosted copy (Streamlit Community Cloud) an upload lasts only until the app next restarts. "
                               "To update it for good, ingest locally, commit `data/store/` and push.")
    if up and st.button("Ingest file"):
        from demand.ingest import ingest
        from demand.weather import update_weather
        cfg.RAW_DIR.mkdir(parents=True, exist_ok=True)
        cfg.MARKETPLACE_DIR.mkdir(parents=True, exist_ok=True)
        _dest = cfg.RAW_DIR / up.name
        _dest.write_bytes(up.getbuffer())
        _kind = MP.AMAZON
        if up.name.lower().startswith("master sku"):
            _kind = "Master"
        elif _dest.suffix.lower() in (".xlsx", ".xlsm", ".xls", ".csv"):
            try:
                _kind = MP.detect(MP._read_any(_dest, nrows=5).columns) or MP.AMAZON
            except Exception:
                _kind = MP.AMAZON
        with st.status("Ingesting …", expanded=True):
            if _kind == MP.AMAZON:
                ingest(log=st.write)
                update_weather(log=st.write)
            elif _kind == "Master":
                _dest = _dest.replace(cfg.MARKETPLACE_DIR / up.name)
                st.write(f"Master SKU sheet filed under {cfg.MARKETPLACE_DIR.relative_to(cfg.ROOT).as_posix()}")
            else:
                # the copy the tool keeps is the report sheet only, without buyer names, phones, e-mails or street addresses
                _kept = MP.sanitise(_dest, cfg.MARKETPLACE_DIR, _dest.stem)
                _dest.unlink()
                st.write(f"{_kind} report filed as {_kept.relative_to(cfg.ROOT).as_posix()}")
            if _kind != MP.AMAZON:
                MP.update_marketplaces(log=st.write)
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()
    st.subheader("Lines per month and source file")
    m = d_all.assign(month=d_all["date"].dt.strftime("%Y-%m")).pivot_table(index="month", columns="source_file", values="quantity", aggfunc="size", fill_value=0)
    table(m)
    st.subheader("Weather coverage")
    if WEATHER.empty:
        st.warning("No weather loaded. Run `python -m demand.weather`.")
    else:
        st.write(f"{WEATHER['state'].nunique()} states · {WEATHER['date'].min():%d %b %Y} – {WEATHER['date'].max():%d %b %Y} · source: Open-Meteo archive")
