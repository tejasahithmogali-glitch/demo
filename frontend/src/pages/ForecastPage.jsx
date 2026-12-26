import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Banner, EmptyState, Icon, Loading, StatCard } from "../components/ui.jsx";
import {
  formatDate,
  formatDateTime,
  formatNumber,
  todayISO,
  tomorrowISO,
  titleCase,
} from "../utils.js";

function buildDriverChips(item) {
  const d = item.drivers || {};
  if (d.holiday_closed) {
    return [{ tone: "red", text: "Holiday — canteen closed" }];
  }
  const chips = [];
  if (d.weekday) chips.push({ tone: "blue", text: `${d.weekday} pattern` });

  if (d.basis === "same_weekday_avg") {
    chips.push({
      tone: "gray",
      text: `Avg of ${d.samples_used} past ${d.weekday} = ${formatNumber(d.basis_avg)}`,
    });
  } else if (d.basis === "recent_avg") {
    chips.push({ tone: "gray", text: `Recent avg = ${formatNumber(d.basis_avg)}` });
  } else if (d.basis === "no_history") {
    chips.push({ tone: "red", text: "No sales history — set prep manually" });
  }

  const events = Array.isArray(d.events) ? d.events : [];
  for (const ev of events) {
    if (ev.canteen_closed) continue;
    chips.push({ tone: "amber", text: `${ev.name} ×${formatNumber(ev.multiplier, 2)}` });
  }
  if (!events.length && d.event_multiplier && Math.abs(d.event_multiplier - 1) > 0.001) {
    chips.push({ tone: "amber", text: `Event ×${formatNumber(d.event_multiplier, 2)}` });
  }

  if (d.recent_avg_7d !== undefined && d.recent_avg_7d !== null) {
    chips.push({ tone: "gray", text: `7-day avg ${formatNumber(d.recent_avg_7d)}` });
  }
  if (d.prep_capped) {
    chips.push({ tone: "amber", text: `Prep capped at ${d.prep_cap}` });
  }
  if (d.fallback === "limited_history") {
    chips.push({ tone: "amber", text: `Limited history (${d.history_days ?? "?"} days)` });
  }
  return chips;
}

function ForecastCard({ item, isManager, closed, onOverride }) {
  const hasOverride = item.override_prep_qty !== null && item.override_prep_qty !== undefined;
  const [draft, setDraft] = useState(hasOverride ? String(item.override_prep_qty) : "");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");
  const chips = buildDriverChips(item);

  useEffect(() => {
    setDraft(hasOverride ? String(item.override_prep_qty) : "");
  }, [hasOverride, item.override_prep_qty]);

  async function saveOverride(value) {
    setSaving(true);
    setErr("");
    try {
      await onOverride(item.id, value);
    } catch (e) {
      setErr(e.message || "Could not update override");
    } finally {
      setSaving(false);
    }
  }

  function applyOverride() {
    const text = String(draft).trim();
    if (text === "") {
      setErr("Enter a prep quantity, or use Reset.");
      return;
    }
    const num = Number(text);
    if (!Number.isInteger(num) || num < 0) {
      setErr("Enter a whole number of 0 or more.");
      return;
    }
    saveOverride(num);
  }

  return (
    <article className={`forecast-card${closed && !hasOverride ? " closed" : ""}`}>
      <div className="forecast-head">
        <div>
          <h3 className="forecast-name">{item.item_name}</h3>
          <div className="forecast-cat">{item.category}</div>
        </div>
        {hasOverride ? <span className="badge badge-amber">Manager override</span> : null}
      </div>

      <div className="metrics-row">
        <div className="metric">
          <div className="metric-label">Low p10</div>
          <div className="metric-value mono">{formatNumber(item.p10_qty)}</div>
        </div>
        <div className="metric mid">
          <div className="metric-label">Expected p50</div>
          <div className="metric-value mono">{formatNumber(item.p50_qty)}</div>
        </div>
        <div className="metric">
          <div className="metric-label">High p90</div>
          <div className="metric-value mono">{formatNumber(item.p90_qty)}</div>
        </div>
      </div>

      <div
        className={`prep-box${hasOverride ? " override" : ""}${
          closed && !hasOverride ? " closed" : ""
        }`}
      >
        <div>
          <div className="prep-label">
            {hasOverride ? "Override prep" : closed ? "Prep" : "Recommended prep"}
          </div>
          <div className="prep-num mono">
            {item.final_prep_qty}
            <small>units</small>
          </div>
        </div>
        <div className="prep-meta">
          {closed && !hasOverride ? (
            <>
              Canteen closed
              <br />
              no prep needed
            </>
          ) : hasOverride ? (
            <>
              Model suggested
              <br />
              <strong>{item.recommended_prep_qty}</strong>
            </>
          ) : (
            <>
              Covers demand up to p90
              <br />
              (<strong>{formatNumber(item.p90_qty)}</strong> high)
            </>
          )}
        </div>
      </div>

      {chips.length > 0 ? (
        <div className="chips">
          {chips.map((chip, index) => (
            <span
              key={`${chip.text}-${index}`}
              className={`chip${chip.tone && chip.tone !== "gray" ? ` chip-${chip.tone}` : ""}`}
            >
              {chip.text}
            </span>
          ))}
        </div>
      ) : null}

      {isManager ? (
        <div>
          <div className="override-row">
            <input
              className="input input-sm"
              type="number"
              min="0"
              step="1"
              placeholder={String(item.recommended_prep_qty)}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") applyOverride();
              }}
              disabled={saving}
              aria-label={`Override prep quantity for ${item.item_name}`}
            />
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={applyOverride}
              disabled={saving}
            >
              {saving ? "Saving…" : "Set prep"}
            </button>
            {hasOverride ? (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => saveOverride(null)}
                disabled={saving}
              >
                Reset
              </button>
            ) : null}
          </div>
          {err ? (
            <div className="card-note" style={{ color: "var(--red-600)" }}>
              {err}
            </div>
          ) : null}
        </div>
      ) : null}
    </article>
  );
}

export default function ForecastPage() {
  const { isManager } = useAuth();
  const [date, setDate] = useState(tomorrowISO());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [running, setRunning] = useState(false);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");

  const load = useCallback(async (forDate) => {
    if (!forDate) return;
    setLoading(true);
    setError("");
    try {
      const res = await api("/forecasts", { params: { date: forDate } });
      setData(res);
      setCategory("all");
    } catch (e) {
      setError(e.message || "Could not load forecast");
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    setNotice("");
    setQuery("");
    load(date);
  }, [date, load]);

  async function runForecast() {
    setRunning(true);
    setError("");
    setNotice("");
    try {
      const res = await api("/forecasts/run", { method: "POST", params: { date } });
      const fresh = await api("/forecasts", { params: { date } });
      setData(fresh);
      setNotice(
        `Forecast generated for ${formatDate(res.forecast_date)} — ${res.items_forecast} item(s) using ${res.model_version}.` +
          (res.is_holiday_closed ? " Canteen is marked closed on this date." : "")
      );
    } catch (e) {
      setError(e.message || "Could not run the forecast");
    } finally {
      setRunning(false);
    }
  }

  async function handleOverride(forecastId, value) {
    const updated = await api(`/forecasts/${forecastId}/override`, {
      method: "PATCH",
      body: { override_prep_qty: value },
    });
    setData((prev) =>
      prev
        ? {
            ...prev,
            items: prev.items.map((item) => (item.id === forecastId ? updated : item)),
          }
        : prev
    );
  }

  const items = useMemo(() => data?.items ?? [], [data]);
  const categories = useMemo(
    () => Array.from(new Set(items.map((item) => item.category))).sort(),
    [items]
  );
  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter(
      (item) =>
        (category === "all" || item.category === category) &&
        (!q || item.item_name.toLowerCase().includes(q))
    );
  }, [items, category, query]);

  const totals = useMemo(
    () => ({
      final: items.reduce((sum, item) => sum + (item.final_prep_qty || 0), 0),
      recommended: items.reduce((sum, item) => sum + (item.recommended_prep_qty || 0), 0),
      expected: items.reduce((sum, item) => sum + (item.p50_qty || 0), 0),
      overrides: items.filter(
        (item) => item.override_prep_qty !== null && item.override_prep_qty !== undefined
      ).length,
    }),
    [items]
  );

  const events = data?.events || [];
  const openEvents = events.filter((ev) => !ev.canteen_closed);
  const closedEvents = events.filter((ev) => ev.canteen_closed);
  const today = todayISO();
  const canRun = isManager && Boolean(date) && date >= today;

  return (
    <div>
      {error ? <Banner tone="danger">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      <div className="toolbar">
        <div className="toolbar-group">
          <div className="field auto">
            <label htmlFor="forecast-date">Forecast date</label>
            <input
              id="forecast-date"
              className="input"
              type="date"
              value={date}
              onChange={(e) => e.target.value && setDate(e.target.value)}
            />
          </div>
          <button type="button" className="btn btn-ghost" onClick={() => setDate(today)}>
            Today
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => setDate(tomorrowISO())}>
            Tomorrow
          </button>
        </div>
        <div className="toolbar-group">
          {items.length > 0 ? (
            <>
              <input
                className="input"
                style={{ width: 170 }}
                placeholder="Search item…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                aria-label="Search items"
              />
              <select
                className="select"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                aria-label="Filter by category"
              >
                <option value="all">All categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {titleCase(cat)}
                  </option>
                ))}
              </select>
            </>
          ) : null}
          {isManager ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={runForecast}
              disabled={running || loading || !canRun}
              title={
                canRun
                  ? "Generate and store forecasts for this date"
                  : "Forecasts can only be generated for today or a future date"
              }
            >
              <Icon name="spark" size={16} />
              {running ? "Running…" : items.length ? "Re-run forecast" : "Generate forecast"}
            </button>
          ) : null}
        </div>
      </div>

      {data ? (
        <div className="banner banner-neutral">
          <Icon name="calendar" size={16} />
          <div className="banner-body">
            <strong>{formatDate(data.forecast_date, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</strong>
            {data.model_version ? (
              <>
                {" · "}Model <strong>{data.model_version}</strong>
              </>
            ) : null}
            {data.generated_at ? <> · Generated {formatDateTime(data.generated_at)}</> : null}
          </div>
        </div>
      ) : null}

      {openEvents.map((ev) => (
        <Banner key={ev.id} tone="warn" icon="spark">
          <strong>{ev.name}</strong> ({ev.event_type}) — footfall ×
          {formatNumber(ev.footfall_multiplier, 2)} is applied to the forecast.
        </Banner>
      ))}
      {closedEvents.length > 0 ? (
        <Banner tone="danger" icon="calendar">
          <strong>{closedEvents.map((ev) => ev.name).join(", ")}</strong> — canteen marked closed, all
          prep set to 0.
        </Banner>
      ) : null}

      {loading ? (
        <div className="card">
          <Loading label="Loading forecast…" />
        </div>
      ) : !data ? null : items.length === 0 ? (
        <div className="card">
          <EmptyState icon="forecast" title={`No forecast stored for ${formatDate(date)}`}>
            {isManager ? (
              date < today ? (
                "Forecasts can only be generated for today or a future date."
              ) : (
                <>
                  Generate a forecast to see expected demand, a prep recommendation and the reasons
                  behind each number.
                  <br />
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={runForecast}
                    disabled={running}
                  >
                    <Icon name="spark" size={16} />
                    {running ? "Running…" : "Generate forecast"}
                  </button>
                </>
              )
            ) : (
              "A manager needs to generate the forecast for this date first."
            )}
          </EmptyState>
        </div>
      ) : (
        <>
          <div className="stat-grid">
            <StatCard label="Items forecast" value={items.length} sub={data.model_version || "—"} />
            <StatCard
              label="Expected demand"
              value={Math.round(totals.expected).toLocaleString("en-IN")}
              sub="Sum of p50 across items"
            />
            <StatCard
              label="Total prep"
              value={totals.final}
              tone={totals.overrides ? "warn" : undefined}
              sub={
                totals.overrides
                  ? `${totals.overrides} override(s) · model suggested ${totals.recommended}`
                  : `Model suggested ${totals.recommended}`
              }
            />
            <StatCard
              label="Events on this day"
              value={events.length}
              sub={
                data.is_holiday_closed
                  ? "Canteen closed"
                  : openEvents.length
                    ? openEvents.map((ev) => ev.name).join(", ")
                    : "Normal day"
              }
            />
          </div>

          {visible.length === 0 ? (
            <div className="card">
              <EmptyState icon="menu" title="No items match">
                Clear the search or pick another category.
              </EmptyState>
            </div>
          ) : (
            <div className="forecast-grid">
              {visible.map((item) => (
                <ForecastCard
                  key={item.id}
                  item={item}
                  isManager={isManager}
                  closed={Boolean(data.is_holiday_closed)}
                  onOverride={handleOverride}
                />
              ))}
            </div>
          )}

          {!isManager ? (
            <p className="hint" style={{ marginTop: 16 }}>
              Prep quantities are managed by the canteen manager. Re-running a forecast keeps any
              manager override in place.
            </p>
          ) : null}
        </>
      )}
    </div>
  );
}
