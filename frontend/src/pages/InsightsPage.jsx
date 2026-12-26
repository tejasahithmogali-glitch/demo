import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "../api.js";
import { Banner, EmptyState, Icon, Loading, StatCard } from "../components/ui.jsx";
import { formatDate, formatNumber, shortDate, shiftISO, todayISO } from "../utils.js";

const PRESETS = [7, 14, 30];
const BAR_COLORS = ["#dc2626", "#ea580c", "#f59e0b", "#d97706", "#b45309"];

function wasteTone(pct) {
  if (pct === null || pct === undefined) return undefined;
  if (pct > 10) return "bad";
  if (pct > 5) return "warn";
  return "good";
}

function stockoutTone(rate) {
  if (rate === null || rate === undefined) return undefined;
  if (rate > 20) return "bad";
  if (rate > 5) return "warn";
  return "good";
}

export default function InsightsPage() {
  const [to, setTo] = useState(todayISO());
  const [from, setFrom] = useState(shiftISO(todayISO(), -13));
  const [preset, setPreset] = useState(14);
  const [summary, setSummary] = useState(null);
  const [sales, setSales] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    if (!from || !to) return;
    if (from > to) {
      setError("The start date must be on or before the end date.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [sum, rows] = await Promise.all([
        api("/dashboard/summary", { params: { from, to } }),
        api("/sales", { params: { from, to, limit: 5000 } }),
      ]);
      setSummary(sum);
      setSales(rows);
    } catch (e) {
      setError(e.message || "Could not load insights");
    } finally {
      setLoading(false);
    }
  }, [from, to]);

  useEffect(() => {
    load();
  }, [load]);

  function applyPreset(days) {
    const now = todayISO();
    setPreset(days);
    setTo(now);
    setFrom(shiftISO(now, -(days - 1)));
  }

  const daily = useMemo(() => {
    const byDate = new Map();
    for (const sale of sales) {
      const current = byDate.get(sale.sale_date) || {
        date: sale.sale_date,
        sold: 0,
        wasted: 0,
        prepared: 0,
      };
      current.sold += sale.qty_sold || 0;
      current.wasted += sale.qty_wasted || 0;
      current.prepared += sale.qty_prepared || 0;
      byDate.set(sale.sale_date, current);
    }
    return Array.from(byDate.values()).sort((a, b) => (a.date < b.date ? -1 : 1));
  }, [sales]);

  const forecast = summary?.forecast;
  const topWasted = summary?.top_wasted_items ?? [];
  const hasForecastAccuracy = forecast && forecast.evaluated_pairs > 0 && forecast.smape !== null;

  return (
    <div>
      {error ? <Banner tone="danger">{error}</Banner> : null}

      <div className="toolbar">
        <div className="toolbar-group">
          <div className="field auto">
            <label htmlFor="ins-from">From</label>
            <input
              id="ins-from"
              className="input"
              type="date"
              value={from}
              max={to}
              onChange={(e) => {
                if (e.target.value) {
                  setFrom(e.target.value);
                  setPreset(null);
                }
              }}
            />
          </div>
          <div className="field auto">
            <label htmlFor="ins-to">To</label>
            <input
              id="ins-to"
              className="input"
              type="date"
              value={to}
              min={from}
              onChange={(e) => {
                if (e.target.value) {
                  setTo(e.target.value);
                  setPreset(null);
                }
              }}
            />
          </div>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={load}
            disabled={loading}
            title="Reload insights"
          >
            <Icon name="refresh" size={15} />
            Refresh
          </button>
        </div>
        <div className="toolbar-group">
          {PRESETS.map((days) => (
            <button
              key={days}
              type="button"
              className={`btn btn-sm ${preset === days ? "btn-primary" : "btn-ghost"}`}
              onClick={() => applyPreset(days)}
            >
              Last {days} days
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="card">
          <Loading label="Crunching numbers…" />
        </div>
      ) : !summary ? null : (
        <>
          <div className="stat-grid">
            <StatCard
              label="Waste %"
              value={summary.waste_pct === null ? "—" : `${formatNumber(summary.waste_pct)}%`}
              tone={wasteTone(summary.waste_pct)}
              sub={`${summary.total_wasted} wasted of ${summary.total_prepared} prepared`}
            />
            <StatCard
              label="Stockout rate"
              value={
                summary.stockout_rate === null ? "—" : `${formatNumber(summary.stockout_rate)}%`
              }
              tone={stockoutTone(summary.stockout_rate)}
              sub={`${summary.total_records} item-days recorded`}
            />
            <StatCard
              label="Total sold"
              value={summary.total_sold}
              sub={`${summary.total_prepared} prepared in this range`}
            />
            <StatCard
              label="Forecast sMAPE"
              value={hasForecastAccuracy ? `${formatNumber(forecast.smape)}%` : "—"}
              tone={hasForecastAccuracy ? (forecast.smape <= 15 ? "good" : forecast.smape <= 30 ? "warn" : "bad") : undefined}
              sub={
                hasForecastAccuracy
                  ? `WMAE ${formatNumber(forecast.wmae)} · bias ${formatNumber(forecast.bias_pct)}% · ${forecast.evaluated_pairs} pairs`
                  : "No forecast-vs-actual pairs in this range yet"
              }
            />
          </div>

          <Banner tone="neutral" icon="calendar">
            Showing <strong>{formatDate(from)}</strong> to <strong>{formatDate(to)}</strong> — waste is
            calculated only for rows that include a prepared quantity.
          </Banner>

          <div className="stack">
            <div className="card">
              <div className="card-head">
                <div>
                  <h2 className="card-title">Sold vs wasted by day</h2>
                  <p className="card-sub">
                    Daily totals across all items in the selected range.
                  </p>
                </div>
              </div>
              <div className="card-body">
                {daily.length === 0 ? (
                  <EmptyState icon="chart" title="No sales in this range">
                    Pick a wider date range or record sales first.
                  </EmptyState>
                ) : (
                  <div className="chart-box">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={daily} margin={{ top: 8, right: 8, left: -10, bottom: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e6e1d6" />
                        <XAxis
                          dataKey="date"
                          tickFormatter={shortDate}
                          tick={{ fontSize: 11, fill: "#5b665e" }}
                          tickLine={false}
                          axisLine={{ stroke: "#d6cfc0" }}
                          minTickGap={8}
                        />
                        <YAxis
                          tick={{ fontSize: 11, fill: "#5b665e" }}
                          tickLine={false}
                          axisLine={false}
                          allowDecimals={false}
                        />
                        <Tooltip
                          labelFormatter={(label) =>
                            formatDate(label, { weekday: "short", day: "numeric", month: "short" })
                          }
                          contentStyle={{
                            borderRadius: 12,
                            border: "1px solid #e6e1d6",
                            fontSize: 12.5,
                            boxShadow: "0 10px 30px -12px rgba(0,0,0,.2)",
                          }}
                        />
                        <Legend wrapperStyle={{ fontSize: 12.5 }} />
                        <Bar dataKey="sold" name="Sold" fill="#16a34a" radius={[5, 5, 0, 0]} maxBarSize={30} />
                        <Bar dataKey="wasted" name="Wasted" fill="#f59e0b" radius={[5, 5, 0, 0]} maxBarSize={30} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>
            </div>

            <div className="card">
              <div className="card-head">
                <div>
                  <h2 className="card-title">Top wasted items</h2>
                  <p className="card-sub">
                    Where over-prep cost the most in this range.
                  </p>
                </div>
                <span className="badge badge-gray">{topWasted.length}</span>
              </div>
              <div className="card-body">
                {topWasted.length === 0 ? (
                  <EmptyState icon="spark" title="No waste recorded">
                    Nothing was left over in this range.
                  </EmptyState>
                ) : (
                  <>
                    <div
                      className="chart-box"
                      style={{ height: Math.max(170, topWasted.length * 54 + 30) }}
                    >
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={topWasted}
                          layout="vertical"
                          margin={{ top: 4, right: 28, left: 8, bottom: 0 }}
                        >
                          <CartesianGrid
                            strokeDasharray="3 3"
                            horizontal={false}
                            stroke="#e6e1d6"
                          />
                          <XAxis
                            type="number"
                            allowDecimals={false}
                            tick={{ fontSize: 11, fill: "#5b665e" }}
                            tickLine={false}
                            axisLine={false}
                          />
                          <YAxis
                            type="category"
                            dataKey="item_name"
                            width={140}
                            tick={{ fontSize: 12, fill: "#1c261f" }}
                            tickLine={false}
                            axisLine={false}
                          />
                          <Tooltip
                            cursor={{ fill: "rgba(22, 163, 74, 0.06)" }}
                            contentStyle={{
                              borderRadius: 12,
                              border: "1px solid #e6e1d6",
                              fontSize: 12.5,
                              boxShadow: "0 10px 30px -12px rgba(0,0,0,.2)",
                            }}
                          />
                          <Bar dataKey="qty_wasted" name="Wasted qty" radius={[0, 6, 6, 0]} maxBarSize={26}>
                            {topWasted.map((row, index) => (
                              <Cell key={row.item_id} fill={BAR_COLORS[index % BAR_COLORS.length]} />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                    <div className="table-wrap" style={{ marginTop: 14 }}>
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Item</th>
                            <th className="right">Prepared</th>
                            <th className="right">Wasted</th>
                            <th className="right">Waste %</th>
                          </tr>
                        </thead>
                        <tbody>
                          {topWasted.map((row) => (
                            <tr key={row.item_id}>
                              <td className="cell-title">{row.item_name}</td>
                              <td className="right mono">{row.qty_prepared}</td>
                              <td className="right mono">{row.qty_wasted}</td>
                              <td className="right mono">
                                {row.waste_pct === null ? "—" : `${formatNumber(row.waste_pct)}%`}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
