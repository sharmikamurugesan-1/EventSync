import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck, RefreshCw, Sliders } from "lucide-react";
import { apiFetch } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { PaginatedResponse } from "../types/stage2";

interface InAppNotif {
  id: number;
  title: string;
  message: string;
  category: string;
  is_read: boolean;
  created_at: string;
}

interface Prefs {
  in_app_enabled: boolean;
  email_enabled: boolean;
  sms_enabled: boolean;
  whatsapp_enabled: boolean;
  event_reminders: boolean;
  volunteer_reminders: boolean;
  marketing_consent: boolean;
}

interface OutboxItem {
  id: number;
  recipient_email: string;
  notification_type: string;
  subject: string;
  channel: string;
  delivery_status: string;
  created_at: string;
}

export function CommunicationPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const isOrganizer = hasRole("super_admin", "admin", "organizer");
  const [tab, setTab] = useState<"inbox" | "preferences" | "outbox">("inbox");

  const { data: inbox } = useQuery({
    queryKey: ["in-app-notifications"],
    queryFn: () => apiFetch<PaginatedResponse<InAppNotif>>("/notifications/"),
  });

  const { data: prefs } = useQuery({
    queryKey: ["notification-prefs"],
    queryFn: () => apiFetch<Prefs>("/notifications/preferences/"),
  });

  const { data: outbox } = useQuery({
    queryKey: ["notification-outbox"],
    queryFn: () => apiFetch<PaginatedResponse<OutboxItem>>("/notifications/outbox/"),
    enabled: isOrganizer && tab === "outbox",
  });

  const markAllRead = useMutation({
    mutationFn: () => apiFetch("/notifications/mark-all-read/", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["in-app-notifications"] }),
  });

  const togglePref = useMutation({
    mutationFn: (patch: Partial<Prefs>) =>
      apiFetch("/notifications/preferences/", { method: "PATCH", body: JSON.stringify(patch) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notification-prefs"] }),
  });

  const retryOutbox = useMutation({
    mutationFn: (id: number) => apiFetch(`/notifications/outbox/${id}/retry/`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notification-outbox"] }),
  });

  return (
    <AppShell title="Communication">
      <div className="space-y-5">
        <div className="flex flex-wrap justify-between items-center gap-4">
          <div>
            <h1 className="text-2xl font-bold">Communication Centre</h1>
            <p className="text-sm text-[#A1A1AA]">In-app notifications, channel preferences, and outbox delivery history.</p>
          </div>
          {tab === "inbox" && (
            <button type="button" onClick={() => markAllRead.mutate()} className="px-3.5 py-2 rounded-xl bg-[#1E1E1E] border border-[#2A2A2A] text-xs font-semibold inline-flex items-center gap-1.5">
              <CheckCheck className="w-4 h-4 text-[#22C55E]" /> Mark All Read
            </button>
          )}
        </div>

        <div className="flex gap-2 border-b border-[#2A2A2A] pb-2">
          <button type="button" onClick={() => setTab("inbox")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "inbox" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
            Inbox
          </button>
          <button type="button" onClick={() => setTab("preferences")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "preferences" ? "bg-[#FF7A18] text-[#090909]" : "text-[#A1A1AA]"}`}>
            Preferences
          </button>
          {isOrganizer && (
            <button type="button" onClick={() => setTab("outbox")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "outbox" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
              Outbox &amp; Delivery History
            </button>
          )}
        </div>

        {tab === "inbox" && (
          <div className="space-y-3">
            {(inbox?.results || []).map((n) => (
              <div key={n.id} className={`glass-card p-4 flex justify-between items-center gap-4 ${n.is_read ? "opacity-65" : ""}`}>
                <div>
                  <div className="flex items-center gap-2">
                    <Bell className="w-4 h-4 text-[#FF7A18]" />
                    <span className="font-semibold text-sm">{n.title}</span>
                  </div>
                  <p className="text-xs text-[#A1A1AA] mt-1">{n.message}</p>
                </div>
                <span className="text-[11px] text-[#71717A]">{new Date(n.created_at).toLocaleString()}</span>
              </div>
            ))}
            {(inbox?.results || []).length === 0 && <div className="glass-card p-8 text-center text-xs text-[#71717A]">No in-app notifications yet.</div>}
          </div>
        )}

        {tab === "preferences" && prefs && (
          <div className="glass-card p-5 max-w-xl space-y-3">
            <h2 className="font-semibold text-base flex items-center gap-2"><Sliders className="w-4 h-4 text-[#FF7A18]" /> Channel &amp; Consent Preferences</h2>
            {(
              [
                ["in_app_enabled", "In-App Notifications"],
                ["email_enabled", "Email Notifications"],
                ["sms_enabled", "SMS Notifications"],
                ["whatsapp_enabled", "WhatsApp Notifications"],
                ["event_reminders", "Event Reminders"],
                ["volunteer_reminders", "Volunteer Shift Reminders"],
                ["marketing_consent", "Promotional / Optional Updates Consent"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex items-center justify-between p-3 glass-elevated text-xs cursor-pointer">
                <span>{label}</span>
                <input
                  type="checkbox"
                  checked={prefs[key]}
                  onChange={(e) => togglePref.mutate({ [key]: e.target.checked })}
                />
              </label>
            ))}
          </div>
        )}

        {tab === "outbox" && isOrganizer && (
          <div className="glass-card overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                <tr><th className="p-3.5">Recipient</th><th className="p-3.5">Type</th><th className="p-3.5">Channel</th><th className="p-3.5">Status</th><th className="p-3.5">Action</th></tr>
              </thead>
              <tbody className="divide-y divide-[#2A2A2A]">
                {(outbox?.results || []).map((o) => (
                  <tr key={o.id}>
                    <td className="p-3.5">{o.recipient_email}</td>
                    <td className="p-3.5">{o.notification_type}</td>
                    <td className="p-3.5 uppercase">{o.channel}</td>
                    <td className="p-3.5"><StatusBadge status={o.delivery_status} /></td>
                    <td className="p-3.5">
                      <button type="button" onClick={() => retryOutbox.mutate(o.id)} className="px-2.5 py-1 rounded bg-[#1E1E1E] inline-flex items-center gap-1">
                        <RefreshCw className="w-3 h-3" /> Process
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
