import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { Banner, EmptyState, Icon, Loading } from "../components/ui.jsx";
import { formatDate, formatNumber, todayISO, titleCase } from "../utils.js";

const EVENT_TYPES = ["holiday", "festival", "exam", "sports", "weather", "other"];

const TYPE_TONE = {
  holiday: "red",
  festival: "amber",
  exam: "blue",
  sports: "green",
  weather: "purple",
  other: "gray",
};

const EMPTY_FORM = {
  name: "",
  event_type: "festival",
  event_date: "",
  end_date: "",
  footfall_multiplier: "1.2",
  canteen_closed: false,
  notes: "",
};

function EventRow({
  ev,
  itemNames,
  isManager,
  past,
  confirmId,
  setConfirmId,
  onDelete,
  deletingId,
}) {
  const dateObj = new Date(`${ev.event_date}T00:00:00`);
  const day = dateObj.getDate();
  const month = dateObj.toLocaleDateString("en-IN", { month: "short" });
  const weekday = dateObj.toLocaleDateString("en-IN", { weekday: "short" });
  const confirming = confirmId === ev.id;

  return (
    <div className={`event-row${past ? " past" : ""}`}>
      <div className="event-date" aria-hidden="true">
        <span>{weekday}</span>
        <strong>{day}</strong>
        <span>{month}</span>
      </div>
      <div className="event-body">
        <div className="event-title">
          <span>{ev.name}</span>
          <span className={`badge badge-${TYPE_TONE[ev.event_type] || "gray"}`}>
            {ev.event_type}
          </span>
          {ev.canteen_closed ? (
            <span className="badge badge-red">Canteen closed</span>
          ) : (
            <span className="badge badge-amber">
              Footfall ×{formatNumber(ev.footfall_multiplier, 2)}
            </span>
          )}
        </div>
        {ev.notes ? <div className="event-notes">{ev.notes}</div> : null}
        <div className="event-meta">
          <span className="chip">
            {formatDate(ev.event_date, {
              weekday: "long",
              day: "numeric",
              month: "long",
              year: "numeric",
            })}
          </span>
          {(ev.items || []).map((effect) => (
            <span key={effect.item_id} className="chip chip-blue">
              {itemNames.get(effect.item_id) || `Item #${effect.item_id}`} ×
              {formatNumber(effect.multiplier, 2)}
            </span>
          ))}
        </div>
      </div>
      {isManager ? (
        <div className="event-actions">
          {confirming ? (
            <>
              <button
                type="button"
                className="btn btn-danger btn-sm"
                onClick={() => onDelete(ev.id)}
                disabled={deletingId === ev.id}
              >
                {deletingId === ev.id ? "Deleting…" : "Confirm delete"}
              </button>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setConfirmId(null)}
                disabled={deletingId === ev.id}
              >
                Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => setConfirmId(ev.id)}
              title="Delete this event day"
            >
              <Icon name="trash" size={14} />
              Delete
            </button>
          )}
        </div>
      ) : null}
    </div>
  );
}

export default function EventsPage() {
  const { isManager } = useAuth();
  const [events, setEvents] = useState([]);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState(EMPTY_FORM);
  const [itemMult, setItemMult] = useState({});
  const [showItems, setShowItems] = useState(false);
  const [saving, setSaving] = useState(false);
  const [confirmId, setConfirmId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  const load = useCallback(async ({ quiet = false } = {}) => {
    if (!quiet) setLoading(true);
    try {
      const [eventList, itemList] = await Promise.all([api("/events"), api("/items")]);
      setEvents(eventList);
      setItems(itemList);
    } catch (e) {
      setError(e.message || "Could not load events");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const itemNames = useMemo(
    () => new Map(items.map((item) => [item.id, item.name])),
    [items]
  );

  const today = todayISO();
  const upcoming = useMemo(
    () =>
      events
        .filter((ev) => ev.event_date >= today)
        .sort((a, b) => (a.event_date < b.event_date ? -1 : a.event_date > b.event_date ? 1 : a.id - b.id)),
    [events, today]
  );
  const past = useMemo(
    () =>
      events
        .filter((ev) => ev.event_date < today)
        .sort((a, b) => (a.event_date < b.event_date ? 1 : a.event_date > b.event_date ? -1 : b.id - a.id)),
    [events, today]
  );

  const effectCount = Object.values(itemMult).filter((value) => String(value).trim() !== "").length;

  async function submit(e) {
    e.preventDefault();
    setError("");
    setNotice("");

    if (!form.name.trim()) {
      setError("Event name is required.");
      return;
    }
    if (!form.event_date) {
      setError("Pick an event start date.");
      return;
    }
    const multiplier = Number(form.footfall_multiplier);
    if (!Number.isFinite(multiplier) || multiplier <= 0 || multiplier > 10) {
      setError("Footfall multiplier must be greater than 0 and at most 10.");
      return;
    }
    if (form.end_date && form.end_date < form.event_date) {
      setError("End date must be on or after the start date.");
      return;
    }

    const effects = [];
    for (const item of items) {
      const raw = String(itemMult[item.id] ?? "").trim();
      if (raw === "") continue;
      const value = Number(raw);
      if (!Number.isFinite(value) || value <= 0 || value > 10) {
        setError(`Item multiplier for ${item.name} must be greater than 0 and at most 10.`);
        return;
      }
      effects.push({ item_id: item.id, multiplier: value });
    }

    const payload = {
      name: form.name.trim(),
      event_type: form.event_type,
      event_date: form.event_date,
      footfall_multiplier: multiplier,
      canteen_closed: form.canteen_closed,
      items: effects,
    };
    if (form.end_date) payload.end_date = form.end_date;
    if (form.notes.trim()) payload.notes = form.notes.trim();

    setSaving(true);
    try {
      const created = await api("/events", { method: "POST", body: payload });
      setNotice(
        `Added “${payload.name}” for ${created.length} day${created.length > 1 ? "s" : ""}. ` +
          "Open the Forecast page for that date and re-run the forecast to apply it."
      );
      setForm({ ...EMPTY_FORM, event_date: form.event_date });
      setItemMult({});
      setConfirmId(null);
      await load({ quiet: true });
    } catch (err) {
      setError(err.message || "Could not create the event");
    } finally {
      setSaving(false);
    }
  }

  async function removeEvent(id) {
    setDeletingId(id);
    setError("");
    setNotice("");
    try {
      await api(`/events/${id}`, { method: "DELETE" });
      setEvents((prev) => prev.filter((ev) => ev.id !== id));
      setConfirmId(null);
      setNotice("Event deleted.");
    } catch (err) {
      setError(err.message || "Could not delete the event");
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="stack">
      {error ? <Banner tone="danger">{error}</Banner> : null}
      {notice ? <Banner tone="success">{notice}</Banner> : null}
      {!isManager ? (
        <Banner tone="info">
          You can view the canteen calendar. Adding or removing events is limited to managers and
          admins.
        </Banner>
      ) : null}

      {isManager ? (
        <form className="card" onSubmit={submit}>
          <div className="card-head">
            <div>
              <h2 className="card-title">Add event or holiday</h2>
              <p className="card-sub">
                Adds a footfall multiplier for that date. Closed days force every prep quantity
                to 0.
              </p>
            </div>
            <span className="badge badge-amber">
              <Icon name="plus" size={12} />
              Manager only
            </span>
          </div>
          <div className="card-body">
            <div className="form-grid">
              <div className="field">
                <label htmlFor="ev-name">Name</label>
                <input
                  id="ev-name"
                  className="input"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="e.g. Campus Fest"
                  maxLength={120}
                  disabled={saving}
                />
              </div>
              <div className="field">
                <label htmlFor="ev-type">Type</label>
                <select
                  id="ev-type"
                  className="select"
                  value={form.event_type}
                  onChange={(e) => setForm({ ...form, event_type: e.target.value })}
                  disabled={saving}
                >
                  {EVENT_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {titleCase(type)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="ev-date">Start date</label>
                <input
                  id="ev-date"
                  className="input"
                  type="date"
                  value={form.event_date}
                  onChange={(e) => setForm({ ...form, event_date: e.target.value })}
                  disabled={saving}
                />
              </div>
              <div className="field">
                <label htmlFor="ev-end">
                  End date <span className="muted">(optional)</span>
                </label>
                <input
                  id="ev-end"
                  className="input"
                  type="date"
                  min={form.event_date || undefined}
                  value={form.end_date}
                  onChange={(e) => setForm({ ...form, end_date: e.target.value })}
                  disabled={saving}
                />
              </div>
              <div className="field">
                <label htmlFor="ev-mult">Footfall multiplier</label>
                <input
                  id="ev-mult"
                  className="input"
                  type="number"
                  min="0.05"
                  max="10"
                  step="0.05"
                  value={form.footfall_multiplier}
                  onChange={(e) => setForm({ ...form, footfall_multiplier: e.target.value })}
                  disabled={saving || form.canteen_closed}
                />
                <span className="hint">1.0 = normal day, 1.4 = 40% more footfall</span>
              </div>
              <div className="field">
                <label htmlFor="ev-notes">Notes</label>
                <input
                  id="ev-notes"
                  className="input"
                  value={form.notes}
                  onChange={(e) => setForm({ ...form, notes: e.target.value })}
                  placeholder="Optional context"
                  maxLength={1000}
                  disabled={saving}
                />
              </div>
            </div>

            <div className="form-row" style={{ marginTop: 16 }}>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={form.canteen_closed}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      canteen_closed: e.target.checked,
                      footfall_multiplier: e.target.checked ? "1" : form.footfall_multiplier,
                    })
                  }
                  disabled={saving}
                />
                Canteen closed this day
              </label>
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={() => setShowItems((value) => !value)}
              >
                {showItems ? "Hide" : "Set"} item-specific multipliers
                {effectCount > 0 ? ` (${effectCount})` : ""}
              </button>
            </div>

            {showItems ? (
              <div className="item-mults">
                <p className="hint">
                  Leave blank to use the event-wide multiplier. Set a value such as 1.6 for items
                  with a bigger boost, or 0.6 for items people skip during exams.
                </p>
                <div className="item-mult-grid">
                  {items.map((item) => (
                    <div className="field" key={item.id}>
                      <label htmlFor={`im-${item.id}`}>{item.name}</label>
                      <input
                        id={`im-${item.id}`}
                        className="input input-sm"
                        type="number"
                        min="0.05"
                        max="10"
                        step="0.05"
                        placeholder="—"
                        value={itemMult[item.id] ?? ""}
                        onChange={(e) =>
                          setItemMult({ ...itemMult, [item.id]: e.target.value })
                        }
                        disabled={saving}
                      />
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                <Icon name="plus" size={16} />
                {saving ? "Adding…" : "Add event"}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  setForm(EMPTY_FORM);
                  setItemMult({});
                }}
                disabled={saving}
              >
                Clear
              </button>
            </div>
          </div>
        </form>
      ) : null}

      {loading ? (
        <div className="card">
          <Loading label="Loading events…" />
        </div>
      ) : (
        <>
          <div className="card">
            <div className="card-head">
              <div>
                <h2 className="card-title">Upcoming events &amp; holidays</h2>
                <p className="card-sub">
                  Applied automatically the next time a forecast runs for that date.
                </p>
              </div>
              <span className="badge badge-gray">{upcoming.length}</span>
            </div>
            {upcoming.length === 0 ? (
              <EmptyState icon="calendar" title="No upcoming events">
                Add fests, exams or closures so the forecast can adjust for them.
              </EmptyState>
            ) : (
              <div className="event-list">
                {upcoming.map((ev) => (
                  <EventRow
                    key={ev.id}
                    ev={ev}
                    itemNames={itemNames}
                    isManager={isManager}
                    past={false}
                    confirmId={confirmId}
                    setConfirmId={setConfirmId}
                    onDelete={removeEvent}
                    deletingId={deletingId}
                  />
                ))}
              </div>
            )}
          </div>

          {past.length > 0 ? (
            <div className="card">
              <div className="card-head">
                <div>
                  <h2 className="card-title">Past events</h2>
                  <p className="card-sub">Kept for history and backtesting.</p>
                </div>
                <span className="badge badge-gray">{past.length}</span>
              </div>
              <div className="event-list">
                {past.map((ev) => (
                  <EventRow
                    key={ev.id}
                    ev={ev}
                    itemNames={itemNames}
                    isManager={isManager}
                    past
                    confirmId={confirmId}
                    setConfirmId={setConfirmId}
                    onDelete={removeEvent}
                    deletingId={deletingId}
                  />
                ))}
              </div>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
