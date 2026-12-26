import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api } from "./api.js";

const AuthContext = createContext(null);

function readStoredUser() {
  try {
    return JSON.parse(localStorage.getItem("canteen_user") || "null");
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(readStoredUser);
  const [token, setToken] = useState(() => localStorage.getItem("canteen_token"));

  useEffect(() => {
    const onForcedLogout = () => {
      setUser(null);
      setToken(null);
    };
    window.addEventListener("canteen:logout", onForcedLogout);
    return () => window.removeEventListener("canteen:logout", onForcedLogout);
  }, []);

  async function login(email, password) {
    const data = await api("/auth/login", { method: "POST", body: { email, password } });
    localStorage.setItem("canteen_token", data.access_token);
    localStorage.setItem("canteen_user", JSON.stringify(data.user));
    setToken(data.access_token);
    setUser(data.user);
    return data.user;
  }

  function logout() {
    localStorage.removeItem("canteen_token");
    localStorage.removeItem("canteen_user");
    setToken(null);
    setUser(null);
  }

  const value = useMemo(
    () => ({
      user,
      token,
      login,
      logout,
      isManager: Boolean(user && (user.role === "manager" || user.role === "admin")),
      isAdmin: Boolean(user && user.role === "admin"),
    }),
    [user, token]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
