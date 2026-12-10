# HomeMonde Demand Analysis: working notes for Claude

Web app for HomeMonde Lifestyle (home textiles, Jaipur; mostly curtains): React pages (`web/`) on a FastAPI backend (`api/`)
over the analysis package `demand/`. Reads Amazon.in "All Orders" reports plus HomeMonde's own workbooks, cleans them into a
parquet store, and shows demand, forecasts, ML prediction, fabric consumption (metres of each fabric code), outsourced stock,
monthly reports and a Claude analyst. Users are the founder's office; they are not developers. README.md is the user-facing
manual; this file is how the code works and how to change it safely.

History: until 2026-11-25 this was a Streamlit app (`app.py`). It was migrated page by page with exact parity (every table,
metric, caption and download compared against Streamlit; `docs/react-migration-plan.md`), then Streamlit was removed. Comments
that say "app.py ..." describe where logic came from; the file itself is in git history only.

## Run, rebuild, test

```
python -m api                                 # the app at http://127.0.0.1:8600 (run_dashboard.bat does the same, building web/dist first)
cd web && npm run dev                         # live-reloading pages at 127.0.0.1:5173 (proxies /api to 8600)
cd web && npm run build                       # tsc --noEmit + vite build -> web/dist (served by the API); must pass
python -m demand.ingest                       # ingest new files: orders -> weather -> fabric -> outsource -> marketplaces
python -m demand.ingest --refresh-products    # after changing category / attribute rules in ingest.py
python -m demand.ingest --rebuild             # re-read every Amazon file from scratch
python -c "from demand import ai; ai.ensure_database()"   # rebuild data/store/analyst.duckdb after any store change
python -m pytest tests -q                     # all tests (reference snapshots + API, auth, upload)
```

- Python 3.14 locally on Windows 11 (folder is OneDrive-synced), 3.12 on hosted deploys (`.python-version`). Library versions
  are pinned in requirements.txt (the only requirements file); bump locally and there together. Port 8600: 8000 is Splunk here.
- **Restart the API after changing anything under `api/` or `demand/`** (`netstat -ano | grep ":8600.*LISTENING"`, kill the
  PID, `python -m api`). Rebuild web/dist after changing `web/` (or use `npm run dev`).
- Tests: `tests/parity/` compares API output with **reference snapshots** of the Streamlit app (`tests/parity/golden/`,
  gitignored, confidential; captured before Streamlit was removed, so they cannot be re-captured): every metric, table cell and
  text per page under six filter combinations (+ six marketplace picks on Fabric). A change that moves a figure on purpose makes
  a snapshot test fail: confirm the new figure is right, then say so; never "fix" a test by editing a snapshot.
  `tests/test_api_foundations.py`, `tests/test_auth.py` (viewer gate), `tests/test_upload.py` (upload routing, on a temp folder:
  never let a test write to data/).
- Verify UI changes with Playwright screenshots of the real page (`p.chromium.launch(channel="chrome")`, a context with
  `bypass_csp=True` so string waits work under the page's CSP; the main panel scrolls inside `<main>`). Test edge selections,
  not only the default view: one marketplace alone, a marketplace without addresses, an empty filter result. Most past crashes
  were empty frames reaching a chart or `.iloc[0]`.

## Data flow

```
data/raw/*.xlsx (Amazon All Orders)  --ingest.py-->  orders.parquet, products.parquet   (ASIN = product key)
                                     --weather.py--> weather.parquet (Open-Meteo, per state per day), climate_normals.parquet
Fabric Consumption*.xlsx + Old Fabric SKU*.xlsx --fabric.py--> fabric.parquet (+ fabric_manifest.json)
Outsource*.xlsx                      --sourcing.py--> outsource.parquet, outsource_history.parquet (every snapshot kept)
data/raw/SKU Master.xlsx (universal SKU master) --skumaster.py--> sku_universal.parquet; + data/raw/marketplaces/Master SKU Sheet.xlsx
                                     --> sku_master.parquet (every name / ID -> universal SKU), sku_master_old.parquet (older sheet as is)
data/raw/marketplaces/*              --marketplace.py--> marketplace.parquet
everything                           --ai.py-->     analyst.duckdb (read-only SQL for the Claude analyst)
new upload (Data page)               --api/services/ingest_job.py--> the same steps as python -m demand.ingest / marketplace filing
```

- data/raw/ and data/store/ are **committed** so a hosted deploy ships the whole dataset. Workbooks in the project root are
  working copies and are gitignored (`/*.xlsx`); the copies the tool reads live in data/raw/.
- Each loader skips work when its manifest's file signature (size, mtime, name) is unchanged. OneDrive sometimes touches
  mtimes, which re-triggers an ingest; the result is identical, verify with a before/after compare rather than assume.
- SKU mapping page (`api/services/sku_mapping.py`, web `SkuMapping.tsx`): the universal map, lookup of any name / ID, products
  selling under names the master lacks, and checks (pack differences, shared IDs, two-code cells, master vs sheet codes). All
  data loaded, not the filter bar. Analyst tables `sku_universal`, `sku_master`.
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
| `SKU master: code, size rule` | code from the universal SKU master, metres by the sheet's size rule | real |
| `old list: code, no size` / `SKU master: code, no size` | custom size, no rule | real, no metres |
| `not in sheet` | nothing known | `(none)` |

- `FB.INFERRED` lists the estimate sources, `FB.WITH_METRES` the ones carrying metres; use these constants, never the
  string literals, when adding logic. `with_metres()` builds `fabric_key` (code, or UNKNOWN for estimates).
- Main sheet wins over the old list. Old code FAB-0026 is mapped to the sheet's FAB-0025; 3-digit codes are padded
  (FAB-539 -> FAB-0539). Both are recorded in the manifest and shown on the Data page.
- Size rules use sheet rows only and only where the sheet is unanimous; sizes are normalised by `_norm_size`.
- Matching order: ASIN on the sheet, then an exact SKU name (main SKU, then aliases), then `_loose_match` (2026-12-01): the
  same SKU ignoring case/spaces/punctuation (`_sku_key`: sheet '4 FT' = '4FT', Amazon '%-NEW#' decorations), then the Master
  sheet base SKU and its aliases. A loose key counts only when every sheet row with it has the same facts, and is refused when
  the listing's pack size contradicts the row's pieces (left on the size rule, flagged for the business). DK- SKUs are NOT
  matched to their non-DK names: the SKU master gives them their own (Duck Printed) fabric codes, e.g. FAB-0101 vs FAB-0075.
- SKU master route (`_master_route`, 2026-12-09), after the sheet routes: a product the sheet does not list takes the universal
  SKU master's fabric code (via `skumaster.product_universal`: main SKU, then aliases, each as a universal SKU or through
  sku_master.parquet). Pieces = the listing's pack (a '1 Piece' listing merged into a 'Pack of 2' universal SKU still ships one
  piece; the SKU mapping page lists such differences), the master's Pack only where the listing gives none. An old-list code the
  master contradicts is replaced by the master's. Bought in finished (outsource sheet, or master Sourcing = Outsourcing) -> no
  fabric even when the master names a code (its Proqura code then names the bought-in item). Sheet rows are never overridden: on
  2026-12-09 the master agreed with all 4,093 sheet SKUs it also codes. Constants: `FB.CODE_ESTIMATED`, `FB.NO_SIZE`.
- Sourcing (`sourcing.py::product_sourcing`), user's decision 2026-12-10: the SKU master's Sourcing column (`master_sourcing`,
  basis 'SKU master (Sourcing column)') decides for every product the master knows; fabric sheet / old list -> In-house and
  outsource sheet -> Outsourced only for products it lacks; then the SKU-prefix range rule. `sheet_sourcing` keeps the sheets'
  view; disagreements are listed on the Outsourced page (Mapping tab). Fabric: a product on the fabric sheet keeps its metres
  even when the master says Outsourcing (5 products, 35 units on 2026-12-10).
- Outsourced stock (`stock_cover`): if the sales data runs past the outsource sheet's snapshot, Amazon units sold after it are taken
  off (`sold_since_snapshot`; `available_sheet` keeps the sheet figure, `available` = estimate at the last sales date) and cover /
  run-out dates are measured from the last sales date. Other marketplaces are not taken off (not confirmed the sheet serves them).
- `missing_skus()` (the 'SKUs without fabric data' list) counts every marketplace's units: a line sold under a seller SKU that
  is not one of the listing's names counts under its main SKU. Names are built whole (website items may contain ', ').

## Marketplaces (marketplace.py)

Sales pages are **Amazon.in only**; Flipkart, Myntra, Website, Ajio and Blinkit feed the **fabric views only**
(Fabric consumption page incl. the 12-week requirement, Monthly reports fabric datasets, analyst tables `marketplace_sales`,
`fabric_requirement`). Coverage: Amazon Sep 2025 – Nov 2026; Myntra Oct 2025 – Nov 2026 (monthly files), Website Jan 2026 – Nov 2026
(Shopify export Jan–Sep and Nov, order-system report Oct), Flipkart Apr – Nov 2026 (GST sales report Apr–Sep, earn-more report Oct, Nov),
Blinkit Mar – Nov 2026 (Sales Summary Mar–Sep and Nov, Order data Oct: Nov lines take their SKU by item id from it), Ajio Oct – Nov 2026.
Monthly drop folders (e.g. `Nov 2026/`) hold raw exports with buyer details: gitignored; the stored copies are sanitised.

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
- Universal SKU master (`demand/skumaster.py`, "SKU Master*.xlsx" / "SKU_Master*.xlsx", tabs Active SKUs + Non-Active SKUs; the
  business's reference, kept in data/raw/SKU Master.xlsx; a newer copy dropped in `Skumapping/` or the root is copied there on
  ingest by `sync_copy`). One row per listing; facts are per universal SKU. Marketplace ID columns: Amazon / Flipkart / Website /
  Nykaa SKU, Myntra style ID, Blinkit ID, Ajio JioCode. The Bundle Combos tab is read too (bundle SKU = universal SKU, no single
  fabric code: components and their codes kept as text). An ID listed under two universal SKUs is not used for routing
  (manifest `universal.ambiguous_ids`). `combine()` = the universal names first, then names only the older Master SKU Sheet
  knows (channel 'old master sheet', moved onto the universal SKU its group maps to). Myntra lines are matched by seller SKU (the
  stored lines carry no style id).
- SKU route: seller SKU -> base (= universal) SKU via sku_master.parquet -> the Amazon ASIN whose SKUs include the seller SKU, the
  base or any alias of the base (`resolve`); among several, the listing whose pack matches the universal SKU's Pack. A line that
  finds no listing that way tries the older sheet's own group (`load_old_master`), so no link the older sheet made is lost. The
  line then has exactly that listing's fabric facts. Products never sold on Amazon get key `MP:<base SKU>` and a product row from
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

## The app: api/ (FastAPI) + web/ (React)

- `api/store.py` loads the stores once (StoreHolder, background load, `/api/status`; reloads by itself when a store file's
  mtime changes, e.g. after an ingest). `api/filters.py` = the filter bar (D, D_M, MP_M, FILT key). `api/cache.py` = result
  cache keyed on store version + args (bounded, single-flight). `api/services/shared.py` = the shared cached computations.
- One service per page in `api/services/<page>.py` (logic), HTTP in `api/routers/` (`pages.py`, `fabric.py`, `ai.py`,
  `auth.py`, `meta.py`); responses use `api/schemas.py` (Table = columns + rows, Metric = label + formatted value) built with
  `api/tables.py` (`to_table`, `pretty`, `inr`, `csv_response`; timestamps serialised to the millisecond, midnight -> date).
  Displayed strings (metric values, captions) are formatted on the server.
- Every new table the users read gets a CSV download (an endpoint returning `csv_response`, byte-identical to
  `frame.to_csv()`). Monthly datasets go through `api/services/monthly.py::monthly_datasets()` so the Excel workbook picks
  them up automatically.
- Guard every chart, `.iloc[0]` and selection against an empty frame; return `{"empty": True, "message": ...}` (or an info
  field) with the reason instead.
- Key points (`demand/insights.py`) are rule-based and computed from the same frames; keep them in step with page changes.
- Claude: a page service puts the evidence for "Go deeper with Claude" in a private `_brief` key ({key, tables, focus});
  `ai_page.public()` strips it from the response and registers it under `brief_id`, so the brief always sends the exact frames
  of the view on screen. Claude calls (briefs, Forecast 12-week plan, AI suggestion plans, analyst questions) and the Data page
  ingest run as background jobs (`api/jobs.py`: POST starts, GET /api/jobs/{id} polls; ingest is exclusive). demand/ai.py is
  the Claude layer (API or Claude Code backend); plans are saved under data/store/ai_notes/.
- Security: every POST needs header `X-HM-Client: web` (blocks cross-site triggering of paid Claude calls and uploads);
  `APP_PASSWORD` turns on the viewer gate (`api/auth.py`: HMAC-signed session cookie, HttpOnly/SameSite=Strict, slowed
  wrong-password attempts; health/status/auth stay open). Uploads keep the file name only, allowed types, 300 MB cap.
  Security headers + CSP in `api/main.py`. Locally the app binds 127.0.0.1; `HOST`/`PORT` env for hosting.
- web/: Vite + React 19 + TS (strict), TanStack Query / Table (+ virtual), ECharts (`src/charts/EChart.tsx`, palette in
  `src/lib/theme.ts`), react-markdown + remark-gfm (Claude's tables), Tailwind v4 tokens in `src/index.css`. Filters live in
  the URL (`src/api/filters.ts`), page controls via `usePageParam`. Pages are registered in `PAGE_VIEWS` (`src/app/App.tsx`)
  and listed in `src/app/routes.ts`; old `?page=<Title>` links still open the matching page. Charts only where a table would
  not do (time shapes); heatmaps are colour-shaded tables (`HeatTable`). Effects must not return values (`useEffect(() => {
  ...; })`): Chrome's scroll methods now return Promises and React would call one as a cleanup.
- Types: `npm run gen:api` (API must be running) writes `src/api/schema.d.ts`; page data types are hand-written next to pages.

## Hosting

- Memory: ~1.7 GB resting, ~2.3 GB peak (Fabric page). Render blueprint `render.yaml` uses the 4 GB plan (build: pip, npm
  build, analyst DB; start: `uvicorn api.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers`; health
  `/api/health`). Free 512 MB tiers cannot run it. Keep one worker (the data is shared in memory).
- `cfg.setting()` reads the environment (which `.env` feeds locally). Set `APP_PASSWORD` on every hosted copy.

## Rules for working here

- The Anthropic API key lives only in `.env`. Never print, echo or log it; check presence or length only.
- Do not change existing data to make a number look right, and never invent data. When a source lacks something (a size,
  an address, a SKU), show the gap and how the business can fill it.
- Before and after any change to readers or rules, diff the affected store against the committed version
  (`git show HEAD:data/store/x.parquet > tmp`) and confirm only the intended rows moved.
- Commit or push only when the user asks; normally give them the `git add -A / commit / push` commands to run.
- Tests must never write to `data/`: point `cfg` paths at a temp folder (see tests/test_upload.py). Check data/ with
  `git status -- data/` (content-level) rather than file times, which OneDrive and earlier sessions touch.
- Bash tool heredocs mangle backslash escapes (`\b`, `\d`, `\n` in regexes). For patch scripts with regexes, write the
  script with the Write tool and run it from a file; after any scripted edit, check the file parses and grep the regexes.
- Placeholders the business has not confirmed: `PRODUCTION_WEEKS`, `INBOUND_WEEKS`, `OUTSOURCE_LEAD_WEEKS`,
  `OUTSOURCE_REVIEW_WEEKS` in config.py; the meaning of "virtual" stock on the outsource sheet.
