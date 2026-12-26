import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import Layout from "./components/Layout.jsx";
import { Loading } from "./components/ui.jsx";
import { useAuth } from "./auth.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import ForecastPage from "./pages/ForecastPage.jsx";
import SalesEntryPage from "./pages/SalesEntryPage.jsx";
import ImportCsvPage from "./pages/ImportCsvPage.jsx";
import EventsPage from "./pages/EventsPage.jsx";
import MenuPage from "./pages/MenuPage.jsx";

// Recharts is heavy; load the insights page only when it is opened.
const InsightsPage = lazy(() => import("./pages/InsightsPage.jsx"));

function Protected({ children }) {
  const { token } = useAuth();
  if (!token) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  const { token } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={token ? <Navigate to="/" replace /> : <LoginPage />} />
      <Route
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route index element={<ForecastPage />} />
        <Route path="sales" element={<SalesEntryPage />} />
        <Route path="import" element={<ImportCsvPage />} />
        <Route path="events" element={<EventsPage />} />
        <Route
          path="insights"
          element={
            <Suspense
              fallback={
                <div className="card">
                  <Loading label="Loading insights…" />
                </div>
              }
            >
              <InsightsPage />
            </Suspense>
          }
        />
        <Route path="menu" element={<MenuPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
