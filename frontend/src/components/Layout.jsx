import { NavLink, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../auth.jsx";
import { formatDate, todayISO } from "../utils.js";
import { Icon } from "./ui.jsx";

const NAV = [
  {
    to: "/",
    label: "Forecast",
    icon: "forecast",
    end: true,
    title: "Forecast",
    sub: "Tomorrow's prep plan by item, with the reasons behind it.",
  },
  {
    to: "/sales",
    label: "Record sales",
    icon: "sales",
    title: "Record sales",
    sub: "Log what was prepared, sold and left over for a day.",
  },
  {
    to: "/import",
    label: "Import CSV",
    icon: "upload",
    title: "Import CSV",
    sub: "Upload a day or month of sales in one file.",
  },
  {
    to: "/events",
    label: "Events & holidays",
    icon: "calendar",
    title: "Events & holidays",
    sub: "Tell the forecast about fests, exams, closures and footfall changes.",
  },
  {
    to: "/insights",
    label: "Insights",
    icon: "chart",
    title: "Insights",
    sub: "Waste, stockouts and forecast accuracy over a date range.",
  },
  {
    to: "/menu",
    label: "Menu items",
    icon: "menu",
    title: "Menu items",
    sub: "Manage the dishes the canteen forecasts and tracks.",
  },
];

function initials(name) {
  return String(name || "?")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toUpperCase())
    .join("");
}

export default function Layout() {
  const { user, logout } = useAuth();
  const { pathname } = useLocation();
  const current =
    NAV.find((item) => (item.end ? pathname === item.to : pathname.startsWith(item.to))) ||
    NAV[0];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-top">
          <div className="sidebar-brand">
            <span className="brand-mark" aria-hidden="true">
              C
            </span>
            <div>
              <strong>CanteenCast</strong>
              <span>Demand forecasting</span>
            </div>
          </div>
          <span className="badge badge-role mobile-only">{user?.role}</span>
          <button
            type="button"
            className="icon-btn mobile-only"
            onClick={logout}
            title="Sign out"
            aria-label="Sign out"
          >
            <Icon name="logout" size={16} />
          </button>
        </div>

        <nav className="nav-list" aria-label="Main navigation">
          <div className="nav-section desktop-only">Workspace</div>
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
            >
              <Icon name={item.icon} size={18} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer desktop-only">
          <div className="user-chip">
            <span className="avatar" aria-hidden="true">
              {initials(user?.name)}
            </span>
            <div className="user-meta">
              <strong>{user?.name}</strong>
              <span>{user?.email}</span>
            </div>
          </div>
          <div className="sidebar-foot-row">
            <span className="badge badge-role">{user?.role}</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={logout}>
              <Icon name="logout" size={14} />
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <h1 className="page-title">{current.title}</h1>
            <p className="page-sub">{current.sub}</p>
          </div>
          <span className="topbar-date">
            <Icon name="calendar" size={14} />
            {formatDate(todayISO(), {
              weekday: "long",
              day: "numeric",
              month: "long",
              year: "numeric",
            })}
          </span>
        </header>
        <div className="page">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
