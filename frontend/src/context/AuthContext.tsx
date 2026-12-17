import React, { createContext, useContext, useEffect, useState } from "react";
import { apiFetch, clearTokens, getAccessToken, setTokens } from "../api/client";
import type { AuthResponse, RoleName, UserProfile } from "../types/auth";

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<UserProfile>;
  logout: () => void;
  hasRole: (...roles: RoleName[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const token = getAccessToken();
    const signedOutExplicitly = sessionStorage.getItem("eventsync_signed_out") === "1";

    if (token) {
      apiFetch<{ user: UserProfile }>("/auth/me/")
        .then((res) => setUser(res.user))
        .catch(() => {
          clearTokens();
          setUser(null);
        })
        .finally(() => setLoading(false));
      return;
    }

    if (signedOutExplicitly) {
      setLoading(false);
      return;
    }

    // Direct workspace entry: initialize default Organizer session seamlessly
    apiFetch<AuthResponse>("/auth/login/", {
      method: "POST",
      body: JSON.stringify({
        email: "organizer@eventsync.local",
        password: "Organizer@123",
      }),
    })
      .then((res) => {
        setTokens(res.access, res.refresh);
        setUser(res.user);
      })
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    sessionStorage.removeItem("eventsync_signed_out");
    const res = await apiFetch<AuthResponse>("/auth/login/", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setTokens(res.access, res.refresh);
    setUser(res.user);
    return res.user;
  };

  const logout = () => {
    sessionStorage.setItem("eventsync_signed_out", "1");
    const refresh = localStorage.getItem("eventsync_refresh_token");
    if (refresh) {
      apiFetch("/auth/logout/", {
        method: "POST",
        body: JSON.stringify({ refresh }),
      }).catch(() => {});
    }
    clearTokens();
    setUser(null);
  };

  const hasRole = (...roles: RoleName[]) => {
    if (!user) return false;
    return user.roles.some((r) => roles.includes(r));
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, hasRole }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
