// In dev, API calls go to /api/* and Vite proxies them to FastAPI with the /api prefix
// stripped. Keeping APIs under /api avoids collisions with SPA routes like /events and
// /sales. For a deployed backend set VITE_API_BASE_URL to its origin (e.g. https://api.example.com).
export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, status, payload) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

function clearSession() {
  localStorage.removeItem("canteen_token");
  localStorage.removeItem("canteen_user");
  window.dispatchEvent(new Event("canteen:logout"));
}

function describeDetail(detail) {
  if (!detail) return null;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((entry) => {
        const loc = Array.isArray(entry.loc) ? entry.loc.filter((part) => part !== "body").join(".") : "";
        return loc ? `${loc}: ${entry.msg}` : entry.msg;
      })
      .join("; ");
  }
  return JSON.stringify(detail);
}

/**
 * Small fetch wrapper: attaches the JWT, serialises JSON / FormData,
 * turns FastAPI error payloads into readable ApiError messages.
 */
export async function api(path, { method = "GET", body, formData, params } = {}) {
  let url = `${API_BASE}${path}`;
  if (params) {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        query.append(key, String(value));
      }
    }
    const qs = query.toString();
    if (qs) url += `?${qs}`;
  }

  const headers = {};
  const token = localStorage.getItem("canteen_token");
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload;
  if (formData) {
    payload = formData;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(url, { method, headers, body: payload });
  } catch {
    throw new ApiError("Cannot reach the backend. Is the API running?", 0, null);
  }

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login") clearSession();
    const detail = describeDetail(data && typeof data === "object" ? data.detail : data);
    throw new ApiError(detail || `Request failed (${response.status})`, response.status, data);
  }

  return data;
}
