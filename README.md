# HomeMonde Demand Analysis

Analyses historical and continuously updated Amazon.in sales to answer: **which** products sell, **where**,
**when** demand rises or falls, how **season and weather** move it, and which **lifecycle stage** each product is in.

## Run it

```bash
pip install -r requirements.txt
python -m demand.ingest          # reads new report files, rebuilds the store, fetches missing weather
streamlit run app.py             # dashboard at http://localhost:8501
```

## The new app (React + FastAPI, in migration)

The dashboard is being moved from Streamlit to a standalone React frontend (`web/`) with a FastAPI backend (`api/`); the plan
and its progress are in `docs/react-migration-plan.md`. Both apps read the same data and run side by side until every page
has moved; pages not yet moved link to their Streamlit version.

```bash
run_app.bat                      # builds the web app the first time, then serves it at http://127.0.0.1:8600
# or, while developing:
python -m api                    # backend at http://127.0.0.1:8600 (API docs at /api/docs)
cd web && npm install && npm run dev   # frontend with live reload at http://127.0.0.1:5173
```

The new app has no login yet, so it listens on this computer only. It does not use Streamlit (`api/requirements.txt`).

Moved so far, each checked figure for figure against the Streamlit version: Overview, Data, Products, Geography, Trends,
Season & climate, Lifecycle, Most & least ordered, Demand calendar, Forecast & suggestions, Future years (ML) and Fabric
consumption, Outsourced stock and Monthly reports (all tabs and downloads, incl. the Excel workbook). Still in Streamlit: AI suggestions, AI analyst and
uploading new files on the Data page.

## Monthly reports and downloads

Page **Monthly reports** (and the **By month** tab of *Fabric consumption*) works month by month instead of by the sidebar
period: pick a month, or *All months*, and the page shows that month's units, revenue, orders, products and metres of fabric,
the fabric consumption by fabric code and by SKU, and the fabric code × month grid. The download centre previews any
dataset for the month and hands it out as CSV: order lines, sales by SKU / SKU and state / category / state / district / region,
daily units, fabric by code and by SKU, the code × month grid, products sold, and the latest outsourced stock snapshot. One
button downloads an Excel workbook with every dataset on its own sheet (`homemonde_2026-09.xlsx`); the all-months workbook
leaves out the order lines, which are several hundred thousand rows. Sidebar place, category and sourcing filters apply.

## Use it on a phone

The same app has a compact phone layout. A phone-width browser switches to it by itself on the first visit
(`demand/screen_probe`, a tiny component that reports the screen width); the address `…/?view=phone` opens it directly and
`…/?view=desktop` forces the full dashboard on any screen. The phone view is one scrolling page: period and category pickers,
the four headline figures, the daily trend, the key points, then fold-out sections for top sellers, rising and falling SKUs,
regions and states, outsourced stock alerts, the 12-week fabric requirement, the 12-week forecast, a one-question analyst box
and a share card. The share card (also on the desktop **Data** page) shows a QR code of the phone link and the
*Add to Home Screen* steps for Android and iPhone, which give the dashboard its own icon that opens full-screen like an app.

## Deploy it on Render

The repository deploys to [Render](https://render.com) as it stands: `render.yaml` in the root describes the service
and `.python-version` pins Python 3.12 (the version the pinned `requirements.txt` was tested on). Nothing in the app,
its layout or its data is different from the local copy; the same committed `data/` folder is what the hosted app reads.

**Deploy once.** Render dashboard → **New** → **Blueprint** → connect the GitHub account and pick
`Rahuljaiswal014/Demand-Analysis-` (keep it private). Render reads `render.yaml` and asks for the two secrets before it
builds:

| Variable | Value |
| --- | --- |
| `APP_PASSWORD` | every visitor is asked for it once per browser session; recommended, the dashboard holds sales data |
| `ANTHROPIC_API_KEY` | only if the Claude features should work on the hosted copy (pay-as-you-go API credit); leave blank otherwise |

Both can be changed later under the service's **Environment** tab (`demand/config.py` reads them from the environment,
the same names as in `.env`). The first build installs the requirements and takes a few minutes; after that the app is at
`https://homemonde-demand.onrender.com` (or whatever name Render settles on). Every push to `main` redeploys it.

What `render.yaml` sets, in case the service is created by hand from **New → Web Service** instead:

| Setting | Value |
| --- | --- |
| Runtime | Python; version from `.python-version` (3.12) |
| Region | Singapore (closest to India) |
| Build command | `pip install -r requirements.txt` |
| Start command | `streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true` |
| Health check path | `/_stcore/health` |
| Plan | `2c-4g` (4 GB memory, legacy name "Pro"); see below |
| Environment | `APP_PASSWORD`, `ANTHROPIC_API_KEY`, `AI_BACKEND=api`, `PYTHONUNBUFFERED=1` |

**Which plan.** Memory is what decides it. Measured with every page loaded in turn: 1.7 GB resting, 2.3 GB at the
highest moment (the Fabric consumption page). Render restarts a service that goes over its plan's memory, so the plan must
hold the peak:

| Plan | Memory | Fits? |
| --- | --- | --- |
| `free`, `0.5c-512mb` | 512 MB | no: the order store alone does not fit |
| `1c-2g` ("Standard") | 2 GB | below the measured peak; expect restarts on the heaviest pages |
| `2c-4g` ("Pro") | 4 GB | yes, with room for two or three people at once |

Render's instance pricing is on [render.com/pricing](https://render.com/pricing). To try a smaller plan anyway, change
`plan:` in `render.yaml` and push, or change it under the service's **Settings**; if the log shows the service being
killed and restarted, that is the memory limit.

**Refresh the data.** Same routine as below for Community Cloud: ingest locally, commit `data/store` and `data/raw`, push;
the build step rebuilds the analyst database for the new data. Render's disk is wiped on every deploy and restart, so an upload on the hosted
**Data** page lasts only until then; the push is what makes it permanent.

**Reading the logs.** The service's **Logs** tab shows Streamlit's output live. "Out of memory" or an unexpected restart
means the plan is too small for the page that was open; a build failure almost always means a requirement failed to
install, and the line above the failure names it.

## Deploy it on Streamlit Community Cloud

The repository deploys as it stands, with the same dataset the local dashboard reads: the cleaned store in
`data/store/` (parquet files) and the source workbooks in `data/raw/` are committed. The analyst database
(`data/store/analyst.duckdb`) is not: it is over GitHub's 100 MB file limit and is rebuilt from the parquet files.
Working copies of the workbooks in the project root are not (see `.gitignore`), so nothing is stored twice.

**Deploy once.** In the [Community Cloud workspace](https://share.streamlit.io) → **Create app** → **Yup, I have an app**:

| Setting | Value |
| --- | --- |
| Repository | `Rahuljaiswal014/Demand-Analysis-` (keep it **private**: it holds sales data; a private repository makes a private app) |
| Branch | `main` |
| Main file path | `app.py` |
| Python version (Advanced settings) | `3.12`: `requirements.txt` is pinned to versions with 3.12 Linux wheels, and the app has been run on 3.12 against those pins |
| Secrets (Advanced settings) | paste from `.streamlit/secrets.example.toml`; at least `APP_PASSWORD` |

Secrets are read from Streamlit's secrets store when hosted and from `.env` when the app runs locally:

```toml
APP_PASSWORD = "..."            # every visitor is asked for it once per browser session; recommended, the dashboard holds sales data
ANTHROPIC_API_KEY = "sk-ant-..."  # only if the Claude features should work on the hosted copy (pay-as-you-go API credit)
```

`AI_BACKEND` can be set the same way; `auto` on a server resolves to the API, since the `claude` CLI is not installed there.
The **Data** page shows which route is active and whether the key was found. Viewers: the free tier allows one private
app; share it by inviting e-mail addresses from the app's **Share** menu. The app sleeps after 12 hours without visitors
and any viewer can wake it.

**Refresh the data.** The hosted app reads only what is in git, so a new month goes in locally and is pushed:

```bash
python -m demand.ingest            # new All Orders report in data/raw/, updated fabric or outsource sheet
python -m demand.sql "SELECT 1"    # rebuilds the local data/store/analyst.duckdb for the new data (not committed)
git add data/store data/raw
git commit -m "Data to <month>"
git push                           # Community Cloud redeploys from main within a minute or two
```

An upload on the hosted **Data** page works, but lasts only until the app next restarts; the push is what makes it permanent.
The analyst database is not in git (it passed GitHub's 100 MB file limit in November 2026). It carries a signature of the parquet
files it was built from and is rebuilt whenever it is missing or out of date: on Render at build, on Community Cloud on the
first AI analyst question after a deploy, which then takes about a minute longer.

**Resources.** Community Cloud gives an app 2.7 GB of memory. The base tables are held once per server
(`st.cache_resource` in `app.py`; every page reads them without copying) and each run starts by releasing the previous run's
memory. Measured on Python 3.12 with the pinned requirements, loading every page in turn from fresh browser sessions: 0.6 GB
after the first page, 1.7 GB resting after sixteen page loads, 2.3 GB at the highest moment (the Fabric consumption page is the
heaviest, about 0.5 GB on top of the rest). That fits one or two people using it at the same time; if the app ever shows
"over its resource limits", reboot it from **Manage app** and check in the logs which page was open.

Two things that make a deploy answer 404, both already handled here: the entry point above must be exactly
`app.py` in the repository root, and `.streamlit/config.toml` must not pin `server.address` to `localhost`,
which would stop the server from answering anything but this machine.

**Claude features, two routes** (`AI_BACKEND` in `.env`: `auto` (default), `claude_code`, or `api`):

- `claude_code` - free with a Claude Pro/Max subscription. The dashboard calls the Claude Code CLI installed on this computer
  (`claude -p`), which runs on your subscription login. No API bill. Works only on a machine where `claude` is installed and
  logged in, shares your subscription usage limits, and takes 20-90 s per answer. The API key is deliberately kept out of that
  process so the subscription is what gets used. For the analyst chat, Claude Code may run exactly one command,
  `python -m demand.sql "<SELECT ...>"`, against a read-only database file (`data/store/analyst.duckdb`).
- `api` - the Anthropic API with `ANTHROPIC_API_KEY` in `.env` (copy `.env.example`). Pay-as-you-go with prepaid credit from
  console.anthropic.com; a subscription does not fund it. Right for a server or a team. Roughly USD 0.10-0.50 per click on
  `claude-opus-5`; `CLAUDE_MODEL` in `demand/config.py` can be set to `claude-sonnet-5` for ~40% of that.
- `auto` uses `claude_code` when the CLI is found, otherwise `api`. The **Data** page shows which route is active.

**Fabric consumption** (`demand/fabric.py`, page "Fabric consumption"). Reads HomeMonde's manufacturing sheet
`Fabric Consumption*.xlsx` (project root or `data/raw`; one row per SKU with fabric code, type, family, product type, colour,
size, metres per piece and pieces per SKU) into `data/store/fabric.parquet`, refreshed by `python -m demand.ingest` whenever the
file changes (a workbook open in Excel is fine). Joined to products by ASIN first (79% of units), then by SKU. Products the sheet
does not list get metres from the sheet's own size rule where it is unambiguous - curtain metres per piece depend on length only
(5 ft 1.74 m ... 10 ft 3.28 m), cushion / pillow / bolster metres on cover size - and are flagged **inferred, fabric code unknown**;
outsourced (bought-in) products are excluded, see below. 91.6% of units carry a metres
figure.

A second workbook, the **old fabric SKU list** (`Old Fabric SKU*.xlsx` in `data/raw`: SKU, product name, fabric code; no sizes
or metres), fills older SKUs the main sheet does not carry. Rules: the main sheet always wins where both list a SKU; an old code
that the sheet has consistently renumbered (every shared SKU says old X = sheet Y) is read as Y on the old-list rows too, so one
fabric is not split across two codes; codes written with fewer digits are read as four-digit codes (`FAB-539` → `FAB-0539`).
Old-list products get their fabric code from the list and their metres from the sheet's size rule (curtains by length and pack,
bedsheets by the W x H in the SKU, one piece), flagged `old list: code, size rule` and booked under their code in every table;
a custom-size product whose metres no rule gives is `old list: code, no size`. Both still appear on *SKUs without fabric data*
so exact metres can be added to the main sheet later. The **Data** page shows what the list added, any renumbering and any
padded codes. Every table shows the source, so sheet figures are never silently mixed with inferred ones. The page gives metres by
fabric code / type / family / product type / month / place, a 12-week requirement per fabric code from the product-level forecast
(baseline and festive scenario), a 12-month long-range view from the ML prediction, a lookup per code, and the list of products
missing from the sheet (download it, add them to the sheet, re-ingest). The analyst can query `product_fabric`, `fabric_sheet` and
`fabric_requirement`; the AI suggestions page has a "Fabric purchase plan".

**Fabric consumption by marketplace** (`demand/marketplace.py`). The sales pages of the tool read Amazon.in alone; the fabric views
also take in the other marketplaces. Put each marketplace's monthly sales export and the **Master SKU Sheet** workbook in
`data/raw/marketplaces/` and run `python -m demand.ingest` (or upload them on the **Data** page, which files them there). The tool
recognises an export by its columns, whatever the file is called:

| Marketplace | Formats read | Loaded now |
|---|---|---|
| Flipkart | GST **Sales Report** (monthly tax report: one row per sale / cancellation / return event, with delivery state and PIN); `earn_more_report` (SKU x day x location) | Apr–Sep 2026 (GST report), Oct 2026 (earn more) |
| Myntra | Seller Orders Report CSV (one line per unit) | Oct 2025 – Oct 2026, one file per month |
| Website | Shopify **orders export** (one row per line item); the order system's Website Sales Report | Jan–Sep 2026 (Shopify), Oct 2026 (order report) |
| Ajio | DropShipOrderReports | Oct 2026 |
| Blinkit | Sales Summary (no SKU) / Order data (with a `Skus` column) | Mar–Sep 2026 (Sales Summary), Oct 2026 (Order data) |

One marketplace's files must not cover the same orders twice; the Data page lists every file with its date range. A line repeated
inside one export (Myntra's August report has one) counts once. An Amazon All Orders report dropped there is pointed to
`data/raw/`. Rules, the same for every marketplace:

- **Demand units** = units ordered minus units cancelled; returned units stay in (the goods were made and shipped), as on Amazon.
  Flipkart's earn-more export is aggregated per SKU x day x location, so its lines carry gross, cancelled and returned units; its
  GST report is netted per order item (Sale events minus Cancellation events; returns = Return minus Return Cancellation) and dated
  by the order date; a return of a sale invoiced before the report's first month stays as a return-only line with 0 units. Myntra
  has one line per unit (`F` = cancelled, `RTO` = shipped and returned). Website: in the Shopify export an order is cancelled when
  *Cancelled at* is set and returned on a courier RTO tag, a refund or a restocked line; order-level fields sit on the order's first
  row and are carried to its other rows; the line *test for store credits* is not a product and is dropped; line price is per unit.
  In the order system's report, "Discount for product" lines are order-level discounts and are dropped, and `PRICE` is per unit.
  Ajio is Order Qty minus Cancelled Qty.
- **Seller SKU → base SKU** through the Master sheet (its Amazon / Flipkart / Myntra / Shopify tabs, the Base tab and the
  old → new base SKU list on Ready Inventory). A seller SKU the sheet does not know is used as it is (`not in master`; the Data page
  lists them). Where the sheet gives one alias two bases the first tab's wins, and the Data page says how many.
- **Base SKU → product**: the line is tied to the Amazon listing that sells the same product (its seller SKU, base SKU or any alias
  of the base being an Amazon SKU in the order history), so it gets exactly the fabric facts that listing already has - one product,
  the same metres whichever marketplace sold it. Products never sold on Amazon get a key of their own (`MP:<base SKU>`), a product
  row built from the report (name, SKU, the marketplace's category word, curtain length and pack size from the name and SKU) and go
  through the same fabric rules (sheet by SKU, old list, size rule, outsourced, not in sheet).
- **Blinkit** knows HomeMonde's products by its own item id and UPC. Its **Order data** export (`October BLinkit Order data 2.xlsx`
  style, with a `Skus` column) carries the HomeMonde SKU per item, and those lines go the normal SKU route like any other
  marketplace. Blinkit's Item Id is its stable product key, so a **Sales Summary** line (no SKU column) takes the SKU that the
  Order data gives the same Item Id (`item id -> SKU (marketplace order data)`; checked: one SKU per Item Id, same UPC in both
  files). Only an Item Id no Order data has seen falls back to the item table. Without any Order data, a Sales Summary export only names the item ("Homemonde Blackout Door Curtain
  (Polyester, Beige)") with no size or pack; such lines are keyed by item id and read through an item table,
  `data/reference/marketplace_items.csv` (one row per item: id, UPC, name, category, sheet product, size, pieces, basis, optional
  base SKU), which the tool keeps up to date and pre-fills from the name where the name supports it; metres then follow the fabric
  sheet's size rule and are flagged `item: size rule` (fabric code unknown). Prefer the Order data export: October's real SKUs showed
  that item names alone can mislead (two "Door" curtains are 9 ft, a "Window" one 6 ft). The same table catches the website lines
  without a SKU the Master or fabric sheet knows (28 items, about 250 units); a name that states two lengths (*7 Ft* and a code
  ending *4.5FT*) is left without a size, and *size not on the fabric sheet* marks a size the sheet has no rule for.
- **Privacy**: the website exports and Flipkart's GST report carry buyer names, phones, e-mails and street addresses. The copy kept
  in `data/raw/marketplaces/` is written without them (`marketplace.sanitise`, also used by the Data page uploader): the Shopify export
  keeps only order, line-item and delivery city / PIN / state columns. The drop folders as received (`sales reports*/`,
  `Website Orders/`, `myntra order data/`) are ignored by git.

On the **Fabric consumption** page a *Marketplaces* picker at the top chooses which marketplaces every figure covers (all by
default), and the **By marketplace** tab gives metres, coverage and codes per marketplace, fabric code x marketplace, the type and
category mix, the month x marketplace grid and how each marketplace's SKUs were matched. **Monthly reports** and the *By month* tab
include the marketplaces in the fabric datasets (plus "Fabric by marketplace" and "Fabric by fabric code and marketplace"); the sales
datasets stay Amazon.in. The 12-week **requirement** covers the marketplaces picked: each is forecast on its own history (pooled, a
marketplace whose reports start later would read as sudden growth) and the metres are added up, with a festive column per
marketplace; a marketplace with under 16 complete weeks of reports (Ajio for now) is named as not forecast. The
long-range ML view rests on the Amazon history. The analyst can query `marketplace_sales`, `sku_master` and `fabric_requirement`
(all marketplaces).

**Sourcing and outsourced stock** (`demand/sourcing.py`, page "Outsourced stock"). Reads `Outsource*.xlsx` (project root or
`data/raw`; columns Item sku, Ready stock, Virtual quantities) into `data/store/outsource.parquet`; every changed sheet is also
appended to `data/store/outsource_history.parquet`, dated by the file's modified time, so stock movement builds up over time.
- **Mapping**: sheet SKU -> Amazon listing by exact SKU, then ignoring punctuation and case (`HMCF-60x90-BLK_MRN` = `HMCF-60X90-BLK&MRN`).
  Of 420 SKUs: 281 exact, 27 by punctuation, 112 never sold in the data.
- **Sourcing of every product**: In-house (on the fabric sheet), Outsourced (on the outsource sheet), otherwise inherited from
  its SKU range when all classified products of that range agree (flagged "by range"), else Unclassified. It is a sidebar filter,
  so every page can be viewed for in-house or outsourced products only. Outsourced = 7.4% of units (mattress protectors, rugs,
  throws, comforters, sofa covers almost entirely; cushion covers 44%).
- **Fabric correction**: outsourced products consume no in-house fabric and are no longer given metres by the size rule.
- **Stock against demand**: per SKU the product-level forecast from the snapshot date on gives weeks of cover, run-out date, a
  status (Out of stock / Critical / Reorder now / Healthy / Overstock / Idle stock / Inactive) and a reorder quantity. Where a
  product stopped selling before the data ends while still selling well (stock-out suspected), its last selling rate replaces
  the collapsed forecast (column `demand_basis`).
- **Assumptions to confirm** (`demand/config.py`): `OUTSOURCE_AVAILABLE` = `max` (virtual is read as the quantity available to
  sell and already includes ready stock; use `sum` if it is extra), `OUTSOURCE_LEAD_WEEKS` = 4, `OUTSOURCE_REVIEW_WEEKS` = 8.
  The sheet does not include stock already at Amazon fulfilment centres.
The analyst can query `product_sourcing` and `outsource_stock`; the AI suggestions page has an "Outsourced stock plan".

**AI suggestions page.** Four plans, each written by Claude from a curated evidence set (`demand/plays.py`) in a fixed format
(action table with product, place, date, evidence and confidence, then reasoning, what would change the plan, and what is not
recommended): this week's priorities, the festive stock plan, a plan for any region / state / district, and a verdict on any SKU.
Plans are saved under `data/store/ai_notes/` with their timestamp, can be regenerated and downloaded, and show the evidence
Claude was given. "Order by" dates use `PRODUCTION_WEEKS` and `INBOUND_WEEKS` in `demand/config.py`: **set these to your real
lead times**, the defaults (8 and 2) are placeholders.

**AI analyst page.** Starter questions, live display of each query as it runs, answer-first replies that name products by
HomeMonde SKU, the rows behind the last query, three suggested follow-up questions as buttons, optional scoping to the sidebar
filters, chat download. On the subscription route an answer takes roughly 20 seconds to 2 minutes, a plan 1 to 5 minutes.

Independent of both, every page carries a **Key points** card and the forecast page an **Action list** from `demand/insights.py`:
rule-based, free, instant, no AI. Everything else in the tool works with no key and no subscription.

## Light / dark mode

The ⋮ menu (top right) has **System / Light / Dark** at the top. Both themes are defined in `.streamlit/config.toml`
(`[theme.light]`, `[theme.dark]`), the page styling follows the choice instantly, and the charts pick up the matching palette on
the next rerun (any click, or press **R**). The choice is remembered per browser.

## Monthly update

Download **All Orders** from Seller Central for the new month (the native `.txt` is fine, so is `.xlsx`/`.csv`), then
either upload it on the dashboard's **Data** page or drop it into `data/raw/` and run `python -m demand.ingest`.
Files already ingested are skipped. Re-downloading an old month is safe and useful: rows are keyed on
order id + order item id + SKU and the most recently updated version wins, so late cancellations are picked up.

For the other marketplaces, upload the month's Flipkart / Myntra / website / Ajio / Blinkit exports (and a new Master SKU sheet
when it changed) on the Data page, which files a copy without buyer details under `data/raw/marketplaces/`, or run
`python -c "from demand import marketplace as MP; from pathlib import Path; MP.sanitise(Path('<file>'), Path('data/raw/marketplaces'))"`
for each file and then `python -m demand.ingest`. A month re-exported in the same format replaces the earlier copy of the same
lines; do not load the same month in two formats (for example Flipkart's GST report and its earn-more report for one month).

## How the data is cleaned (`demand/ingest.py`)

| Issue in the raw report | Handling |
|---|---|
| Timestamps are UTC, the business runs on IST | converted to Asia/Kolkata before any day/week/month cut |
| Cancelled lines (qty 0, no price) | kept in the store, flagged, excluded from demand |
| `Non-Amazon` rows (MCF: bulk transfers to Jaipur, website orders) | flagged `is_amazon = False`, excluded from demand |
| One listing sold under several SKU aliases (`…%-OOS`, `-NEW`, `-S2`) | **ASIN is the product key**; SKUs listed on the product |
| No category column | title rules + HomeMonde's own SKU stems (`PREFIX_CATEGORY`), audited against each other; curtain length / type / pack size parsed from title with the SKU code as second source (Amazon cuts titles at ~150 characters) |
| 215 spellings of state names | canonical list → aliases → fuzzy match → majority state of the PIN prefix |
| Zero-priced shipped lines (replacements) | counted as units, ignored for price |

**Sept-25 added (2026-09-21).** New sheet `Sept-25`: 35,516 rows, 42,716 units in sheet, 42,023 demand units after removing 693
non-Amazon units; other sheets unchanged row for row. History is now a full year. A workbook that is open in Excel is read through a
temporary copy (`ingest._copy_locked`).

**Audit (2026-09-21).** The workbook was re-read cell by cell with a second library and reconciled to the store: rows, units and
revenue match in every month with zero difference (the Data page shows the reconciliation). State names disagree with the PIN
code on 0.4% of rows, all genuine border cases (Chandigarh/Punjab, Puducherry/Tamil Nadu). `data/reference/listing_length_conflicts.csv`
lists 12 listings whose title and SKU code state different curtain lengths; those need fixing at source.

Not in the report, so not in the tool yet: **customer returns** (figures are gross) and **inventory**.

## The analytics (`demand/analytics.py`)

- **Demand calendar** (`predict.demand_calendar`): for All India, a region, a state or a district, the top categories or SKUs of
  every month: actual months from the orders, future months from the ML model. The model predicts state x category; a district
  gets its historical share of its state (category by category), and SKUs get their last-12-week share of their category
  (only SKUs sold in the last 28 days).
- **Districts** (`geo.add_district`): every order's district comes from its PIN code via the India Post directory
  (`data/reference/pin_district.csv`, 19,100 PINs). Buyer-typed city names (9,500 spellings) are not used. Checked on this data:
  98.8% of rows match the directory exactly and the directory's state agrees with the order's state 99.93% of the time; the 1.2%
  of newer PINs take the district of neighbouring PINs. The report holds city, state and PIN only, no street addresses.
- **Most & least ordered** (`rank_cells`, `item_peaks`): for SKU / design family / category, the top and bottom sellers in every
  cell of *month, week, date, season, temperature band or rain band* x *All India, region or state*. Every order line is tagged
  with the weather of that day in the buyer's state, so "what sells when it is above 36 C in the North" is a direct lookup.
  Rank by **units**, or by **over-index (lift)**: on raw units the national best-seller wins almost everywhere, while lift shows
  what is distinctively strong or weak in a place or climate. An item only competes in periods between its first and last sale.
  "SKU (aliases merged)" rolls alias SKUs (`...%-OOS`, `-NEW`, `%-8EYT`) into the listing's main SKU; raw SKU is available too,
  but a raw SKU can look dead when its sales simply moved to an alias.
- **Forecast** (`demand/forecast.py`): 4-16 weeks ahead at total / category / region / curtain type / SKU level. Baseline is
  damped-trend exponential smoothing with an 80% band; thin series get their recent share of the total. A separate **festive
  scenario** reuses the 2025 uplift at the same distance from Diwali (dates come from `events.csv`). Backtest from four past
  dates: about 14% weekly error for the total, 18% by category, and about 70% weekly (47% on 8-week totals) across all products,
  because most products sell a few units a week. Plan SKUs on multi-week totals and trust the top sellers' forecasts most.
- **Future years (ML)** (`demand/predict.py`): monthly prediction to Dec 2028 by region x category. History is one year (Sep-25 to
  Aug-26): every calendar month seen once, none repeated, so "same month last year" is one number with trend, season and festival
  mixed together. The model therefore learns *why* demand moves instead of *when*: a
  gradient-boosted model of weekly state x category units on temperature, rain, humidity and weeks-to-Diwali (~20k rows, 36
  states living through different weather in the same weeks). Future months are predicted from climate normals and the
  festival calendar in `events.csv`. **Growth is an input, not an output**: year-on-year growth cannot be measured in under
  12 months. Validation (after Sep-25 was added): holding out 4-week blocks across the year, the model removes 23-37% of a flat
  average's error; holding out the last 12 weeks it errs 14.7% by week against 17.0% for the flat average (11.0% vs 14.9% by
  region x month). Before September was added it had no edge on that second test, because it had never seen monsoon-season demand.
  So: a real but modest edge, theoretical beyond ~6 months, and due another upgrade once Sep-Nov 2026 actuals are in (first repeated
  months, first measurable year-on-year growth). The festive window is 5 weeks before to 4 weeks after the Diwali week: in 2025 the
  sale opened on 22 Sep, four weeks before Diwali week. Climate normals come from
  `python -m demand.weather` (10-year, resumable; the free API has an hourly quota). Until they are downloaded the model uses
  last year's actual weather as the normal year.
- **AI suggestions**: Claude reads the forecast, lifecycle, regional over-index and climate sensitivity and writes a 12-week
  action list (stock up, regional placement, climate timing, slow movers, risks).
- **Trends** use complete Monday–Sunday weeks only. Direction = log-linear slope over the last 8 weeks with a t-test.
- **Demand events** = days ≥40% off a weekday-adjusted 4-week rolling median, merged into spikes/slumps.
- **Season**: units/day by month and by Indian season as an index (100 = the group's own average). With under
  12 months of history this is one observation of the cycle, not a confirmed pattern. It firms up after Oct 2026.
- **Weather sensitivity**: two-way fixed-effects regression of log weekly units on temperature, rain and humidity
  across the larger states. State effects remove "big states buy more"; week effects remove national events
  (festive sales, Prime Day). The estimate is identified from states being hotter/wetter than *each other* in the
  same week, so it does not need multiple years. Weather comes from the Open-Meteo archive, one point per state
  (`demand/geo.py`). Open-Meteo's free tier is non-commercial; buy their plan or swap the source for production.
- **Lifecycle**: Launch / Growth / Mature / Decline / Dormant / Sporadic. Growth and decline are judged on the
  product's *share of its category*, so a seasonal dip in the whole category does not mark everything as declining.
  Thresholds are in `demand/config.py`. Products already selling when the data begins (1 Sep 2025) have an unknown true launch date.
- **Stock-out suspicion**: steady sellers with a ≥7-day zero-sales gap that later resumed. This is a stand-in until
  FBA inventory history is loaded. Without it a "decline" can be a supply problem, not demand.

## The AI layer (`demand/ai.py`)

Claude (`claude-opus-5`) gets a read-only, in-memory DuckDB copy of the store (file and network access disabled)
and one tool, `run_sql`. It answers questions by querying, and the chat shows every query it ran. The page-level
"Explain" buttons send the tables already on screen for a narrative read-out.

## Layout

```
app.py                  Streamlit dashboard
demand/ingest.py        report files -> data/store/orders.parquet + products.parquet
demand/geo.py           state normalisation, regions, weather coordinates
demand/weather.py       Open-Meteo daily weather per state -> weather.parquet
demand/analytics.py     products, rankings, geography, trends, climate, lifecycle
demand/forecast.py      weekly forecast, festive scenario, backtest
demand/predict.py       ML long-range prediction by region / category / month, validation, learned drivers, written outlook
demand/ai.py            Claude analyst (API or Claude Code backend)
demand/sql.py           the one read-only query command the Claude Code backend may run
demand/insights.py      rule-based key points and action list (no AI)
demand/plays.py         evidence tables and goals for the five AI suggestion plans
demand/fabric.py        fabric sheet loader, product join, metres consumed, fabric requirement
demand/sourcing.py      outsource sheet loader, SKU mapping, in-house / outsourced classification, stock cover and reorder
demand/marketplace.py   other marketplaces' sales exports + Master SKU sheet -> marketplace.parquet, join to products for fabric by marketplace
demand/config.py        paths and thresholds
data/raw/               drop new Amazon reports here; data/raw/marketplaces/ for the other marketplaces and the Master SKU sheet
data/reference/marketplace_items.csv   base SKU for items a marketplace report names without a SKU (Blinkit): fill in by hand
data/reference/events.csv   festival / sale calendar shown on charts (edit freely)
```

## Next steps

1. **FBA inventory history** (Inventory Ledger, daily, by ASIN) → replace the stock-out heuristic with real in-stock
   days and correct demand for lost sales.
2. Returns report → net demand and return rates.
3. Amazon sale-event dates in `events.csv`, so spikes are labelled rather than just detected.
4. After Oct-Nov 2026 is ingested, the festive uplift has two observations and yearly seasonality can enter the forecast.
