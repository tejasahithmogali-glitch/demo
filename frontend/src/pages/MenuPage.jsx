import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Banner, EmptyState, Icon, Loading } from "../components/ui.jsx";

const EMPTY_FORM = {
  name: "",
  category: "snack",
  unit: "piece",
  shelf_life_days: "",
};

const CATEGORY_TONE = {
  breakfast: "amber",
  lunch: "green",
  snack: "purple",
  beverage: "blue",
};

const CATEGORY_SUGGESTIONS = ["breakfast", "lunch", "snack", "beverage"];
const UNIT_SUGGESTIONS = ["plate", "piece", "cup", "bottle", "bowl", "glass"];

export default function MenuPage() {
  const { isManager } = useAuth();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true);
    try {
      const list = await api("/items", { params: { include_inactive: "true" } });
      setItems(list);
    } catch (e) {
      setError(e.message || "Could not load menu items");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const activeCount = useMemo(() => items.filter((item) => item.is_active).length, [items]);

  async function addItem(e) {
    e.preventDefault();
    setError("");
    setNotice("");

    const name = form.name.trim();
    const category = form.category.trim();
    const unit = form.unit.trim();
    if (!name) {
      setError("Item name is required.");
      return;
    }
    if (!category) {
      setError("Category is required.");
      return;
    }
    if (!unit) {
      setError("Unit is required.");
      return;
    }
    const payload = { name, category, unit };
    const shelfText = String(form.shelf_life_days).trim();
    if (shelfText !== "") {
      const shelf = Number(shelfText);
      if (!Number.isInteger(shelf) || shelf < 0 || shelf > 365) {
        setError("Shelf life must be a whole number of days between 0 and 365, or blank.");
        return;
      }
      payload.shelf_life_days = shelf;
    }

    setSaving(true);
    try {
      await api("/items", { method: "POST", body: payload });
      setNotice(`Added “${name}”. Run the forecast again for it to appear in the plan.`);
      setForm(EMPTY_FORM);
      await load({ quiet: true });
    } catch (err) {
      setError(err.message || "Could not add the item");
    } finally {
      setSaving(false);
    }
  }

  async function toggleActive(item) {
    setBusyId(item.id);
    setError("");
    setNotice("");
    try {
      if (item.is_active) {
        await api(`/items/${item.id}`, { method: "DELETE" });
        setItems((prev) =>
          prev.map((row) => (row.id === item.id ? { ...row, is_active: false } : row))
        );
        setNotice(`Deactivated “${item.name}”. Its sales history is kept.`);
      } else {
        const updated = await api(`/items/${item.id}`, {
          method: "PATCH",
          body: { is_active: true },
        });
        setItems((prev) => prev.map((row) => (row.id === item.id ? updated : row)));
        setNotice(`Reactivated “${item.name}”.`);
      }
    } catch (err) {
      setError(err.message || "Could not update the item");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="stack">
      {error ? <Banner tone="danger">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {!isManager ? (
        <Banner tone="info">
          You can view the menu. Adding, deactivating or reactivating items is limited to managers
          and admins.
        </Banner>
      ) : null}

      {isManager ? (
        <form className="card" onSubmit={addItem}>
          <div className="card-head">
            <div>
              <h2 className="card-title">Add menu item</h2>
              <p className="card-sub">
                New items start with no sales history; the forecast marks them until enough days
                are recorded.
              </p>
            </div>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <div className="field">
                <label htmlFor="item-name">Name</label>
                <input
                  id="item-name"
                  className="input"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="e.g. Masala Dosa"
                  maxLength={120}
                  disabled={saving}
                />
              </div>
              <div className="field">
                <label htmlFor="item-category">Category</label>
                <input
                  id="item-category"
                  className="input"
                  list="category-options"
                  value={form.category}
                  onChange={(e) => setForm({ ...form, category: e.target.value })}
                  placeholder="breakfast, lunch, snack, beverage"
                  maxLength={60}
                  disabled={saving}
                />
                <datalist id="category-options">
                  {CATEGORY_SUGGESTIONS.map((cat) => (
                    <option key={cat} value={cat} />
                  ))}
                </datalist>
              </div>
              <div className="field">
                <label htmlFor="item-unit">Unit</label>
                <input
                  id="item-unit"
                  className="input"
                  list="unit-options"
                  value={form.unit}
                  onChange={(e) => setForm({ ...form, unit: e.target.value })}
                  placeholder="plate, piece, cup…"
                  maxLength={30}
                  disabled={saving}
                />
                <datalist id="unit-options">
                  {UNIT_SUGGESTIONS.map((unit) => (
                    <option key={unit} value={unit} />
                  ))}
                </datalist>
              </div>
              <div className="field">
                <label htmlFor="item-shelf">
                  Shelf life (days) <span className="muted">(optional)</span>
                </label>
                <input
                  id="item-shelf"
                  className="input"
                  type="number"
                  min="0"
                  max="365"
                  step="1"
                  value={form.shelf_life_days}
                  onChange={(e) => setForm({ ...form, shelf_life_days: e.target.value })}
                  placeholder="1"
                  disabled={saving}
                />
              </div>
            </div>
            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <Icon name="plus" size={16} />
                {saving ? "Adding…" : "Add item"}
              </button>
            </div>
          </div>
        </form>
      ) : null}

      <div className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Menu items</h2>
            <p className="card-sub">
              {activeCount} active · {items.length - activeCount} inactive. Deactivated items are
              hidden from forecasts and the sales sheet, but their history is kept.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => load()}
            disabled={loading}
          >
            <Icon name="refresh" size={14} />
            Refresh
          </button>
        </div>

        {loading ? (
          <Loading label="Loading menu…" />
        ) : items.length === 0 ? (
          <EmptyState icon="menu" title="No menu items yet">
            {isManager
              ? "Add your first dish above to start recording sales and forecasting."
              : "A manager needs to add menu items first."}
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Item</th>
                  <th>Category</th>
                  <th>Unit</th>
                  <th className="right">Shelf life</th>
                  <th>Status</th>
                  {isManager ? <th className="right">Actions</th> : null}
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id} style={item.is_active ? undefined : { opacity: 0.72 }}>
                    <td className="cell-title">{item.name}</td>
                    <td>
                      <span className={`badge badge-${CATEGORY_TONE[item.category] || "gray"}`}>
                        {item.category}
                      </span>
                    </td>
                    <td>{item.unit}</td>
                    <td className="right mono">
                      {item.shelf_life_days === null ? "—" : `${item.shelf_life_days} d`}
                    </td>
                    <td>
                      {item.is_active ? (
                        <span className="badge badge-green">Active</span>
                      ) : (
                        <span className="badge badge-gray">Inactive</span>
                      )}
                    </td>
                    {isManager ? (
                      <td className="right">
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          onClick={() => toggleActive(item)}
                          disabled={busyId === item.id}
                          title={
                            item.is_active
                              ? "Hide from forecasts and sales entry (history is kept)"
                              : "Show in forecasts and sales entry again"
                          }
                        >
                          {busyId === item.id
                            ? "Working…"
                            : item.is_active
                              ? "Deactivate"
                              : "Reactivate"}
                        </button>
                      </td>
                    ) : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
