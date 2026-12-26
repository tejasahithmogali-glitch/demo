import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api.js";
import { Banner, EmptyState, Icon, Loading } from "../components/ui.jsx";
import { formatDate, todayISO, yesterdayISO } from "../utils.js";

function emptyRow(sale) {
  if (!sale) {
    return { prepared: "", sold: "", stockout: false, existed: false, source: null };
  }
  return {
    prepared: sale.qty_prepared === null || sale.qty_prepared === undefined ? "" : String(sale.qty_prepared),
    sold: String(sale.qty_sold),
    stockout: Boolean(sale.stockout_flag),
    existed: true,
    source: sale.source,
  };
}

function sameRow(a, b) {
  if (!a || !b) return false;
  return (
    String(a.prepared) === String(b.prepared) &&
    String(a.sold) === String(b.sold) &&
    Boolean(a.stockout) === Boolean(b.stockout)
  );
}

function parseIntStrict(text) {
  const t = String(text ?? "").trim();
  if (t === "") return null;
  if (!/^\d+$/.test(t)) return NaN;
  return Number(t);
}

function validateRow(row) {
  const sold = parseIntStrict(row.sold);
  const prepared = parseIntStrict(row.prepared);
  if (sold === null) return "Enter quantity sold";
  if (Number.isNaN(sold)) return "Sold must be a whole number";
  if (prepared !== null && Number.isNaN(prepared)) return "Prepared must be a whole number or blank";
  if (prepared !== null && sold > prepared) return "Sold cannot be more than prepared";
  return null;
}

export default function SalesEntryPage() {
  const [date, setDate] = useState(yesterdayISO());
  const [items, setItems] = useState([]);
  const [rows, setRows] = useState({});
  const [saved, setSaved] = useState({});
  const [meta, setMeta] = useState({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [rowErrors, setRowErrors] = useState({});

  const load = useCallback(async (forDate) => {
    if (!forDate) return;
    setLoading(true);
    setError("");
    setNotice("");
    setRowErrors({});
    try {
      const [itemList, saleList] = await Promise.all([
        api("/items"),
        api("/sales", { params: { from: forDate, to: forDate, limit: 5000 } }),
      ]);
      const saleByItem = new Map(saleList.map((sale) => [sale.item_id, sale]));
      const nextRows = {};
      const nextSaved = {};
      const nextMeta = {};
      for (const item of itemList) {
        const sale = saleByItem.get(item.id);
        const row = emptyRow(sale);
        nextRows[item.id] = { ...row };
        nextSaved[item.id] = { ...row };
        if (sale) {
          nextMeta[item.id] = { source: sale.source, updated_at: sale.updated_at };
        }
      }
      setItems(itemList);
      setRows(nextRows);
      setSaved(nextSaved);
      setMeta(nextMeta);
    } catch (e) {
      setError(e.message || "Could not load the sales sheet");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(date);
  }, [date, load]);

  const updateRow = (itemId, field, value) => {
    setRows((prev) => ({ ...prev, [itemId]: { ...prev[itemId], [field]: value } }));
    setRowErrors((prev) => {
      if (!prev[itemId]) return prev;
      const next = { ...prev };
      delete next[itemId];
      return next;
    });
  };

  const dirtyIds = useMemo(
    () =>
      items
        .filter((item) => rows[item.id] && !sameRow(rows[item.id], saved[item.id]))
        .map((item) => item.id),
    [items, rows, saved]
  );

  const loggedCount = useMemo(
    () => items.filter((item) => saved[item.id]?.existed).length,
    [items, saved]
  );

  const dayTotals = useMemo(() => {
    let sold = 0;
    let wasted = 0;
    let stockouts = 0;
    for (const item of items) {
      const row = saved[item.id];
      if (!row || !row.existed) continue;
      const soldN = Number(row.sold) || 0;
      const prepN = parseIntStrict(row.prepared);
      sold += soldN;
      if (prepN !== null && !Number.isNaN(prepN)) wasted += Math.max(0, prepN - soldN);
      if (row.stockout) stockouts += 1;
    }
    return { sold, wasted, stockouts };
  }, [items, saved]);

  function discardChanges() {
    const next = {};
    for (const item of items) next[item.id] = { ...saved[item.id] };
    setRows(next);
    setRowErrors({});
    setError("");
  }

  async function saveDirty() {
    if (dirtyIds.length === 0 || saving) return;
    setError("");
    setNotice("");

    const clientErrors = {};
    for (const id of dirtyIds) {
      const msg = validateRow(rows[id]);
      if (msg) clientErrors[id] = msg;
    }
    if (Object.keys(clientErrors).length > 0) {
      setRowErrors(clientErrors);
      setError("Fix the highlighted rows before saving.");
      return;
    }

    setSaving(true);
    setRowErrors({});
    const nextErrors = {};
    const nextRows = { ...rows };
    const nextSaved = { ...saved };
    const nextMeta = { ...meta };
    let created = 0;
    let updated = 0;
    const failures = [];

    for (const id of dirtyIds) {
      const row = rows[id];
      const body = {
        item_id: id,
        sale_date: date,
        qty_sold: Number(String(row.sold).trim()),
        stockout_flag: Boolean(row.stockout),
      };
      if (String(row.prepared).trim() !== "") {
        body.qty_prepared = Number(String(row.prepared).trim());
      }
      try {
        const sale = await api("/sales", { method: "POST", body });
        const base = emptyRow(sale);
        if (saved[id]?.existed) updated += 1;
        else created += 1;
        nextSaved[id] = { ...base };
        nextRows[id] = { ...base };
        nextMeta[id] = { source: sale.source, updated_at: sale.updated_at };
      } catch (e) {
        const message = e.message || "Save failed";
        failures.push({ id, message });
        nextErrors[id] = message;
      }
    }

    setRows(nextRows);
    setSaved(nextSaved);
    setMeta(nextMeta);
    setRowErrors(nextErrors);
    setSaving(false);

    const savedCount = created + updated;
    if (failures.length > 0) {
      setError(
        `Saved ${savedCount} item(s), but ${failures.length} failed — see the rows highlighted below.`
      );
    } else {
      setNotice(
        `Saved ${savedCount} item(s) for ${formatDate(date)} (${created} new, ${updated} updated).`
      );
    }
  }

  const today = todayISO();

  return (
    <div>
      {error ? <Banner tone="danger">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}

      <div className="toolbar">
        <div className="toolbar-group">
          <div className="field auto">
            <label htmlFor="sales-date">Sales date</label>
            <input
              id="sales-date"
              className="input"
              type="date"
              max={today}
              value={date}
              onChange={(e) => e.target.value && setDate(e.target.value)}
              disabled={saving}
            />
          </div>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setDate(yesterdayISO())}
            disabled={saving}
          >
            Yesterday
          </button>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setDate(today)}
            disabled={saving}
          >
            Today
          </button>
        </div>
        <div className="toolbar-group">
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => load(date)}
            disabled={loading || saving}
          >
            <Icon name="refresh" size={15} />
            Reload
          </button>
        </div>
      </div>

      {loading ? (
        <div className="card">
          <Loading label="Loading sales sheet…" />
        </div>
      ) : items.length === 0 ? (
        <div className="card">
          <EmptyState icon="menu" title="No active menu items">
            Add items on the Menu page, then come back to record their sales.
          </EmptyState>
        </div>
      ) : (
        <div className="card">
          <div className="card-head">
            <div>
              <h2 className="card-title">Daily sales sheet — {formatDate(date)}</h2>
              <p className="card-sub">
                {loggedCount} of {items.length} items logged · Sold {dayTotals.sold} · Wasted{" "}
                {dayTotals.wasted} · Stockouts {dayTotals.stockouts}
              </p>
            </div>
            <div className="row">
              {dirtyIds.length > 0 ? (
                <>
                  <span className="badge badge-amber">{dirtyIds.length} unsaved</span>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={discardChanges}
                    disabled={saving}
                  >
                    Discard
                  </button>
                </>
              ) : null}
              <button
                type="button"
                className="btn btn-primary"
                onClick={saveDirty}
                disabled={saving || dirtyIds.length === 0}
              >
                {saving ? "Saving…" : dirtyIds.length ? `Save changes (${dirtyIds.length})` : "All saved"}
              </button>
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Item</th>
                  <th className="right">Prepared</th>
                  <th className="right">Sold</th>
                  <th className="right">Wasted (auto)</th>
                  <th>Ran out</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const row = rows[item.id];
                  if (!row) return null;
                  const dirty = !sameRow(row, saved[item.id]);
                  const soldN = parseIntStrict(row.sold);
                  const prepN = parseIntStrict(row.prepared);
                  const soldValid = soldN !== null && !Number.isNaN(soldN);
                  const prepValid = prepN === null || !Number.isNaN(prepN);
                  const wasted =
                    soldValid && prepValid && prepN !== null ? prepN - soldN : null;

                  let status;
                  if (rowErrors[item.id]) {
                    status = <span className="badge badge-red">Error</span>;
                  } else if (dirty) {
                    status = <span className="badge badge-amber">Unsaved</span>;
                  } else if (row.existed) {
                    status = <span className="badge badge-green">Saved</span>;
                  } else {
                    status = <span className="badge badge-gray">Not logged</span>;
                  }

                  return (
                    <tr key={item.id} className={rowErrors[item.id] ? "row-invalid" : ""}>
                      <td>
                        <div className="cell-title">{item.name}</div>
                        <div className="cell-sub">
                          {item.category} · {item.unit}
                        </div>
                        {rowErrors[item.id] ? (
                          <div className="cell-error">{rowErrors[item.id]}</div>
                        ) : null}
                      </td>
                      <td className="right">
                        <input
                          className="input input-sm qty-input"
                          type="number"
                          min="0"
                          step="1"
                          inputMode="numeric"
                          placeholder="—"
                          value={row.prepared}
                          onChange={(e) => updateRow(item.id, "prepared", e.target.value)}
                          disabled={saving}
                          aria-label={`Prepared quantity for ${item.name}`}
                        />
                      </td>
                      <td className="right">
                        <input
                          className="input input-sm qty-input"
                          type="number"
                          min="0"
                          step="1"
                          inputMode="numeric"
                          placeholder="0"
                          value={row.sold}
                          onChange={(e) => updateRow(item.id, "sold", e.target.value)}
                          disabled={saving}
                          aria-label={`Sold quantity for ${item.name}`}
                        />
                      </td>
                      <td className="right mono">
                        {wasted === null ? (
                          <span className="muted">—</span>
                        ) : wasted < 0 ? (
                          <span className="text-danger" title="Sold is more than prepared">
                            check
                          </span>
                        ) : (
                          wasted
                        )}
                      </td>
                      <td>
                        <label className="checkbox">
                          <input
                            type="checkbox"
                            checked={row.stockout}
                            onChange={(e) => updateRow(item.id, "stockout", e.target.checked)}
                            disabled={saving}
                            aria-label={`Ran out of ${item.name}`}
                          />
                        </label>
                      </td>
                      <td>
                        <div className="row" style={{ gap: 6 }}>
                          {status}
                          {!dirty && row.existed && meta[item.id]?.source ? (
                            <span className="cell-sub">
                              {meta[item.id].source === "csv" ? "CSV" : "Form"}
                            </span>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="card-foot">
            Prepared is optional — leave it blank if only the sold count is known. Wasted is
            calculated as prepared − sold. Tick <strong>Ran out</strong> when the item sold out
            before closing. Saving the same item and date again updates the existing entry.
          </div>
        </div>
      )}
    </div>
  );
}
