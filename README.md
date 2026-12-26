# Canteen Demand Forecasting — Prototype

Helps a canteen stop guessing how much food to cook: record daily sales (form or CSV),
forecast tomorrow's demand per item, and adjust for holidays and events.

- **Design & team checklist:** [`docs/canteen-demand-forecasting.md`](docs/canteen-demand-forecasting.md)
- **Sample CSV template:** [`docs/sample_daily_sales.csv`](docs/sample_daily_sales.csv)
- **Team:** Teja — database + backend · Rohit — frontend + forecasting experiments + deck

## Current status

Prototype is **working end-to-end** with both backend and web frontend:

**Backend (FastAPI, `backend/`)**
- FastAPI + SQLAlchemy + SQLite (default) / PostgreSQL
- JWT auth with roles (`staff`, `manager`, `admin`)
- Menu items CRUD, calendar events CRUD (multi-day expansion, item-specific multipliers, closed holidays)
- Sales entry form with validation + upsert, CSV import with row-level errors and idempotent upsert
- Baseline forecaster (same-weekday 4-week average × event multiplier, p10/p50/p90, prep cap, fallbacks)
- Nightly forecast scheduler + on-demand forecast run, manager prep overrides
- Model registry + rolling-origin backtest (`WMAE`, `sMAPE`, `p90 coverage`)
- Dashboard summary (waste %, stockout %, worst wasted items, forecast accuracy)
- Seed script with demo users, 14 menu items, events and ~826 demo sales rows
- 18 automated tests (`pytest`)

**Frontend (React 19 + Vite, `frontend/`)** — "CanteenCast"
- Login page with demo account quick sign-in; JWT stored in `localStorage`
- Forecast dashboard: date picker, event/holiday banners, p10/p50/p90 per item, recommended prep,
  "why" chips (weekday, averages, event multipliers, fallbacks), manager override / reset, run forecast
- Daily sales sheet: prepared / sold / auto-wasted / ran-out toggle, inline validation, dirty tracking
- CSV import: template download, drag-drop upload, batch summary, per-row error table
- Events & holidays: upcoming/past lists, add form with optional item-specific multipliers, delete
- Insights: waste %, stockout rate, forecast sMAPE, sold-vs-wasted chart, top wasted items
- Menu items: add, deactivate, reactivate
- Role-aware UI (staff read-only on forecast overrides, events, menu)

## Quickstart

### 1. Backend (terminal 1)

Run from `backend/`:

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt

# Reset DB and load demo data + tomorrow's forecast
.venv\Scripts\python -m app.seed --reset

# Start API (interactive docs at http://127.0.0.1:8000/docs)
.venv\Scripts\uvicorn app.main:app --reload
```

No Docker or Postgres needed for the demo — SQLite file `backend/canteen.db` is used by default.

### 2. Frontend (terminal 2)

Run from `frontend/`:

```powershell
npm install
npm run dev
```

Open **http://127.0.0.1:5173** and click a demo account to sign in.

- The app calls `/api/*`; Vite's dev server proxies `/api` → `http://127.0.0.1:8000`
  (stripping the `/api` prefix), so SPA routes like `/sales` and `/events` never collide with API routes.
- `frontend/.env.example`: `VITE_BACKEND_URL` changes the proxy target; `VITE_API_BASE_URL` points the
  built app at a deployed backend origin (no `/api` suffix).
- Production build: `npm run build` → `dist/`, preview locally with `npm run preview` (port 4173, same proxy).

### Demo logins

| Email | Password | Role |
|---|---|---|
| `admin@canteen.local` | `Admin@123` | admin |
| `manager@canteen.local` | `Manager@123` | manager |
| `staff@canteen.local` | `Staff@123` | staff |

Login: `POST /auth/login` with `{"email": "...", "password": "..."}` → `access_token`.
In the web app, the login page has one-click buttons for these three demo accounts.
In Swagger, click **Authorize** and paste the token.

## Try the flow (curl / PowerShell)

```powershell
# 1. Login as manager
$login = Invoke-RestMethod -Method Post http://127.0.0.1:8000/auth/login `
  -ContentType "application/json" `
  -Body '{"email":"manager@canteen.local","password":"Manager@123"}'
$h = @{ Authorization = "Bearer $($login.access_token)" }

# 2. See tomorrow's forecast (seeded: Campus Fest 1.4x is active)
Invoke-RestMethod "http://127.0.0.1:8000/forecasts" -Headers $h | ConvertTo-Json -Depth 8

# 3. Check dashboard aggregates
Invoke-RestMethod "http://127.0.0.1:8000/dashboard/summary" -Headers $h | ConvertTo-Json -Depth 8

# 4. Upload a CSV
curl.exe -X POST http://127.0.0.1:8000/sales/import -H "Authorization: Bearer $($login.access_token)" -F "file=@..\docs\sample_daily_sales.csv"
```

## API overview

| Method | Endpoint | Purpose | Roles |
|---|---|---|---|
| POST | `/auth/login` | Login → JWT | all |
| GET | `/auth/me` | Current user | all |
| GET | `/items` | List menu items (`?include_inactive=true`) | all |
| POST / PATCH | `/items`, `/items/{id}` | Create / update item | manager, admin |
| DELETE | `/items/{id}` | Soft-delete (deactivate) item | manager, admin |
| POST | `/sales` | Record / upsert one item-day (form) | all |
| POST | `/sales/import` | Upload CSV (multipart `file`) | all |
| GET | `/sales?from=&to=&item_id=&limit=` | Sales history | all |
| GET / POST | `/events`, `/events` | List / create events (optional `end_date` expands per day) | GET all, POST manager+ |
| PATCH / DELETE | `/events/{id}` | Update / delete event | manager, admin |
| GET | `/forecasts?date=YYYY-MM-DD` | Stored forecast for a date (default tomorrow) | all |
| POST | `/forecasts/run?date=YYYY-MM-DD` | Generate forecasts on demand | manager, admin |
| PATCH | `/forecasts/{id}/override` | Set / clear manager prep override | manager, admin |
| GET | `/dashboard/summary?from=&to=` | Waste %, stockouts, accuracy, top wasted | all |
| GET | `/models` | Model versions + backtest metrics | admin |
| POST | `/models/retrain` | Backtest baseline + register active version | admin |
| GET | `/health` | Health check | — |

Forecast response includes `p10_qty`, `p50_qty`, `p90_qty`, `recommended_prep_qty`,
`override_prep_qty`, `final_prep_qty`, and `drivers` (why: weekday, recent averages,
event multipliers, fallback reason, holiday closed flag).

## Configuration

Copy `backend/.env.example` to `backend/.env`. Key settings (prefix `CANTEEN_`):

- `DATABASE_URL` — default `sqlite:///./canteen.db`; Postgres: `postgresql+psycopg://user:pass@host:5432/db` (`pip install "psycopg[binary]"`)
- `JWT_SECRET`, `ACCESS_TOKEN_EXPIRE_MINUTES`
- `CORS_ORIGINS` — comma-separated frontend origins
- `SCHEDULER_ENABLED` (nightly 22:00 forecast + weekly retrain, timezone `SCHEDULER_TIMEZONE`)
- `MIN_HISTORY_DAYS` (14), `PREP_CAP_MULTIPLIER` (1.2)
- `CSV_MAX_BYTES`, `CSV_MAX_ROWS`

## Tests

```powershell
cd backend
.venv\Scripts\python -m pytest -q
```

Tests cover: baseline math (weekday average, event multiplier, prep cap, fallbacks),
role guards, item CRUD, form upsert, CSV validation/error report/idempotency,
event expansion, forecast run/override, event + holiday handling, backtest/retrain,
dashboard aggregates.

## Layout

```
backend/
  app/
    core/        config, db, security (PBKDF2 + JWT), exceptions, time
    models/      SQLAlchemy models (users, menu_items, daily_sales, ingestion_batches,
                 calendar_events, event_item_effects, model_versions, forecasts)
    schemas.py   Pydantic request/response contracts
    ml/          baselines.py (forecast math), features.py (ML handoff), backtest.py
    services/    ingestion.py, events.py, forecast_engine.py, accuracy.py
    api/         auth, items, sales, events, forecasts, dashboard, models
    jobs/        scheduler.py
    main.py      FastAPI app
    seed.py      demo data seed
  tests/
frontend/
  index.html
  vite.config.js     dev/preview server + /api proxy to backend
  public/            favicon
  src/
    main.jsx         entry
    App.jsx          routes + auth guard (Insights page lazy-loaded)
    api.js           fetch wrapper + API base (/api)
    auth.jsx         auth context (token + user in localStorage)
    utils.js         date/number/format helpers
    styles.css       custom design system (no Tailwind)
    components/      Layout (sidebar shell), UI primitives (icons, banners, stat cards)
    pages/           Login, Forecast, SalesEntry, ImportCsv, Events, Insights, Menu
docs/
```

## Handoff notes for Rohit (frontend + ML)

- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs` (also `/openapi.json`).
- Feature builder for the ML model: `app/ml/features.py::build_feature_row`.
- Model interface expected by `app/services/forecast_engine.py`:
  `predict(features) -> (p50, p90)` per item-day; baseline lives in `app/ml/baselines.py`.
- CORS allows `http://localhost:5173` by default (`CANTEEN_CORS_ORIGINS`).
