import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../auth.jsx";
import { Banner, Icon } from "../components/ui.jsx";

const DEMO = [
  {
    role: "Manager",
    email: "manager@canteen.local",
    password: "Manager@123",
    desc: "Forecast, overrides, events, menu",
  },
  {
    role: "Staff",
    email: "staff@canteen.local",
    password: "Staff@123",
    desc: "Record sales, import CSV, view forecast",
  },
  {
    role: "Admin",
    email: "admin@canteen.local",
    password: "Admin@123",
    desc: "Everything, plus model retraining",
  },
];

const POINTS = [
  {
    icon: "forecast",
    title: "Forecast tomorrow, per dish",
    text: "Expected demand with a low–high range and a prep quantity the kitchen can act on.",
  },
  {
    icon: "calendar",
    title: "Holidays and events built in",
    text: "Fests, exams and closed days adjust the numbers automatically, with a reason on every card.",
  },
  {
    icon: "chart",
    title: "See waste and accuracy",
    text: "Track leftovers, stockouts and how close forecasts were to actual sales.",
  },
];

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event, creds) {
    if (event) event.preventDefault();
    const mail = (creds?.email ?? email).trim();
    const pass = creds?.password ?? password;
    if (!mail || !pass) {
      setError("Enter your email and password.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await login(mail, pass);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message || "Login failed");
    } finally {
      setBusy(false);
    }
  }

  function signInWithDemo(account) {
    setEmail(account.email);
    setPassword(account.password);
    submit(null, account);
  }

  return (
    <div className="login-page">
      <section className="login-hero">
        <div className="login-brand">
          <span className="brand-mark" aria-hidden="true">
            C
          </span>
          <span>CanteenCast</span>
        </div>

        <div>
          <h1>Stop guessing how much food to cook.</h1>
          <p className="login-lead">
            Record daily canteen sales, get tomorrow&apos;s demand forecast for every item, and
            account for holidays and campus events before the kitchen starts prep.
          </p>
          <div className="login-points">
            {POINTS.map((point) => (
              <div className="login-point" key={point.title}>
                <span className="dot">
                  <Icon name={point.icon} size={15} />
                </span>
                <div>
                  <strong>{point.title}</strong>
                  {point.text}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="login-hero-foot">
          <Icon name="spark" size={14} />
          Canteen Demand Forecasting prototype
        </div>
      </section>

      <section className="login-panel">
        <div className="login-card">
          <h2>Welcome back</h2>
          <p className="login-sub">Sign in to see the demand plan and record sales.</p>

          {error ? <Banner tone="danger">{error}</Banner> : null}

          <form className="form-stack" onSubmit={submit}>
            <div className="field">
              <label htmlFor="login-email">Email</label>
              <input
                id="login-email"
                className="input"
                type="email"
                autoComplete="username"
                placeholder="manager@canteen.local"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={busy}
              />
            </div>
            <div className="field">
              <label htmlFor="login-password">Password</label>
              <input
                id="login-password"
                className="input"
                type="password"
                autoComplete="current-password"
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={busy}
              />
            </div>
            <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={busy}>
              {busy ? <span className="spinner" aria-hidden="true" /> : null}
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <div className="demo-box">
            <div className="demo-title">Demo accounts — click to sign in</div>
            <div className="demo-list">
              {DEMO.map((account) => (
                <button
                  key={account.email}
                  type="button"
                  className="demo-btn"
                  onClick={() => signInWithDemo(account)}
                  disabled={busy}
                >
                  <div>
                    <strong>{account.role}</strong>
                    <span>{account.desc}</span>
                  </div>
                  <span className="badge badge-green">{account.email.split("@")[0]}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
