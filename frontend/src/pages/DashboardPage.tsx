import { useQuery } from "@tanstack/react-query";
import { Activity, CheckCircle2, Shield, Users } from "lucide-react";
import { apiFetch } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";

interface HealthResponse {
  status: string;
  database: string;
  timezone: string;
  server_time_ist: string;
  api_version: string;
}

export function DashboardPage() {
  const { user } = useAuth();
  const { data: health, isLoading } = useQuery({
    queryKey: ["system-health"],
    queryFn: () => apiFetch<HealthResponse>("/health/"),
  });

  return (
    <AppShell title="Dashboard">
      <div className="space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">
              Welcome, {user?.full_name}
            </h1>
            <p className="text-sm text-[#A1A1AA] mt-1">
              Role-scoped Enterprise Operations Shell • Phase 1 &amp; 2 Foundation Active
            </p>
          </div>
          <a
            href="/api/v1/docs/"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#1E1E1E] hover:bg-[#2A2A2A] border border-[#2A2A2A] text-xs font-semibold text-[#FF9F43]"
          >
            OpenAPI Docs (/api/v1/docs/)
          </a>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Backend Health</span>
              <Activity className="w-4 h-4 text-[#22C55E]" />
            </div>
            <div className="text-xl font-bold mt-2">
              {isLoading ? "Checking..." : health?.status?.toUpperCase() || "UNKNOWN"}
            </div>
            <div className="text-xs text-[#71717A] mt-1">
              DB: {health?.database || "—"} • API {health?.api_version || "v1"}
            </div>
          </div>

          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Active Role</span>
              <Shield className="w-4 h-4 text-[#E53935]" />
            </div>
            <div className="text-xl font-bold mt-2 capitalize">
              {user?.primary_role.replace("_", " ")}
            </div>
            <div className="text-xs text-[#71717A] mt-1">
              Organisation: {user?.organisation_name || "Default"}
            </div>
          </div>

          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Email Status</span>
              <CheckCircle2 className="w-4 h-4 text-[#FF7A18]" />
            </div>
            <div className="text-xl font-bold mt-2">
              {user?.is_email_verified ? "Verified" : "Pending"}
            </div>
            <div className="text-xs text-[#71717A] mt-1">{user?.email}</div>
          </div>

          <div className="glass-card p-5">
            <div className="flex items-center justify-between text-xs text-[#A1A1AA]">
              <span>Business Timezone</span>
              <Users className="w-4 h-4 text-[#3B82F6]" />
            </div>
            <div className="text-xl font-bold mt-2">{health?.timezone || "Asia/Kolkata"}</div>
            <div className="text-xs text-[#71717A] mt-1">
              {health?.server_time_ist || "IST"}
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
