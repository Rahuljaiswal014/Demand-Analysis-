# HomeMonde Demand Intelligence: migration plan, Streamlit to React + FastAPI

Status: **approved 2026-11-24**, with the decisions in section 9.

| Phase | Status |
|---|---|
| 0. Foundations | done 2026-11-24: api/ skeleton (store, filters, cache, shared services, meta/status), web/ shell, parity capture + compare, foundation tests |
| 1. Overview + Data (read-only) | done 2026-11-24: parity 7/7 (Overview x 6 filter combinations, Data: 4 KPIs, all texts, 5 tables cell for cell) |
| 2. Sales analytics | done 2026-11-24: Products, Geography, Trends, Season & climate, Lifecycle, Most & least ordered, Demand calendar; parity 42/42. Heatmaps shown as colour-shaded tables; charts that only repeated a table dropped (numbers kept in tables) |
| 3. Forecasting & ML | done 2026-11-24: Forecast & suggestions (incl. backtest on demand), Future years (ML) (prediction, drivers, validation on demand, outlook, CSV); parity 12/12 + forecast tables at Category / SKU / Region levels identical. Claude buttons follow in phase 7 |
| 4. Fabric consumption | done 2026-11-24: all 10 tabs, marketplace picker, every download. Parity: 12 filter/marketplace cases (every table, metric, note and message); 16 page-control cases run live against Streamlit (other code, the three series with filters and orders, horizons 4/8/16, place levels, All months / older months, missing-SKU filters, one and two marketplaces) incl. the data behind every chart; 86 downloads identical byte for byte. Shared month datasets in `api/services/monthly.py` (reused in phase 6) |
| 5. Outsourced stock | done 2026-11-24: all 6 tabs, both downloads. Parity 6/6 filter cases (every table, metric, subheader, caption); downloads identical byte for byte (no filter and a category filter). Timestamps now serialised to the millisecond like Streamlit. Claude stock brief follows in phase 7 |
| 6. Monthly reports | done 2026-11-24: month picker, download centre (16 datasets: first 500 rows on screen, CSV each, one Excel workbook), fabric month block (shared with the Fabric page). Parity 6/6 filter cases; live for the latest month, Feb 2026 and All months: all 16 datasets on screen and as CSV byte for byte, the workbook cell for cell on every sheet (an .xlsx carries its save time, so raw bytes always differ), fabric files byte for byte |
| 7. AI | done 2026-11-25: 'Go deeper with Claude' on 10 pages, Forecast 12-week plan, AI suggestions (6 saved plans, evidence, .md), AI analyst (live queries, rows, follow-ups, scope to filters, download, new conversation); Claude calls run as background jobs. Parity 25/25: the Claude functions recorded in both apps, every evidence table cell for cell and every instruction identical (10 briefs x 2 filter sets, forecast plan x 2, 6 plans, analyst scope). Real end-to-end: a brief (63 s) and an analyst question (28 s) through the app |
| 8. Data upload | done 2026-11-25: upload + ingest as an exclusive job with live log, the same routing as Streamlit (Amazon -> ingest + weather; Master SKU sheet -> filed; marketplace export -> sanitised, buyer details removed); file name only, allowed types, size cap; tested on a temp folder |
| 9. Cut-over | done 2026-11-25: viewer gate (APP_PASSWORD) carried over; Streamlit removed (app.py, phone probe, .streamlit, devcontainer, Streamlit requirements, Streamlit-driven tests); one requirements.txt; run_dashboard.bat and render.yaml start the new app. The reference snapshots of the Streamlit app stay as regression tests |
Scope: application development and code migration only. Deployment and hosting are out of scope.

---

## 1. Where the application stands today

**Size and shape**

| Part | What it is | Size |
|---|---|---|
| `demand/` (13 modules) | All business logic: cleaning, analytics, forecast, ML, fabric, sourcing, marketplaces, insights, AI | 4,261 lines |
| `app.py` | The Streamlit UI **and** each page's assembly logic (filtering, joins, per-page tables, captions) | 2,477 lines, 16 pages + phone view |
| `data/raw/`, `data/store/` | Source reports (confidential) and the cleaned parquet store | 493k Amazon order lines, 178k marketplace lines |
| `data/reference/` | Events calendar, PIN → district, marketplace item table | hand-maintained |

**The key finding:** `demand/` is already independent of Streamlit. The only Streamlit reference is an optional, guarded
secrets lookup in `demand/config.py`. Every analytical function (forecast, ML prediction, lifecycle, fabric, sourcing,
marketplace join, rule-based insights, Claude analyst) can be called from FastAPI unchanged. **The migration work is `app.py`**:
about 2,500 lines that mix page calculations with UI calls, and must be split into a service layer (Python) and a UI (React).

**Measured runtime profile (this machine)**
- Loading the store and adding weather context: ~11 s and ~730 MB; the running Streamlit app rests at ~1.7 GB, ~2.3 GB peak
  on the Fabric page. The new backend must load once and share the tables across requests, as `st.cache_resource` does now.
- Heavy computations (product-level forecasts, ML training, fabric requirement per marketplace) take seconds to tens of
  seconds on first call and are cached today by store-file time plus the sidebar filter tuple.

**Environment:** Node 24, npm 11, pnpm 11, FastAPI 0.141, uvicorn 0.52, pydantic 2.13 are already installed.

### Feature inventory (everything that must survive)

| Area | Pages / features today |
|---|---|
| Global | Password gate (`APP_PASSWORD`), light/dark theme, sidebar filters (period, category, region, state, district with state cascade, sourcing), deep links `?page=&tab=`, phone view with QR share card, rule-based **Key points** on every page, "Ask Claude" brief on most pages |
| Sales analytics | Overview (6 KPIs, units per day with events and 7-day mean, category, region), Products (5 levels, concentration/pareto, movers, drill-down), Geography (states, cities, districts, over/under-index by category / curtain type / length), Trends (indexed or units, weekday pattern, direction, detected events), Season & climate (seasonal shape, Indian seasons, temperature bands, weather sensitivity, state explorer), Lifecycle (stages, share, sales curves), Most & least ordered (4 item levels x 6 contexts x 4 scopes, units or lift, cell drill-down, item peaks), Demand calendar (actual vs predicted top sellers per month per place) |
| Forecasting & ML | Forecast & suggestions (5 levels, horizon, festive scenario, optional rolling backtest, action list, Claude 12-week plan), Future years (ML) (until 2027/2028, scenario, growth, by region / year / season, region x category, learned drivers in 3 tabs, written outlook, validation, CSV) |
| Fabric | 10 tabs: by fabric code (+ lookup), by marketplace (pills, coverage, per-marketplace CSVs, items without SKU, heatmaps, month grid, SKU matching), type & family, over time (all codes, filters, search, sort), 12-week requirement per marketplace, long range (ML), by place, coverage & sheet, SKUs without fabric data (priorities, filters, CSV/TXT), by month |
| Outsourced stock | 6 tabs: stock health, reorder list, overstock & idle, ready vs virtual, in-house vs outsourced, mapping & sheet; stock change between snapshots |
| AI | AI analyst (chat, live query progress, rows behind the answer, follow-up buttons, scope to filters, chat download; Claude Code or API backend), AI suggestions (6 saved plans with evidence and markdown download) |
| Reports & data | Monthly reports (month picker, ~14 datasets, CSV each, one Excel workbook), Data (store stats, sheet / list / marketplace status, file list, SKU matching, reconciliation, lines per month and file, weather coverage, upload and ingest of any supported report with PII removal) |

The full per-page checklist used for sign-off is in the appendix.

---

## 2. Target architecture

```
React + TypeScript (web/)                     FastAPI (api/)                              Existing Python (demand/)
--------------------------------              ------------------------------------        -------------------------
Pages, charts, tables, filters   --HTTPS-->   Routers (one per area)                       analytics, forecast, predict,
TanStack Query (cache, retries)  <--JSON---   Pydantic request / response models    -->    fabric, sourcing, marketplace,
Typed client generated from                   Services = page assembly logic               insights, plays, ai, ingest ...
the OpenAPI schema                            moved out of app.py                          (unchanged, imported as is)
                                              Store: loads parquet once, shared,
                                              reloads when the files change
                                              Cache: per (store version, filters)
                                              Jobs: ingest, AI plans (background)
                                              SSE: AI analyst progress
```

### Principles
1. **Business logic is not rewritten.** `demand/` stays the single source of truth. New Python code only assembles what
   `app.py` assembles today, moved verbatim into service functions first, tidied later.
2. **The server computes, the browser renders.** Aggregation, filtering and joins stay in pandas on the server. The browser
   never receives order-level data except paginated tables and downloads, which keeps the numbers identical and payloads small.
3. **Streamlit stays as the frozen reference** until the React version passes parity on every page. Both run side by side.
4. **No data file changes.** Raw reports, the store and reference files are only read. Ingest stays exactly as today.

### Repository layout (additions only)

```
api/
  main.py              app factory, lifespan (load store), middleware (gzip, security headers, CORS for dev)
  settings.py          reads the same settings as demand/config.py (.env, environment); no secrets in code
  security.py          login, session cookie, rate limits
  store.py             StoreState: tables loaded once, version = store_signature(), reload on change, read-only views
  cache.py             keyed result cache (store version + normalised filters), size-bounded
  filters.py           Filters model (period, categories, regions, states, districts, sourcing, marketplaces) + apply()
  schemas/             Pydantic models: Table (columns + rows + total), Metric, Series, Chart payloads, per-page responses
  services/            one module per page/area: overview.py, products.py, geography.py, trends.py, climate.py,
                       lifecycle.py, ranking.py, calendar.py, forecast.py, ml.py, fabric.py, outsource.py, reports.py,
                       data.py, ai.py  (each a straight move of the matching app.py block, without st.* calls)
  routers/             thin HTTP layer per area, calls services, no business logic
  jobs.py              background jobs (ingest, AI plans) with status and log lines; one ingest at a time
tests/
  parity/              captures Streamlit outputs with AppTest and compares them with the API (see section 6)
  services/            pytest per service function
web/
  src/app/             router, layout shell (sidebar, top bar, theme), auth guard
  src/api/             generated types (openapi-typescript) + thin fetch client, TanStack Query hooks
  src/components/      KpiCard, ChartCard, DataTable, FilterBar, KeyPoints, DownloadButton, EmptyState, ErrorState
  src/charts/          ECharts wrappers: line, bar, horizontal bar, heatmap, area, scatter; one theme for light/dark
  src/pages/           one folder per page, mirrors the current 16 pages
docs/react-migration-plan.md
```

### Backend design

- **Store**: at startup, load the same tables `app.py::load()` and `marketplaces()` load today, through the same `demand`
  functions. Hold them in one read-only `StoreState` (copy-on-filter, never mutated, as the cache rules in CLAUDE.md
  require). The store version is `ai.store_signature()` plus the fabric/outsource manifests, so after an ingest the next
  request sees the new data. One worker process (the tables are large); request handlers run in the thread pool.
- **Filters**: one `Filters` model shared by every endpoint, sent as query parameters, normalised (sorted lists, ISO
  dates) so cache keys are stable; `apply()` reproduces `app.py`'s mask exactly (including `D`, `D_M` and `MP_M` variants).
- **Caching**: the cached `app.py` functions (`sourcing_tables`, `lifecycle`, `ml_model`, `ml_predict*`, `fabric_map`,
  `missing_skus`, `fabric_requirement`, `forecasts`, `backtests`, `ranked`, `monthly_datasets`) become service functions
  wrapped by one bounded cache keyed on (store version, function, arguments). Same semantics as today.
- **Responses**: tables as `{columns: [{key, label, type, format}], rows: [...], total}` with server-side sort, filter and
  pagination for large tables; charts as data series (not pre-drawn figures); KPIs as `{label, value, unit, help}`.
  Column labels and number formats come from the server so they match today's wording.
- **Downloads**: CSV and Excel are generated on the server from the same frames the page shows (`monthly_workbook`
  logic reused), streamed with correct filenames. This guarantees a download equals what is on screen.
- **AI**: analyst sessions held server-side per user (the API backend keeps a conversation and its own in-memory
  database per session, as `ai.Analyst` does now); `POST /ai/analyst/{session}/ask` streams Server-Sent Events: each SQL query
  as it starts, then the answer and follow-ups; `GET` the rows behind an answer via `ai.query_frame` (read-only, SELECT only,
  as today). Plans run as background jobs and are saved with `ai.save_note` exactly as now. Briefs are a plain POST.
- **Ingest / upload**: multipart upload, size limit, type detected by columns (`MP.detect_format`), stored through
  `MP.sanitise` (PII removed) or into `data/raw/` for Amazon, then `ingest` / `update_marketplaces` as a background job with
  streamed log lines; a lock allows one ingest at a time; the store reloads when it finishes.

### Endpoint outline (final names settled in phase 0)

| Area | Endpoints |
|---|---|
| Session | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` |
| Meta | `GET /meta` (data period, categories, regions, states, districts by state, sourcing values, marketplaces, months, events, AI backend label) |
| Sales | `GET /overview`, `/products?level=&asin=`, `/geography?state=&compare=`, `/trends?by=&scale=`, `/climate?group=&state=&grp=`, `/lifecycle?stage=&asin=`, `/ranking?item=&context=&scope=&metric=&n=&min_units=&cell=`, `/calendar?level=&place=&item=` |
| Forecast & ML | `GET /forecast?level=&group=&horizon=`, `/forecast/backtest`, `/ml/prediction?until=&scenario=&growth=`, `/ml/drivers`, `/ml/validation`, `/ml/outlook` |
| Fabric | `GET /fabric/summary?marketplaces=`, `/fabric/by-code`, `/fabric/code/{code}`, `/fabric/by-marketplace`, `/fabric/type-family`, `/fabric/over-time?series=`, `/fabric/requirement?horizon=`, `/fabric/long-range`, `/fabric/by-place?level=`, `/fabric/coverage`, `/fabric/missing-skus`, `/fabric/month?month=` |
| Outsourced | `GET /outsource/health`, `/reorder`, `/overstock`, `/ready-virtual`, `/sourcing`, `/mapping`, `/changes` |
| Reports | `GET /reports/months`, `/reports/{month}/datasets`, `/reports/{month}/dataset/{name}.csv`, `/reports/{month}.xlsx` |
| Data | `GET /data/status`, `/data/reconciliation`, `/data/files`; `POST /data/upload`; `GET /jobs/{id}` (+ SSE log) |
| AI | `POST /ai/brief`, `POST /ai/analyst/sessions`, `POST /ai/analyst/{id}/ask` (SSE), `GET /ai/analyst/{id}/rows`, `GET /ai/plans/{key}`, `POST /ai/plans/{key}` (job) |
| Downloads | every table endpoint accepts `?format=csv` |

### Frontend design

- **Stack**: Vite, React 19, TypeScript (strict), React Router, TanStack Query (server state, caching, retries, background
  refetch), TanStack Table with row virtualisation (tables of thousands of rows stay smooth), Apache ECharts (fast with large
  series, heatmaps, dark theme, export to PNG), Tailwind CSS with shadcn/ui (Radix) components for an accessible,
  consistent enterprise look, Zod only where user input is validated.
- **Layout**: collapsible left navigation grouped as Sales, Forecasting, Fabric, Stock, AI, Reports & data; a persistent filter
  bar whose state lives in the URL (shareable links, back button works, today's `?page=&tab=` links keep working through a
  redirect map); per-page tabs as routes.
- **Components**: KPI card with help tooltip, chart card with title / note / CSV and PNG export, data table with search, sort,
  column formats (Indian number grouping, ₹ crore/lakh as `inr()` does), sticky first column, pagination; Key points card;
  "Ask Claude" panel; empty and error states that say why (the reasons `app.py` shows today).
- **Responsive**: one responsive app replaces the separate phone view. Phone layout keeps today's phone content first
  (KPI tiles, daily chart, top sellers, rising and falling, where it sells, stock alerts, fabric needed, forecast, ask the
  analyst, share card with QR).
- **Theme**: light and dark with the existing palettes (series colours, sequential and diverging scales) so charts keep
  their meaning; entity colours fixed per category as today.
- **Accessibility**: keyboard navigation, focus states, chart data available as a table, contrast checked in both themes.

---

## 3. Performance plan
- Load the store once at startup (~11 s); serve a "loading" status until ready instead of blocking requests.
- Keep today's cache semantics; warm the most used results (overview, fabric summary) after startup and after an ingest.
- Aggregate on the server; send only what is drawn (daily series ~430 points, top-N tables, paginated detail).
- gzip responses; ETag on GET endpoints keyed on store version + filters so unchanged views return 304.
- Long work (ingest, AI plans, ML validation, rolling backtests) runs as jobs with progress, never in the request thread.
- Frontend: route-level code splitting, ECharts loaded per chart type, TanStack Query cache so switching tabs and pages
  does not refetch, virtualised tables, debounced search inputs.
- Budgets to verify: first page interactive under 2 s after the API is ready; filter change on Overview under 1 s from
  cache, under 5 s cold; backend memory no higher than today's Streamlit process.

## 4. Security plan
- **Authentication** replaces the shared `APP_PASSWORD` gate with a login endpoint issuing an HttpOnly, Secure, SameSite=Strict
  signed session cookie; password compared with `hmac.compare_digest` as now; login rate-limited. (Named user accounts are
  an option, see decisions.)
- **Authorisation**: every endpoint requires a session; upload and ingest can be restricted to an admin role if wanted.
- **Secrets**: the Anthropic key stays in `.env` / environment only, is read by `demand/config.py` as now, never returned by any
  endpoint, never logged.
- **Data protection**: no static route to `data/`; responses carry only aggregated or explicitly requested rows; the
  existing PII stripping on upload (`MP.sanitise`) is mandatory for every marketplace upload; the confidential source files
  never leave the backend; logs exclude row data.
- **Input safety**: Pydantic validation on every parameter (enumerated values for levels, contexts, marketplaces); upload size
  limit, extension and content detection, generated server-side filenames (no path traversal); analyst SQL stays read-only
  (`read_only=True`, external access disabled, SELECT/WITH only, row cap), as today.
- **Web hardening**: strict CORS (same origin; dev proxy only in development), security headers (CSP, X-Frame-Options,
  Referrer-Policy), CSRF protection for state-changing requests, generic error messages to the browser with details in the
  server log.
- **Dependencies**: pinned versions in `requirements.txt` and the lockfile; `pip-audit` and `pnpm audit` in the check script.

## 5. Maintainability
- Clear layers: `demand/` (domain, unchanged) -> `api/services` (page assembly) -> `api/routers` (HTTP) -> `web/` (UI).
- Types end to end: Pydantic models generate the OpenAPI schema; `openapi-typescript` generates the frontend types, so a
  backend change that breaks the UI fails the TypeScript build.
- Tooling: ruff and pytest for Python; ESLint, Prettier, `tsc --noEmit`, Vitest for the frontend; Playwright for end-to-end
  checks. One `scripts/check` command runs them all.
- CLAUDE.md and README.md updated per phase (how to run both apps, where logic lives, conventions).

---

## 6. How accuracy is protected (parity testing)

The goal is that every number, table and download in the React app equals the Streamlit app for the same filters.

1. **Golden capture from Streamlit**: a harness runs each Streamlit page with AppTest under a fixed set of filter
   combinations (default; one category; one state; a short period; each marketplace alone; a marketplace without addresses;
   an empty result) and saves every metric, dataframe and caption number to JSON under `tests/parity/golden/`.
   These files contain confidential figures, so the folder is **gitignored** and kept only on this machine.
2. **API comparison**: the same combinations are sent to the API; metrics must match exactly and tables cell for cell
   (floats within rounding of the displayed precision). Downloads are compared byte-for-byte where the format allows
   (CSV), sheet-by-sheet for Excel.
3. **Visual check**: Playwright screenshots of each React page next to the Streamlit page in light and dark themes.
4. **Data integrity**: the store files' checksums are recorded before and after each phase; they must not change.
5. A page is migrated only when its parity suite passes and you have reviewed it.

---

## 7. Phases

Each phase ends with a working, testable state, a parity report and your review. Streamlit keeps running throughout.

| Phase | Content | Done when |
|---|---|---|
| 0. Foundations | `api/` skeleton (store, filters, cache, schemas, jobs; auth hook only), `web/` shell (layout, theme, navigation, filter bar), typed client, component library (KPI, chart card, table, key points, download), parity harness and first golden capture | App shell runs against the API; harness captures the Streamlit pages |
| 1. Overview + Data (read-only) | Overview, meta endpoint, Data page status, reconciliation, file lists | Parity passes for the filter matrix; pattern agreed with you |
| 2. Sales analytics | Products, Geography, Trends, Season & climate, Lifecycle, Most & least ordered, Demand calendar | Parity passes on all seven |
| 3. Forecasting & ML | Forecast & suggestions (incl. backtest job), Future years (ML) (prediction, drivers, validation job, outlook, CSV) | Parity passes; job progress shown |
| 4. Fabric | All 10 tabs, marketplace picker, every CSV/TXT download, items without SKU table | Parity passes, per marketplace and combined |
| 5. Outsourced stock | All 6 tabs, reorder downloads, snapshot changes | Parity passes |
| 6. Reports | Monthly reports datasets, CSV per dataset, Excel workbook | Files equal to Streamlit's |
| 7. AI | AI analyst (sessions, SSE progress, rows, follow-ups, scope to filters, chat download), AI suggestions (6 plans, saved notes, evidence, markdown download), "Ask Claude" briefs on pages | Same answers path, same saved notes, both Claude backends work |
| 8. Data operations | Upload and ingest jobs with logs, PII stripping, store reload | An upload of a known file gives the same store as `python -m demand.ingest` |
| 9. Hardening and cut-over | Performance budgets, security review (auth, uploads, headers, dependency audit), accessibility pass, docs; React becomes the default; Streamlit kept read-only for one review cycle, then retired | Full parity suite green; your sign-off |

Order rationale: phase 1 proves the pattern on the simplest page; Fabric (the most used and most complex area) comes after
the pattern is stable; AI and ingest, which have side effects, come last.

---

## 8. Risks and how they are handled

| Risk | Handling |
|---|---|
| A page calculation in `app.py` is subtly changed while moving it | Moved verbatim first, then tidied; parity suite per page; no logic change and refactor in the same step |
| Memory with two apps running during migration (~1.7 GB each) | Run them one at a time for parity capture if the machine is tight; the API holds one copy of the tables |
| Slow first load or heavy endpoints | Startup loading status, cache warm-up, jobs for long work, measured against the budgets |
| Confidential data leaking into the repo or the browser | Golden files gitignored; server-side aggregation; PII stripping kept; no static data routes |
| Scope creep during migration | Feature parity first; improvements listed separately and done after cut-over unless you ask otherwise |
| Claude Code backend runs a local CLI from the server | Kept as today for local use; the API backend remains the option for a server |

---

## 9. Decisions (settled 2026-11-24)

1. **Charts**: Apache ECharts, used sparingly. A chart only where it shows something a table cannot (a trend, a shape, a
   comparison); every number Streamlit shows stays available, in a table where a chart would add nothing. No decorative or
   duplicate charts.
2. **Login**: none for now; the app is free to use. Because there is no login, the API and the web app listen on this
   computer only (`127.0.0.1`). The session layer is kept as a hook so a login can be added later without restructuring.
   (Section 4's login items are deferred accordingly.)
3. **Phone view**: removed. No separate phone route and no QR share card; the layout works on smaller screens but is
   designed for desktop.
4. **Standalone**: the new application has no Streamlit dependency at all: its own `api/requirements.txt` without
   Streamlit, no Streamlit imports in `api/` or `web/` (`demand/config.py`'s Streamlit secrets lookup is already optional and
   is skipped when Streamlit is absent). The Streamlit app stays in the repository, unchanged and runnable, as the
   substitute and as the parity reference.
5. **Migration**: match exactly. Same figures, tables, wording and downloads as Streamlit; improvements only after cut-over
   and only when asked.

## Appendix: parity checklist per page

Every item is checked against Streamlit with the filter matrix of section 6.

- **Global**: login gate; light/dark; filters period / category / region / state / district (district list follows the chosen
  states) / sourcing; data period caption; deep links; Key points on each page; Ask Claude briefs.
- **Overview**: 6 KPIs (units, revenue, orders, ASP, units/day, 4-week growth); units per day with 7-day mean and event markers;
  units by category; units by region.
- **Demand calendar**: place level (state, region, district with state pick), item (category / SKU); actual top sellers per
  month; predicted top sellers; units per month; when each category runs hot or cold.
- **Most & least ordered**: item level (4), context (6), scope (4), rank by units or lift, n and minimum units; winner and
  laggard per cell; cell drill-down; item peaks.
- **Forecast & suggestions**: level (5), group, horizon; baseline / festive / last-N actual / method KPIs; forecast chart; all
  forecasts table; optional rolling backtest; suggested actions; Claude 12-week plan.
- **Products**: level (5); concentration; movers; product drill-down with weekly curve.
- **Geography**: units by state, top cities, state table, districts for a state, over/under-index by category / curtain type /
  length.
- **Trends**: break down by (4), indexed vs units; weekday pattern; direction table; detected demand events.
- **Season & climate**: group (3); seasonal shape; Indian seasons; temperature bands; weather sensitivity; state explorer.
- **Lifecycle**: stage pills; products per stage; share of last 4 weeks; sales curve per product.
- **Future years (ML)**: until, scenario, growth; units per month; by region; by year; seasonal shape by region; region x
  category; drivers (temperature, rain, Diwali); written outlook; validation; CSV.
- **AI suggestions**: 6 plans (weekly priorities, festive, place, product check, fabric purchase, outsourced stock); saved
  note with time; evidence tables; regenerate; markdown download.
- **AI analyst**: starter questions; chat history; live query display; answer; rows behind the answer; 3 follow-ups; scope
  to filters; chat download; backend label; friendly errors.
- **Fabric consumption**: marketplace picker; 5 KPIs; caption; Key points; by fabric code (top 15, all codes, lookup with
  weekly metres and products); by marketplace (summary table + CSV, per-marketplace SKU CSVs and all-in-one, items without
  SKU table + CSV, top-20 heatmap, type mix, category mix, month x marketplace grid, every code by marketplace + CSV, SKU
  matching + CSV); type & family; over time (type / family / code; all-codes table with filters, search, order, consumed-only,
  CSV); requirement (horizon slider, 3 KPIs, per-marketplace columns, not-forecast note, CSV); long range (ML); by place (3
  levels, address-less note); coverage & sheet (coverage table, products not in sheet + CSV, sheet caption); SKUs without
  fabric data (4 KPIs, by category, by priority, largest ranges, filters, table, CSV and TXT); by month (month picker, by
  marketplace card, by code, by SKU, month grid, CSVs).
- **Outsourced stock**: stock health (KPIs, status chart, cover vs demand by category, what each status holds, by category),
  reorder list (+ CSV), overstock & idle, ready vs virtual, in-house vs outsourced (weekly units, share by category, by
  category and sourcing, by month), mapping & sheet (match methods, punctuation matches, no-sales SKUs, both sheets, neither
  sheet), stock change since previous snapshot, full stock table CSV.
- **Monthly reports**: month picker (incl. all months); 5 KPIs; dataset picker with preview and CSV; Excel workbook; fabric
  block per month.
- **Data**: 4 KPIs; AI backend and key presence (never the key); fabric sheet, old list, outsource sheet, marketplace reports
  (per marketplace, files expander, SKU matching expander, SKUs not in Master + CSV, items without SKU); reconciliation table;
  share on phones (QR); upload and ingest (Amazon, marketplace exports, Master sheet; PII removal); lines per month and source
  file; weather coverage.
- **Phone view**: removed by decision (not migrated).
