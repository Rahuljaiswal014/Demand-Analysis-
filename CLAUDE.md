# HomeMonde Demand Analysis: working notes for Claude

Streamlit dashboard for HomeMonde Lifestyle (home textiles, Jaipur; mostly curtains). Reads Amazon.in "All Orders" reports
plus HomeMonde's own workbooks, cleans them into a parquet store, and shows demand, forecasts, ML prediction, fabric
consumption (metres of each fabric code), outsourced stock and a Claude analyst. Users are the founder's office; they are
not developers. README.md is the user-facing manual; this file is how the code works and how to change it safely.

## Run, rebuild, test

```
python -m streamlit run app.py --server.port 8501 --server.headless true   # local dashboard (run_dashboard.bat does the same)
python -m demand.ingest                       # ingest new files: orders -> weather -> fabric -> outsource -> marketplaces
python -m demand.ingest --refresh-products    # after changing category / attribute rules in ingest.py
python -m demand.ingest --rebuild             # re-read every Amazon file from scratch
python -c "from demand import ai; ai.ensure_database()"   # rebuild data/store/analyst.duckdb after any store change
```

- Python 3.14 locally on Windows 11 (folder is OneDrive-synced), 3.12 on hosted deploys (`.python-version`). Library versions
  are pinned in requirements.txt; bump locally and there together.
- **Restart the dashboard after changing anything under `demand/`.** Streamlit reruns app.py on each click but keeps the
  imported `demand` modules from server start, so a stale process throws errors the code on disk no longer has.
  Find it with `netstat -ano | grep ":8501.*LISTENING"`, kill the PID, start again.
- No test suite. Verify every change with Streamlit's AppTest (headless) and, for anything visual, Playwright screenshots
  (`p.chromium.launch(channel="chrome")`) of the real page. Pattern used throughout:

```python
from streamlit.testing.v1 import AppTest
at = AppTest.from_file("C:/Users/Lenovo/OneDrive/Documents/Demand_Analysis/app.py", default_timeout=1200)  # absolute path
at.query_params["page"] = "Fabric consumption"
at.session_state["fab_mkts"] = ["Blinkit"]      # widgets AppTest can't drive (pills) are set through their session key
at.run(); assert not at.exception
```

  Test edge selections, not only the default view: one marketplace alone, a marketplace without addresses, an empty filter
  result. Most past crashes were empty frames reaching a chart or `.iloc[0]`.
- For screenshots, start a second server on port 8511 with `APP_PASSWORD=` so the gate is off.

## Data flow

```
data/raw/*.xlsx (Amazon All Orders)  --ingest.py-->  orders.parquet, products.parquet   (ASIN = product key)
                                     --weather.py--> weather.parquet (Open-Meteo, per state per day), climate_normals.parquet
Fabric Consumption*.xlsx + Old Fabric SKU*.xlsx --fabric.py--> fabric.parquet (+ fabric_manifest.json)
Outsource*.xlsx                      --sourcing.py--> outsource.parquet, outsource_history.parquet (every snapshot kept)
data/raw/marketplaces/* + Master SKU Sheet.xlsx --marketplace.py--> marketplace.parquet, sku_master.parquet
everything                           --ai.py-->     analyst.duckdb (read-only SQL for the Claude analyst)
```

- data/raw/ and data/store/ are **committed** so a hosted deploy ships the whole dataset. Workbooks in the project root are
  working copies and are gitignored (`/*.xlsx`); the copies the tool reads live in data/raw/.
- Each loader skips work when its manifest's file signature (size, mtime, name) is unchanged. OneDrive sometimes touches
  mtimes, which re-triggers an ingest; the result is identical, verify with a before/after compare rather than assume.
- `ai.store_signature()` keys the analyst DB on parquet name/size/row count; rebuild it after a store change or the analyst
  answers from stale tables. `analyst.duckdb` is NOT committed (over GitHub's 100 MB limit): gitignored, built on first use
  (`ensure_database`), on Render in the build command. Never `git add` it back; check large files before a push.

## Cleaning rules that matter (ingest.py)

- `purchase-date` is UTC; every day/week/month cut is IST (Asia/Kolkata).
- Demand = `sales-channel == Amazon.in`, not cancelled, quantity > 0. `Non-Amazon` rows are MCF shipments (bulk transfers to
  Jaipur, website orders): excluded from demand, shown separately on the Data page. Returns stay in demand (no return data).
- Rows dedupe on order id + order item id + SKU, latest `last-updated-date` wins, so re-ingesting a month is safe.
- Products are keyed by **ASIN**; SKUs are aliases (`-NEW`, `-S2`, `%-OOS` ...). `main_sku` = most common SKU of the ASIN.
- Category: SKU prefix map (`PREFIX_CATEGORY`) first, then title regex in `CATEGORY_RULES` (order is deliberate, see comments).
- `product_attributes()` derives curtain length, pack size, curtain type, custom size; it is shared with marketplace-only
  products. Changing it changes products.parquet: rebuild and diff against the committed copy.
- State: free text normalised in geo.py (aliases, fuzzy, PIN-prefix majority); district from PIN via
  data/reference/pin_district.csv, labelled `NAME, ST`.

## Fabric model (fabric.py), the part most changes touch

Metres = units sold x `metres_per_unit` (metres per piece x pieces per SKU) from the Fabric Consumption sheet. Every product
gets a `fabric_source`, and figures from different sources are never mixed silently:

| fabric_source | meaning | fabric code |
|---|---|---|
| `sheet: ASIN` / `sheet: SKU` | on the main sheet | real |
| `old list: code, size rule` | code from the old SKU list, metres by the sheet's size rule | real |
| `inferred: size rule` | not listed; metres from the sheet's unanimous (product, size) -> metres rule | `UNKNOWN` bucket |
| `item: size rule` | marketplace item known by item id only; size/pieces from data/reference/marketplace_items.csv | `UNKNOWN` bucket |
| `outsourced: no fabric` | bought in finished (outsource sheet): consumes no in-house fabric | `(none)` |
| `old list: code, no size` | custom size, no rule | real, no metres |
| `not in sheet` | nothing known | `(none)` |

- `FB.INFERRED` lists the estimate sources, `FB.WITH_METRES` the ones carrying metres; use these constants, never the
  string literals, when adding logic. `with_metres()` builds `fabric_key` (code, or UNKNOWN for estimates).
- Main sheet wins over the old list. Old code FAB-0026 is mapped to the sheet's FAB-0025; 3-digit codes are padded
  (FAB-539 -> FAB-0539). Both are recorded in the manifest and shown on the Data page.
- Size rules use sheet rows only and only where the sheet is unanimous; sizes are normalised by `_norm_size`.

## Marketplaces (marketplace.py)

Sales pages are **Amazon.in only**; Flipkart, Myntra, Website, Ajio and Blinkit feed the **fabric views only**
(Fabric consumption page incl. the 12-week requirement, Monthly reports fabric datasets, analyst tables `marketplace_sales`,
`fabric_requirement`). Coverage: Myntra Oct 2025 – Oct 2026 (monthly files), Website Jan 2026 – Oct 2026 (Shopify export Jan–Sep,
order-system report Oct), Flipkart Apr – Oct 2026 (GST sales report Apr–Sep, earn-more report Oct), Blinkit Mar – Oct 2026
(Sales Summary Mar–Sep, Order data Oct), Ajio Oct 2026.

- Exports are recognised by column signature (`FORMATS`: format -> marketplace, columns), not file name, in
  data/raw/marketplaces/. One reader per format returns the standard columns in `COLS`; `detect_format` / `detect`.
  `_read_any` picks the sheet that holds a known report (Flipkart's GST workbook opens on a Help sheet).
- New files always go in through `MP.sanitise(src, dest_dir, name)` (the Data page uploader does this): report sheet only, as CSV,
  buyer names / phones / e-mails / street addresses / business details removed (`SHOPIFY_KEEP`, `FLIPKART_GST_DROP`, `PII_COLS`).
  A marketplace's files must not overlap in dates across formats; lines dedupe on (marketplace, line_id) within a format only.
- Units: demand = ordered - cancelled, returns stay in. Flipkart earn-more is aggregated per SKU x day x location; Flipkart GST
  is netted per order item (Sale - Cancellation events; returns = Return - Return Cancellation; return-only items kept with 0 units;
  dated by order date); Myntra one line per unit (status `F` = cancelled, `RTO` = returned); Shopify: cancelled = `Cancelled at`,
  returned = RTO tag / refund / restocked, order fields carried from the order's first row, the "test for store credits" line
  dropped; the website order report drops "Discount for product" lines; prices are per unit; Ajio Order Qty - Cancelled Qty.
- Fabric requirement with several marketplaces: `FB.requirement(d, pf)` forecasts each marketplace on its own history (d carries
  `marketplace`) and adds the metres; under 16 complete weeks -> `attrs["not_forecast"]`. Amazon-only output is unchanged.
- SKU route: seller SKU -> base SKU via the Master SKU sheet (tabs Base, Ready Inventory old->new, Amazon, Flipkart, Myntra,
  Shopify) -> the Amazon ASIN whose SKUs include the seller SKU, base SKU or any alias of the base (`resolve`). The line then
  has exactly that listing's fabric facts. Products never sold on Amazon get key `MP:<base SKU>` and a product row from
  `extra_products` and go through the same fabric rules.
- Blinkit identifies products by its own Item Id + UPC. The "Order data" export carries a `Skus` column and goes the SKU
  route (current file: `October BLinkit Order data 2.xlsx`). Sales Summary lines (no SKU) take the SKU the Order data gives the
  same Item Id (sku_match `item id -> SKU (marketplace order data)`, built in `update_marketplaces`). Any line still without a SKU is keyed `MP:item Blinkit|<item id>` and read
  through the hand-editable item table; never fill sizes there by guessing (real SKUs showed name-based length guesses wrong).
  `describe_item` pre-fills only what a name states unambiguously (two lengths in one name -> blank); status
  `size not on the fabric sheet` when the sheet has no rule for that size. The table now holds website items without a known SKU.
- Flipkart's October earn-more report and Ajio carry no address: their state/district are UNKNOWN; the By place tab says so.
  Flipkart's GST report (Apr–Sep) has delivery state and PIN.
- The website exports and Flipkart GST report have buyer PII: stored copies are written without it. The drop folders
  `sales reports*/`, `Website Orders/`, `myntra order data/` are gitignored; keep raw PII out of git.
- Every reconciliation against the raw files must match exactly (rows, gross / cancelled / returned / demand units,
  revenue, distinct SKUs and orders, date range). Re-run one after any reader change.

## New app: api/ (FastAPI) + web/ (React), migration in progress

Plan, decisions and phase status: `docs/react-migration-plan.md` (approved 2026-11-24). Decisions: exact parity with Streamlit;
ECharts used sparingly (a chart only where a table would not do); no login yet (so 127.0.0.1 only); phone view dropped;
standalone (no Streamlit import anywhere in api/ or web/; `demand/config.py` reads Streamlit secrets only if Streamlit is already
loaded). Streamlit (`app.py`) stays unchanged as the fallback and the parity reference.

- Run: `python -m api` (port **8600**; 8000 is taken by Splunk on this machine), `cd web && npm run dev` (5173, proxies /api).
  `run_app.bat` builds web/dist once and serves it from the API. After changing api/ or demand/, restart the API.
- `api/store.py` loads exactly what app.py `load()` + `marketplaces()` load, once (StoreHolder, background load, `/api/status`;
  reloads when the store files change). `api/filters.py` = the sidebar (D, D_M, MP_M, FILT key). `api/cache.py` = st.cache_data
  (keyed on store version + args, bounded, single-flight). `api/services/shared.py` = app.py's cached functions one for one.
- Page logic moves **verbatim** from the app.py page block into `api/services/<page>.py`, the HTTP layer into
  `api/routers/<page>.py`; responses use `api/schemas.py` (Table = columns + rows, Metric = label + formatted value) built with
  `api/tables.py` (`to_table`, `pretty`, `inr`, `csv_response`). Displayed strings (metric values, captions) are formatted on the
  server exactly as app.py formats them.
- web/: Vite + React 19 + TS (strict), TanStack Query / Table (+ virtual), ECharts (`src/charts/EChart.tsx`, palette from
  `src/lib/theme.ts` = app.py LIGHT/DARK), Tailwind v4 tokens in `src/index.css`. Filters live in the URL (`src/api/filters.ts`).
  Types: `npm run gen:api` (API must be running) writes `src/api/schema.d.ts`. Register a migrated page in `MIGRATED`
  (`src/app/App.tsx`); others show `NotYetMigrated` with a link to Streamlit. `npm run build` must pass (`tsc --noEmit`).
- Parity: `python -m tests.parity.capture [--pages ...] [--combos ...]` stores every Streamlit page's metrics / tables / texts
  under `tests/parity/golden/` (gitignored, confidential). `tests/parity/compare.py` compares API output to them; a page is
  migrated only when its comparison is empty for every combination.
  Pages with their own controls also get a live test (`tests/parity/test_phase4_controls.py`: AppTest with widget keys set,
  compared to the API, plus the data inside Streamlit's Plotly charts via `tests/parity/charts.py`) and a download test
  (`test_phase4_downloads.py`: Streamlit's download bytes read from AppTest's media store vs the API's CSV, byte for byte).
  capture.py sets only sidebar filters (`at.sidebar.multiselect`): page widgets can share a label (Fabric's "Category").

## app.py structure and conventions

- One file, ~2,400 lines: gate -> theme/CSS -> chart helpers -> cached loaders -> phone view (`?view=phone`, ends with
  `st.stop()`) -> sidebar filters -> `if page == ...` blocks for 16 pages (`PAGES`). `?page=` and `?tab=` deep-link.
- Caching: `load()` and `marketplaces()` are `cache_resource` (shared read-only objects, never mutate them); derived tables
  are `cache_data` keyed on `_mtime()` (max mtime of the stores) plus `_fab_mtime()` and a `FILT` tuple of the sidebar
  filters. A new store file must be added to `_mtime()` or its changes will not show.
- Globals after the sidebar: `D_ALL` (all Amazon demand), `D` (filtered), `D_M` (filtered, all months), `MP_D` / `MP_M`
  (marketplace demand, same filters), `MKTS` (marketplaces loaded), `TITLES`, `SKU_TITLE`.
- Fabric views stack Amazon and marketplace lines with `fabric_demand(amz, mp, mkts)` over `FAB_COLS`; the Fabric page's
  marketplace pills set `MK`. Its tabs are addressed by name through `T["By marketplace"]`, never by index.
- Chart helpers: `style`, `show` (every chart gets a deterministic key, so identical empty charts do not collide), `hbar`,
  `heat` (tolerates an empty matrix), `lines`, `table` (pretty headers). Cards via `card(title, note)`.
- Guard every chart, `.iloc[0]` and `selectbox` against an empty frame; show `st.info` with the reason instead.
- Every new table the users read gets a CSV download (`st.download_button`, unique `key`). Monthly reports datasets go
  through `monthly_datasets()` so the Excel workbook picks them up automatically.
- Key points (`demand/insights.py`) are rule-based and computed from the same frames; keep them in step with page changes.
- Copy style: plain sentences that say where a figure comes from and what to do about gaps; no jargon.

## Hosting

- Memory: ~1.7 GB resting, ~2.3 GB peak (Fabric page). Community Cloud (2.7 GB limit) struggles; Render blueprint
  `render.yaml` uses the 4 GB plan; free 512 MB tiers cannot run it. Free routes (lighter app, Oracle Always Free VM, office PC
  + Cloudflare Tunnel) were offered; the user has not chosen one.
- `APP_PASSWORD` turns on the viewer gate; `cfg.setting()` reads Streamlit secrets, then the environment, then `.env`.

## Rules for working here

- The Anthropic API key lives only in `.env`. Never print, echo or log it; check presence or length only.
- Do not change existing data to make a number look right, and never invent data. When a source lacks something (a size,
  an address, a SKU), show the gap and how the business can fill it.
- Before and after any change to readers or rules, diff the affected store against the committed version
  (`git show HEAD:data/store/x.parquet > tmp`) and confirm only the intended rows moved.
- Commit or push only when the user asks; normally give them the `git add -A / commit / push` commands to run.
- Bash tool heredocs mangle backslash escapes (`\b`, `\d`, `\n` in regexes). For patch scripts with regexes, write the
  script with the Write tool and run it from a file; after any scripted edit, check the file parses and grep the regexes.
- Placeholders the business has not confirmed: `PRODUCTION_WEEKS`, `INBOUND_WEEKS`, `OUTSOURCE_LEAD_WEEKS`,
  `OUTSOURCE_REVIEW_WEEKS` in config.py; the meaning of "virtual" stock on the outsource sheet.
