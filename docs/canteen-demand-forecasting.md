# Canteen Demand Forecasting — End-to-End Architecture & 2-Person Checklist

> Round 1 deliverable: explain the approach — **no code required**, only a clear design, data model, forecast plan, and demo story.
> Focus split: **Person A — Teja = Database + Backend**, **Person B — Rohit = Frontend + Forecasting experiments + Presentation**.

---

## 1. Problem & Goal

**Problem:** Canteens cook by guesswork. Some items run out early (lost sales, unhappy students), others are thrown away (food waste, lost money).

**Goal:** A lightweight web app where canteen staff record daily sales and the manager sees **tomorrow's demand forecast per item**, adjusted for **holidays and events**, with a recommended prep quantity.

**What Round 1 must explain (the 3 pillars):**

1. **Record daily sales** — quick form or CSV upload, per item per day.
2. **Forecast tomorrow's demand per item** — history → model → expected quantity (with a safe upper range).
3. **Account for holidays & events** — closed days = 0; exams/fests/sports days increase expected footfall.

**Success metrics (how we know it works):**

| Metric | Definition | Target direction |
|---|---|---|
| Forecast error | WMAE / sMAPE on backtests | Lower |
| Waste % | `qty_wasted / qty_prepared` | Lower (e.g., 10–20% cut) |
| Stockout rate | % item-days where `qty_sold = qty_prepared` | Lower |
| Prep accuracy | `1 - |prepared - actual sold| / actual sold` | Higher |
| Staff effort | Time to log a day's sales | < 2 minutes |

---

## 2. Users & Core Flow

| Role | Who | What they do |
|---|---|---|
| Staff | Serving / kitchen staff | Enter daily sales (form) or upload CSV; optionally log waste and stockouts |
| Manager | Canteen manager | Views tomorrow's forecast + recommended prep, adjusts for events, overrides quantities |
| Admin | Team / owner | Manages menu items, users, events calendar, retrains model, views accuracy |

**Daily loop:**

```
End of day (staff)                      Night (scheduler)                    Next morning (manager)
──────────────────                      ─────────────────                    ──────────────────────
Record qty sold / prepared     ──►      Build features from history   ──►   Dashboard: per-item forecast
or upload CSV                           Apply holiday/event calendar          + recommended prep + "why"
                                                                              (weekday, event, trend)
                                                                                       │
Next day's actual sales  ◄────────────────────────────────────────────────────────────┘
(loop repeats → accuracy tracked, model retrained weekly)
```

---

## 3. End-to-End Architecture

```mermaid
flowchart LR
  subgraph Client["Frontend — React PWA (Rohit)"]
    A1[Sales Entry Form]
    A2[CSV Upload]
    A3[Forecast Dashboard]
    A4[Events & Holidays Calendar]
  end

  subgraph Backend["Backend API — FastAPI (Teja)"]
    B1[Auth / Roles]
    B2[Sales & CSV Ingestion]
    B3[Menu & Events API]
    B4[Forecast API]
    B5[Dashboard / Accuracy API]
  end

  subgraph Jobs["Scheduler — APScheduler / cron (Teja)"]
    J1[Nightly Forecast 22:00]
    J2[Weekly Retrain]
  end

  subgraph Engine["Forecast Engine — Python (Rohit experiments, Teja productionizes)"]
    M1[Feature Builder]
    M2[Model<br/>Baseline → LightGBM quantile]
    M3[Prep Recommender<br/>p50/p90 → prep qty]
  end

  DB[(PostgreSQL)]
  FS[(Raw CSV files<br/>optional)]

  Client -->|HTTPS / JSON, JWT| B1
  A1 -->|POST /sales| B2
  A2 -->|POST /sales/import| B2
  A3 -->|GET /forecasts| B4
  A4 -->|CRUD /events| B3
  B2 --> DB
  B3 --> DB
  B4 --> DB
  B5 --> DB
  B2 -. stores original file .-> FS
  J1 --> M1 --> M2 --> M3 --> DB
  J2 --> M2
  DB -->|history + events| M1
```

**Layers:**

| Layer | Responsibility | Key choices |
|---|---|---|
| Frontend | Data entry, CSV upload, forecast dashboard, events calendar | React + Vite + Recharts + Tailwind (mobile-friendly PWA) |
| Backend API | Auth, validation, CRUD, ingestion, serving forecasts, aggregates | Python **FastAPI** + Pydantic + SQLAlchemy + Alembic |
| Scheduler | Nightly forecast run, weekly retrain, refresh accuracy view | APScheduler (in-process, simple) → later Celery/Redis if needed |
| Forecast Engine | Feature building, model inference, prep recommendation | pandas + LightGBM (or Prophet), baseline fallback |
| Database | Single source of truth: sales, items, events, forecasts, model versions | **PostgreSQL** (Supabase / Neon free tier or Docker locally) |
| Deployment | Backend + DB on Render/Railway, frontend on Vercel; Docker Compose locally | Free tiers sufficient for a demo |

**Why FastAPI?** Same language as the ML/forecasting code (Python), auto-generated OpenAPI docs (great for Rohit to integrate against), strong validation via Pydantic.

---

## 4. Database Design (Teja's core focus)

### 4.1 ERD

```mermaid
erDiagram
    USERS ||--o{ DAILY_SALES : records
    USERS ||--o{ INGESTION_BATCHES : uploads
    USERS ||--o{ CALENDAR_EVENTS : creates
    MENU_ITEMS ||--o{ DAILY_SALES : sold_as
    MENU_ITEMS ||--o{ FORECASTS : forecast_for
    MENU_ITEMS ||--o{ EVENT_ITEM_EFFECTS : adjusted_by
    CALENDAR_EVENTS ||--o{ EVENT_ITEM_EFFECTS : overrides
    INGESTION_BATCHES ||--o{ DAILY_SALES : contains
    MODEL_VERSIONS ||--o{ FORECASTS : produces
```

### 4.2 Tables (PostgreSQL DDL)

```sql
CREATE TYPE user_role       AS ENUM ('staff', 'manager', 'admin');
CREATE TYPE sales_source    AS ENUM ('form', 'csv');
CREATE TYPE event_type      AS ENUM ('holiday', 'festival', 'exam', 'sports', 'weather', 'other');
CREATE TYPE batch_status    AS ENUM ('processing', 'completed', 'failed');

-- 1. Users & roles
CREATE TABLE users (
    id            BIGSERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          user_role NOT NULL DEFAULT 'staff',
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Menu items (what can be forecast)
CREATE TABLE menu_items (
    id              BIGSERIAL PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    category        TEXT NOT NULL,              -- breakfast / lunch / snack / beverage
    unit            TEXT NOT NULL DEFAULT 'plate',
    shelf_life_days SMALLINT,                   -- helps weigh waste cost
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. CSV upload / ingestion audit log
CREATE TABLE ingestion_batches (
    id            BIGSERIAL PRIMARY KEY,
    filename      TEXT,
    uploaded_by   BIGINT REFERENCES users(id),
    total_rows    INT NOT NULL DEFAULT 0,
    inserted_rows INT NOT NULL DEFAULT 0,
    updated_rows  INT NOT NULL DEFAULT 0,
    failed_rows   INT NOT NULL DEFAULT 0,
    status        batch_status NOT NULL DEFAULT 'processing',
    error_report  JSONB,                        -- [{row: 12, error: "invalid date"}]
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. Daily sales — the single source of truth (one row per item per day)
CREATE TABLE daily_sales (
    id            BIGSERIAL PRIMARY KEY,
    item_id       BIGINT NOT NULL REFERENCES menu_items(id),
    sale_date     DATE NOT NULL,
    qty_prepared  INT CHECK (qty_prepared >= 0),
    qty_sold      INT NOT NULL CHECK (qty_sold >= 0),
    qty_wasted    INT CHECK (qty_wasted >= 0),
    stockout_flag BOOLEAN NOT NULL DEFAULT FALSE,   -- true if sold == prepared
    source        sales_source NOT NULL DEFAULT 'form',
    batch_id      BIGINT REFERENCES ingestion_batches(id),
    created_by    BIGINT REFERENCES users(id),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (item_id, sale_date),                    -- idempotent upsert key
    CHECK (sale_date <= CURRENT_DATE),
    CHECK (qty_prepared IS NULL OR qty_wasted IS NULL
           OR qty_sold + qty_wasted = qty_prepared)
);

CREATE INDEX idx_sales_item_date ON daily_sales (item_id, sale_date DESC);
CREATE INDEX idx_sales_date      ON daily_sales (sale_date);

-- 5. Calendar events & holidays (one row per day; multi-day events expanded by API)
CREATE TABLE calendar_events (
    id                 BIGSERIAL PRIMARY KEY,
    event_date         DATE NOT NULL,
    name               TEXT NOT NULL,
    event_type         event_type NOT NULL DEFAULT 'other',
    footfall_multiplier NUMERIC(4,2) NOT NULL DEFAULT 1.00 CHECK (footfall_multiplier > 0),
    canteen_closed     BOOLEAN NOT NULL DEFAULT FALSE,
    notes              TEXT,
    created_by         BIGINT REFERENCES users(id),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (event_date, name)
);

CREATE INDEX idx_events_date ON calendar_events (event_date);

-- 6. Optional: item-specific event impact (e.g., fest boosts snacks 1.5x, not rice)
CREATE TABLE event_item_effects (
    event_id   BIGINT NOT NULL REFERENCES calendar_events(id) ON DELETE CASCADE,
    item_id    BIGINT NOT NULL REFERENCES menu_items(id) ON DELETE CASCADE,
    multiplier NUMERIC(4,2) NOT NULL DEFAULT 1.00,
    PRIMARY KEY (event_id, item_id)
);

-- 7. Model registry (traceability: which model produced which forecast, how good it was)
CREATE TABLE model_versions (
    id           BIGSERIAL PRIMARY KEY,
    version      TEXT NOT NULL UNIQUE,          -- e.g. "baseline-v1", "lgbm-quantile-v2"
    algorithm    TEXT NOT NULL,
    trained_from DATE,
    trained_to   DATE,
    params       JSONB,
    metrics      JSONB,                         -- {wmae: 4.2, smape: 0.14, pinball_p90: ...}
    is_active    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 8. Forecasts (latest forecast per item per target date; upsert on re-run)
CREATE TABLE forecasts (
    id                   BIGSERIAL PRIMARY KEY,
    item_id              BIGINT NOT NULL REFERENCES menu_items(id),
    forecast_date        DATE NOT NULL,          -- tomorrow / target day
    model_version_id     BIGINT REFERENCES model_versions(id),
    p50_qty              NUMERIC(8,2) NOT NULL CHECK (p50_qty >= 0),  -- expected demand
    p10_qty              NUMERIC(8,2) CHECK (p10_qty >= 0),
    p90_qty              NUMERIC(8,2) CHECK (p90_qty >= 0),           -- safe upper bound
    recommended_prep_qty INT NOT NULL CHECK (recommended_prep_qty >= 0),
    override_prep_qty    INT CHECK (override_prep_qty >= 0),          -- manager's manual override
    drivers              JSONB,                  -- {"weekday":"Fri","event":"TechFest","recent_avg":48}
    generated_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (item_id, forecast_date)
);

CREATE INDEX idx_forecasts_date ON forecasts (forecast_date);
```

### 4.3 Accuracy view (forecast vs actual)

```sql
CREATE VIEW v_forecast_accuracy AS
SELECT f.forecast_date,
       f.item_id,
       f.p50_qty,
       f.recommended_prep_qty,
       COALESCE(f.override_prep_qty, f.recommended_prep_qty) AS final_prep_qty,
       s.qty_sold,
       s.qty_wasted,
       s.stockout_flag,
       ABS(f.p50_qty - s.qty_sold)                          AS abs_error,
       CASE WHEN s.qty_sold > 0
            THEN ABS(f.p50_qty - s.qty_sold) / s.qty_sold END AS pct_error
FROM forecasts f
JOIN daily_sales s ON s.item_id = f.item_id
                  AND s.sale_date = f.forecast_date;
```

### 4.4 Design decisions to call out in Round 1

- **One row per item per day** with `UNIQUE (item_id, sale_date)` → CSV re-uploads are safe (upsert, no duplicates).
- **Store prepared, sold, and wasted** → we can measure both waste and stockouts, not just demand.
- **Events as data, not code** → manager can add a holiday/fest without a developer.
- **Forecasts are stored, not computed on page load** → dashboard is instant, every forecast is traceable to a model version, and accuracy can be compared after the day.
- **Quantiles (p10/p50/p90), not a single number** → prepares the canteen for uncertainty: p50 = expected, p90 = safe prep level.
- **Driver explanation (`drivers` JSONB)** → builds trust: "Friday + TechFest, recent avg 48 → prep 62".

---

## 5. Backend Design

### 5.1 Module layout (FastAPI)

```
backend/
  app/
    main.py
    core/        config.py, security.py (JWT), db.py
    models/      SQLAlchemy models (mirror the schema)
    schemas/     Pydantic request/response models
    api/         auth.py, items.py, sales.py, events.py, forecasts.py, dashboard.py
    services/
      ingestion.py     # form + CSV validation, item matching, upsert
      events.py        # holiday/event lookup & multipliers
      features.py      # lags, rolling averages, calendar flags
      forecast_engine.py  # load active model / fallback baseline, predict, prep qty
      accuracy.py      # refresh accuracy, aggregate metrics
    ml/          train.py, backtest.py, baselines.py, artifacts/
    jobs/        scheduler.py (nightly forecast, weekly retrain)
  alembic/       migrations
  tests/         pytest
```

### 5.2 API contract

| Method | Endpoint | Purpose | Role |
|---|---|---|---|
| POST | `/auth/login` | Get JWT token | All |
| GET | `/items` | List menu items | All |
| POST / PATCH | `/items` | Add / edit / deactivate item | Manager |
| POST | `/sales` | Record/upsert one item's daily sale (form) | Staff, Manager |
| POST | `/sales/import` | Upload CSV (multipart), returns batch report | Staff, Manager |
| GET | `/sales?from=&to=&item_id=` | Sales history | All |
| GET / POST / PATCH / DELETE | `/events` | Manage holidays/events | Manager |
| GET | `/forecasts?date=YYYY-MM-DD` | Per-item forecast + recommended prep + drivers | Manager |
| PATCH | `/forecasts/{id}/override` | Manager overrides prep qty | Manager |
| POST | `/forecasts/run?date=` | Trigger forecast on demand | Admin |
| GET | `/dashboard/summary?from=&to=` | Waste %, stockout %, accuracy, top wasted items | Manager |
| GET | `/models` | Model versions + metrics | Admin |
| POST | `/models/retrain` | Trigger retrain (optional in MVP) | Admin |

**Sample response — `GET /forecasts?date=2026-12-27`**

```json
{
  "forecast_date": "2026-12-27",
  "model_version": "baseline-v1",
  "is_holiday_closed": false,
  "events": [{ "name": "TechFest", "footfall_multiplier": 1.4 }],
  "items": [
    {
      "item_id": 3,
      "item_name": "Masala Dosa",
      "category": "breakfast",
      "p50_qty": 52,
      "p10_qty": 41,
      "p90_qty": 64,
      "recommended_prep_qty": 62,
      "override_prep_qty": null,
      "drivers": { "weekday": "Sat", "weekday_factor": 0.9, "event": "TechFest", "event_multiplier": 1.4, "recent_avg_7d": 46 }
    }
  ]
}
```

### 5.3 Ingestion rules (form + CSV)

- **CSV columns:** `sale_date,item_name,category,unit,qty_prepared,qty_sold,qty_wasted,stockout_flag,notes` (see `docs/sample_daily_sales.csv`).
- **Validation per row:** valid ISO date (`YYYY-MM-DD`, not future), item name exists in `menu_items` (case-insensitive match; unknown item → error row, not silent create), non-negative integers, `qty_sold + qty_wasted = qty_prepared` when both present (else derive `qty_wasted = qty_prepared - qty_sold`), no duplicate `(item, date)` within the file.
- **All-or-nothing? No — partial success:** valid rows are upserted; invalid rows are reported by row number in `ingestion_batches.error_report` and shown in the UI (Rohit renders the report).
- **Idempotent:** re-uploading the same file updates existing rows (`ON CONFLICT (item_id, sale_date) DO UPDATE`), never duplicates.
- **Audit:** every upload creates an `ingestion_batches` row with counts and errors.

### 5.4 Nightly forecast pipeline

```
22:00 scheduler (or POST /forecasts/run)
  1. Target date = tomorrow.
  2. Check calendar_events for target date:
       canteen_closed = true  → write forecast 0 / prep 0 for all active items, stop.
  3. For each active item, load history from daily_sales (all data up to today).
  4. Build features (see §6.1).
  5. If item has < 14 days history → fallback: category pooled average or weekday mean
     × event multiplier × footfall adjustment.  Mark model_version = "fallback".
  6. Else → predict with active model (p50, p90), clip ≥ 0.
  7. recommended_prep = ceil(p90), capped at recent_max × 1.2 (configurable per category);
     never below ceil(p50).
  8. Upsert into forecasts (driver explanation saved).
  9. Log run status; weekly job retrains and evaluates before promoting a new model_version.
```

### 5.5 Holiday & event logic

| Case | Handling |
|---|---|
| Holiday, canteen closed | Forecast = 0, prep = 0, flagged on dashboard |
| Festival / exam / sports / fest | Historical events become features (flag + footfall multiplier); future known events apply multiplier to forecast |
| Event with no history (new event) | Apply manager-entered `footfall_multiplier` on top of baseline (e.g., 1.4×) → manager can override |
| Day before/after holiday | Features: `is_day_before_holiday`, `is_day_after_holiday` (demand often shifts) |
| Item-specific effect | Optional `event_item_effects` multiplier (e.g., fest boosts snacks, not full meals) |

### 5.6 Auth, security, validation

- JWT auth; role check on every write endpoint (`staff` can log sales, `manager` can edit items/events/overrides, `admin` can retrain).
- Pydantic schemas validate all input; DB constraints are the second line of defense.
- Parameterized queries via SQLAlchemy ORM; no raw string SQL.
- CSV size limit (e.g., 5 MB) and row limit (e.g., 5,000 rows); reject non-CSV files.
- Passwords hashed with bcrypt/argon2; secrets in env vars, never committed.

---

## 6. Forecasting Approach

### 6.1 Features

| Group | Features |
|---|---|
| Time | day of week, is_weekend, month, week of semester/term (optional) |
| Lags | sales on t-1, t-7, t-14, t-28 |
| Rolling | 7-day, 14-day, 28-day mean and std (same weekday mean is strong for canteens) |
| Trend | last 7-day avg / previous 7-day avg |
| Calendar | is_holiday_eve, is_holiday_after, event_type flags, footfall_multiplier |
| Item | item_id / category, shelf_life_days (for prep policy) |
| Optional | weather (rainy day → more tea/soup), exam week flag, price/promo |

### 6.2 Model ladder (start simple, prove value, then improve)

| Stage | Model | Why |
|---|---|---|
| 0 | **Baseline:** same-weekday 4-week moving average × event multiplier | Explainable, works with little data, runs in SQL/pandas |
| 1 | **Quantile regression — LightGBM** (global model across all items, quantile α = 0.1, 0.5, 0.9) | Handles sparse per-item data, learns weekday + event effects, gives prediction intervals |
| 2 (optional) | Prophet / SARIMA per top items | Good for strong weekly + holiday seasonality; compare against LightGBM |

**Backtesting:** rolling-origin time-series validation (train up to day T, predict next 7 days, roll forward) over the last 4–6 weeks. Never random split (leaks future info).

**Metrics:** WMAE (primary, weighted by actual qty), sMAPE, bias (under/over-forecast), pinball loss for p10/p90. Track business metrics after go-live (waste %, stockout %).

### 6.3 From forecast → prep quantity

- `p50` = expected demand (headline number).
- `p90` = upper bound: prepare this much to cover 9 out of 10 days.
- **Service level by category:** high-demand / long shelf life → p90; highly perishable / low-cost → p75. Start with `ceil(p90)` capped at `recent_max × 1.2` to avoid absurd over-prep.
- Manager sees both expected and recommended, plus the reason; can override (stored in `override_prep_qty` for learning).

### 6.4 Cold start & edge cases

- New item / < 14 days data → pooled category forecast or weekday average; label as fallback.
- Missing sales day (closed unexpectedly) → treat as 0 or exclude via `calendar_events`; never crash the pipeline.
- No history at all → manager sets manual prep; system records it as override.
- Forecasts are produced per active item only; deactivated items are skipped.

---

## 7. Frontend Screens (Rohit)

1. **Login** — role-aware landing (staff → data entry, manager → dashboard).
2. **Daily Sales Entry** — date picker, item list with prepared / sold / wasted inputs, stockout toggle, save; fast on mobile.
3. **CSV Upload** — drag-drop, template download, preview, row-level error report, batch summary.
4. **Forecast Dashboard** — tomorrow's date, event banner ("TechFest — expect 1.4× footfall"), table/cards per item: expected (p50), range (p10–p90), **recommended prep**, "why" chips (weekday, event, recent avg), override input, holiday-closed state.
5. **Events & Holidays Calendar** — month view, add event with date, type, footfall multiplier, canteen-closed toggle.
6. **History & Accuracy** — sales trend, forecast vs actual chart, waste %, stockout %, worst items.

---

## 8. Tech Stack Summary

| Area | Choice |
|---|---|
| Frontend | React + Vite + Tailwind + Recharts, PWA-ready |
| Backend | Python FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Forecasting | pandas, NumPy, LightGBM (scikit-learn optional), baseline in pure Python/SQL |
| Database | PostgreSQL 15+ (Supabase/Neon for hosted demo) |
| Scheduler | APScheduler inside backend process (nightly 22:00, weekly retrain) |
| Auth | JWT + bcrypt |
| Local dev | Docker Compose (api + postgres) |
| Deploy | Backend + DB on Render/Railway, Frontend on Vercel; `.env` for secrets |

---

## 9. Team Split — 2 People

### Ownership matrix

| Workstream | Teja (Person A) | Rohit (Person B) |
|---|---|---|
| Database schema, ERD, migrations, seed data | **Owner** | Reviewer |
| Backend API, auth, ingestion, CSV validation | **Owner** | Consumer |
| Scheduler, forecast integration, model serving | **Owner** | Interface provider |
| Forecasting experiments, baseline vs ML, backtests | Productionize | **Owner** (notebook) |
| Frontend UI/UX, dashboard, forms, error reports | Support | **Owner** |
| CSV template & realistic sample data collection | Review | **Owner** |
| Architecture diagram, slides, demo script | Backend/DB slides | **Lead** (deck + delivery) |

**Handoff contract (agree before building):**
- Teja shares **OpenAPI docs + sample JSON fixtures** for every endpoint early so Rohit can build with mocks.
- Rohit delivers the model as a **pure function + artifact**: `predict(features_df) -> DataFrame[p50, p90]`, plus the exact feature list and backtest metrics. Teja wraps it in `forecast_engine.py`.
- One shared repo, branch per feature, PR review by the other.

### Progress snapshot (as of 2026-12-26)

- **Repo:** `https://github.com/tejasahithmogali-glitch/demo` (`main`).
- **Teja — backend prototype is working end-to-end:**
  - DB models for all 8 tables, Pydantic contracts, config / security.
  - Services: CSV + form ingestion, events/holidays, baseline forecast engine, dashboard accuracy.
  - API routes: auth, items, sales (+ CSV import), events, forecasts (+ override), dashboard, models (+ retrain).
  - Nightly scheduler, seed script (3 users, 14 items, 7 events, 826 demo sales), `pytest` suite **18 passed**.
  - Live smoke test on `uvicorn app.main:app` passed (`/health`, `/auth/login`, `/forecasts`, `/dashboard/summary`).
- **Teja — still open:** Alembic migration, Docker Compose/deploy, Rohit's ML model integration, remaining sample JSON docs, Backend/DB slides.
- **Frontend built (React 19 + Vite, `frontend/`) — "CanteenCast", live-tested against the backend:**
  - Login + role-aware shell (sidebar, mobile top bar), auth state in `localStorage`, 401 auto-logout.
  - Forecast dashboard (p10/p50/p90, prep, driver chips, event/holiday banners, override/reset, run forecast).
  - Daily sales sheet, CSV import (template download, drag-drop, batch stats, row errors), events & holidays, insights (Recharts), menu items.
  - Dev proxy `/api` → backend; production build passes (`npm run build`, Insights/Recharts lazy-loaded).
  - Headless-browser UI smoke test: all 7 routes, manager + staff roles, override, sales save, charts — 0 failures, 0 console errors; verified on desktop + 390px mobile.
  - Seed DB restored clean; backend `pytest` still **18 passed**.
- **Rohit — still open:** forecasting experiments notebook (ML vs baseline), realistic dataset collection via CSV import, Vercel deployment, Round 1 research + slide deck + rehearsal. (Note: frontend was implemented with custom CSS instead of Tailwind; events UI supports add + delete, editing events is API-only.)

---

### Teja (Person A) — Database & Backend Checklist

#### Round 1 (no code — design & presentation)

- [x] Finalize ERD (mermaid/dbdiagram) for `users`, `menu_items`, `daily_sales`, `ingestion_batches`, `calendar_events`, `event_item_effects`, `model_versions`, `forecasts`
- [x] Write schema doc: columns, types, constraints, indexes, why each table exists
- [x] Define API contract table (endpoint, method, payload, response, role)
- [ ] Add sample JSON responses for the remaining endpoints (login, items, sales, CSV import errors, events, dashboard, retrain) — forecast sample done
- [x] Document CSV validation rules + idempotent upsert strategy
- [x] Document nightly forecast pipeline step-by-step (incl. holiday closure = 0, fallback for new items)
- [x] Draw end-to-end architecture diagram
- [x] Define tech stack, hosting plan, and env/secret handling (`.env.example`)
- [x] Write down key design decisions to defend in Q&A (unique item-date, stored forecasts, quantiles, events-as-data, drivers) — §4.4
- [ ] Prepare "Backend & DB" slides (content is ready in this doc; deck not built yet)

#### Build phase (after Round 1)

- [x] Set up FastAPI project scaffold: config, DB engine/session, domain exceptions, password hashing + JWT helpers, requirements, `.env.example`
- [x] SQLAlchemy models for the full schema (`users`, `menu_items`, `daily_sales`, `ingestion_batches`, `calendar_events`, `event_item_effects`, `model_versions`, `forecasts`) with constraints, indexes, Postgres JSONB variant
- [x] Pydantic request/response schemas (API contract) for auth, items, sales, CSV import, events, forecasts, models, dashboard
- [x] Push project (docs + backend foundation) to GitHub — commit `5970a08`
- [x] Add FastAPI entrypoint (`app/main.py`), CORS, exception handlers, `/health`
- [x] Seed script: demo users, 14 menu items, events, 60 days of demo sales, baseline model
- [x] JWT auth + role guards (`staff`, `manager`, `admin`) routes
- [x] `menu_items` CRUD endpoints
- [x] `calendar_events` CRUD with multi-day expansion + closure flag + item-specific multipliers
- [x] Form sales endpoint with upsert + validation
- [x] CSV import endpoint: parsing, per-row validation, partial success, error report, batch log
- [x] Feature builder (`features.py`): lags, rolling means, weekday, holiday/event flags
- [x] Baseline forecaster (weekday moving average × event multiplier) + fallback rules
- [x] Model registry + rolling-origin baseline backtest/retrain (`POST /models/retrain`)
- [x] `forecasts` endpoints: run + GET with drivers + override
- [x] Scheduler: nightly forecast (22:00), weekly retrain
- [x] Dashboard aggregate endpoints (waste %, stockout %, sMAPE, top wasted items)
- [x] `pytest` coverage (18 tests): baseline math, CSV validation, holiday-closed forecast, new-item fallback, upsert idempotency, events, override, dashboard
- [x] `README.md` with quickstart, API overview, demo logins, handoff notes for Rohit
- [ ] Add Alembic migration for the schema (currently created via `create_all` on startup)
- [ ] Integrate Rohit's ML model + promotion logic (baseline retrain already in place)
- [ ] Docker Compose with Postgres; deploy backend + DB, hand off final base URL to Rohit

---

### Rohit (Person B) — Frontend, Forecasting Experiments & Presentation Checklist

#### Round 1 (no code — research, design & presentation)

- [ ] Persona + current-process notes: how canteen staff record sales today, where waste happens
- [ ] Screen flow + wireframes for the 6 screens (§7), mobile-first sales entry
- [ ] CSV template + data dictionary (`docs/sample_daily_sales.csv`) and realistic sample data plan (30–60 days mock data if real data unavailable)
- [ ] Research & compare forecasting methods (moving average, weekday naive, LightGBM quantile, Prophet); pick baseline + candidate model
- [ ] Define backtest protocol (rolling-origin, last 4–6 weeks) and metric definitions (WMAE, sMAPE, waste %, stockout %)
- [ ] Estimate impact with explicit assumptions (e.g., waste 15% → 10% on X meals/day = ₹Y saved)
- [ ] Design event/holiday UX: how a manager adds an event, multiplier, closed day
- [ ] Build the slide deck (lead) incl. architecture + DB visuals from Teja, and demo script
- [ ] Rehearse the 5–7 minute pitch and split speaking parts

#### Build phase

- [x] Scaffold React + Vite + router + auth state (React 19, Vite, react-router-dom, Recharts; styled with custom CSS design system instead of Tailwind)
- [x] Login page + role-based landing (demo account quick sign-in; staff/manager/admin UI differences)
- [x] Daily sales form (date picker, item rows, prepared/sold, auto-wasted, stockout toggle, validation, dirty tracking, success/error states)
- [x] CSV upload page: template download, drag-drop, column guide, batch summary, per-row error display (file preview is server-validated, not parsed client-side)
- [x] Forecast dashboard: date + event banner + holiday-closed state; per item expected, range, recommended prep, "why" chips, override
- [x] Events & holidays calendar CRUD UI (upcoming/past lists, add with footfall multiplier, closed day, optional item-specific multipliers, delete; edit is API-only)
- [x] History & accuracy page: sold vs wasted by day, top wasted items, waste %, stockout %, forecast sMAPE / WMAE / bias
- [ ] Notebook: implement baseline, backtest, then LightGBM quantile model; tune; export `predict()` function + model artifact + metrics JSON
- [ ] Collect realistic sample dataset and seed via CSV import
- [x] Integrate with real backend endpoints, test full daily loop with Teja (pytest 18 passed; live API + headless-browser UI smoke test passed; dev proxy `/api` → FastAPI)
- [ ] Deploy frontend (Vercel), final demo data + walkthrough

---

### Suggested Milestones

| Milestone | When (adjust to deadline) | Done when |
|---|---|---|
| Round 1 presentation | Days 1–4 | Deck + architecture + ERD + wireframes + forecast plan presented; no code needed |
| M1: Schema + ingestion live | Build week 1 | Postgres migrated; form + CSV import work end-to-end via API |
| M2: Forecast vertical slice | Build week 2 | Baseline forecasts stored nightly; dashboard shows them; mock data visible |
| M3: ML + events + accuracy | Build week 3 | Model integrated with backtest metrics; events/holidays handled; accuracy page works |
| M4: Polish + deploy | Before final demo | Both deployed, seeded, demo script rehearsed, tests green |

---

## 10. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| No real sales history | Collect 30–60 days of realistic mock data via CSV; start with baseline model; clearly label assumptions |
| New items / sparse history | Pooled category fallback + minimum-history threshold (14 days) |
| Events with no past data | Manager enters footfall multiplier; model applies it to baseline; override stored |
| Staff don't log consistently | 2-minute mobile form, CSV upload for bulk backfill, upsert makes re-uploads safe |
| Overfitting / bad accuracy claims | Rolling-origin backtest only; report WMAE + business metrics, not just MAPE |
| Integration mismatch between A & B | Freeze API contract early; fixtures/mocks; joint integration test at M2 |
| Scope creep (payments, inventory, recipes) | Round 1 scope is only: record sales → forecast per item → holidays/events |

---

## 11. Round 1 Presentation Outline (7–8 slides)

1. **Problem & impact** — guesswork → stockouts and waste; who suffers (students, canteen, college).
2. **Our idea in one line** — record sales → forecast tomorrow per item → adjust for holidays/events.
3. **How it works** — 3-step daily loop + roles (staff, manager).
4. **Architecture** — diagram: frontend, API, scheduler, forecast engine, Postgres.
5. **Data & database** — ERD, key tables, why item-date unique, quantiles + drivers stored.
6. **Forecasting plan** — features, baseline → LightGBM quantile, backtesting, holiday/event rules, prep recommendation (p90 capped).
7. **Demo vision** — wireframes/mock of sales form, CSV upload, forecast dashboard with event banner.
8. **Impact, feasibility & plan** — expected waste reduction assumptions, stack, team split, milestones.

---

## Appendix — CSV Template & Data Dictionary

Template file: `docs/sample_daily_sales.csv`

| Column | Required | Type | Rule |
|---|---|---|---|
| `sale_date` | Yes | DATE | `YYYY-MM-DD`, not in the future |
| `item_name` | Yes | TEXT | Must match an existing menu item (case-insensitive) |
| `category` | No | TEXT | Used for new-item fallback / grouping |
| `unit` | No | TEXT | plate / piece / cup |
| `qty_prepared` | No* | INT ≥ 0 | Derived as sold + wasted if omitted |
| `qty_sold` | Yes | INT ≥ 0 | Units sold that day |
| `qty_wasted` | No | INT ≥ 0 | Derived as prepared − sold if omitted |
| `stockout_flag` | No | BOOL | `true` if item ran out |
| `notes` | No | TEXT | Free text |

\* At least `qty_sold` is required; if prepared is provided, `sold + wasted = prepared` must hold when wasted is provided.
