import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Ban, Plus, ShieldAlert } from "lucide-react";
import { apiFetch, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Modal } from "../components/ui/Modal";
import type { EventItem, EventStats, PaginatedResponse, RegistrationQuestion, SessionItem } from "../types/stage2";

export function EventCommandCentrePage() {
  const { id } = useParams();
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const canApprove = hasRole("super_admin", "admin");

  const [cancelOpen, setCancelOpen] = useState(false);
  const [cancelReason, setCancelReason] = useState("");
  const [qLabel, setQLabel] = useState("");
  const [qType, setQType] = useState("short_text");
  const [qRequired, setQRequired] = useState(false);
  const [msg, setMsg] = useState("");

  const { data: event } = useQuery({
    queryKey: ["event", id],
    queryFn: () => apiFetch<EventItem>(`/events/${id}/`),
  });

  const { data: stats } = useQuery({
    queryKey: ["event-stats", id],
    queryFn: () => apiFetch<EventStats>(`/events/${id}/stats/`),
  });

  const { data: sessionsData } = useQuery({
    queryKey: ["event-sessions", id],
    queryFn: () => apiFetch<PaginatedResponse<SessionItem>>(`/sessions/?event=${id}`),
  });

  const { data: questionsData } = useQuery({
    queryKey: ["event-questions", id],
    queryFn: () => apiFetch<PaginatedResponse<RegistrationQuestion>>(`/registrations/questions/?event=${id}`),
  });

  const { data: activityData } = useQuery({
    queryKey: ["event-activity", id],
    queryFn: () =>
      apiFetch<{
        audit_logs: Array<{ audit_code: string; action: string; actor_role: string; result: string; created_at: string }>;
        notifications_outbox: Array<{ id: number; notification_type: string; recipient_email: string; delivery_status: string }>;
      }>(`/events/${id}/activity/`),
  });

  const transitionMutation = useMutation({
    mutationFn: ({ action, body }: { action: string; body?: object }) =>
      apiFetch<EventItem>(`/events/${id}/${action}/`, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["event", id] });
      qc.invalidateQueries({ queryKey: ["event-stats", id] });
      qc.invalidateQueries({ queryKey: ["event-activity", id] });
      setCancelOpen(false);
      setMsg("Lifecycle state updated.");
    },
    onError: (err) => setMsg(err instanceof ApiError ? err.message : "Transition failed."),
  });

  const addQuestionMutation = useMutation({
    mutationFn: () =>
      apiFetch("/registrations/questions/", {
        method: "POST",
        body: JSON.stringify({ event: Number(id), label: qLabel, field_type: qType, is_required: qRequired }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["event-questions", id] });
      setQLabel("");
      setMsg("Custom registration question added.");
    },
  });

  return (
    <AppShell title="Event Command Centre">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <Link to="/events" className="inline-flex items-center gap-1.5 text-xs text-[#A1A1AA] hover:text-white mb-2">
              <ArrowLeft className="w-3.5 h-3.5" /> Back to Events
            </Link>
            <div className="flex items-center gap-3">
              <h1 className="text-2xl font-bold">{event?.title || "Loading..."}</h1>
              {event && <StatusBadge status={event.status} />}
            </div>
            <p className="text-xs text-[#71717A] mt-1">
              {event?.event_code} • Venue: {event?.venue_name || "Online"}
            </p>
          </div>

          {event && event.status !== "cancelled" && (
            <div className="flex flex-wrap gap-2">
              {event.status === "draft" && (
                <button
                  type="button"
                  onClick={() => transitionMutation.mutate({ action: event.requires_approval ? "submit" : "publish" })}
                  className="px-3.5 py-2 rounded-xl bg-[#22C55E] text-[#090909] font-semibold text-xs"
                >
                  {event.requires_approval ? "Submit for Approval" : "Publish Event"}
                </button>
              )}
              {event.status === "pending_approval" && canApprove && (
                <button
                  type="button"
                  onClick={() => transitionMutation.mutate({ action: "approve", body: { notes: "Approved" } })}
                  className="px-3.5 py-2 rounded-xl bg-[#22C55E] text-[#090909] font-semibold text-xs"
                >
                  Approve &amp; Publish
                </button>
              )}
              {event.status === "published" && (
                <>
                  <button
                    type="button"
                    onClick={() => transitionMutation.mutate({ action: "close-registration" })}
                    className="px-3.5 py-2 rounded-xl bg-[#1E1E1E] border border-[#2A2A2A] text-xs font-semibold"
                  >
                    Close Registration
                  </button>
                  <button
                    type="button"
                    onClick={() => transitionMutation.mutate({ action: "start" })}
                    className="px-3.5 py-2 rounded-xl bg-[#3B82F6] text-white text-xs font-semibold"
                  >
                    Start Event
                  </button>
                </>
              )}
              {event.status === "ongoing" && (
                <button
                  type="button"
                  onClick={() => transitionMutation.mutate({ action: "complete" })}
                  className="px-3.5 py-2 rounded-xl bg-[#22C55E] text-[#090909] text-xs font-semibold"
                >
                  Mark Completed
                </button>
              )}
              <button
                type="button"
                onClick={() => setCancelOpen(true)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/40 text-xs font-semibold"
              >
                <Ban className="w-3.5 h-3.5" /> Cancel Event
              </button>
            </div>
          )}
        </div>

        {msg && <div className="p-3 rounded-xl bg-[#171717] border border-[#2A2A2A] text-xs text-[#FF9F43]">{msg}</div>}

        {/* Command Centre KPIs */}
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
          <div className="glass-card p-4">
            <div className="text-xs text-[#A1A1AA]">Approved</div>
            <div className="text-2xl font-bold text-[#22C55E] mt-1">{stats?.approved_count ?? 0}</div>
          </div>
          <div className="glass-card p-4">
            <div className="text-xs text-[#A1A1AA]">Pending Approvals</div>
            <div className="text-2xl font-bold text-[#F59E0B] mt-1">{stats?.pending_approval_count ?? 0}</div>
          </div>
          <div className="glass-card p-4">
            <div className="text-xs text-[#A1A1AA]">Waitlist</div>
            <div className="text-2xl font-bold text-[#FF7A18] mt-1">{stats?.waitlist_count ?? 0}</div>
          </div>
          <div className="glass-card p-4">
            <div className="text-xs text-[#A1A1AA]">Remaining Seats</div>
            <div className="text-2xl font-bold mt-1">{stats?.remaining_seats ?? 0}</div>
          </div>
          <div className="glass-card p-4">
            <div className="text-xs text-[#A1A1AA]">Capacity Utilisation</div>
            <div className="text-2xl font-bold text-[#E53935] mt-1">{stats?.capacity_utilisation_pct ?? 0}%</div>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Custom Registration Questions */}
          <div className="glass-card p-5 space-y-4">
            <h2 className="font-semibold text-base">Custom Registration Questions</h2>
            <div className="flex flex-wrap gap-2">
              <input
                value={qLabel}
                onChange={(e) => setQLabel(e.target.value)}
                placeholder="Question label (e.g., Dietary preference)"
                className="flex-1 min-w-[180px] px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs"
              />
              <select
                value={qType}
                onChange={(e) => setQType(e.target.value)}
                className="px-2.5 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs"
              >
                <option value="short_text">Short Text</option>
                <option value="long_text">Long Text</option>
                <option value="number">Number</option>
                <option value="email">Email</option>
                <option value="phone">Phone</option>
              </select>
              <label className="flex items-center gap-1 text-xs text-[#A1A1AA]">
                <input type="checkbox" checked={qRequired} onChange={(e) => setQRequired(e.target.checked)} /> Req
              </label>
              <button
                type="button"
                onClick={() => qLabel && addQuestionMutation.mutate()}
                className="px-3 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold inline-flex items-center gap-1"
              >
                <Plus className="w-3.5 h-3.5" /> Add
              </button>
            </div>
            <div className="space-y-2">
              {(questionsData?.results || []).map((q) => (
                <div key={q.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                  <span className="font-medium">{q.label}</span>
                  <span className="text-[#71717A]">{q.field_type} {q.is_required ? "• Required" : ""}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Sessions Summary */}
          <div className="glass-card p-5 space-y-3">
            <div className="flex justify-between items-center">
              <h2 className="font-semibold text-base">Sessions ({sessionsData?.results?.length || 0})</h2>
              <Link to="/venues-sessions" className="text-xs text-[#FF7A18] hover:underline">Manage Sessions →</Link>
            </div>
            {(sessionsData?.results || []).map((s) => (
              <div key={s.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                <div>
                  <div className="font-semibold text-white">{s.title}</div>
                  <div className="text-[#71717A]">{s.session_code} • Cap {s.capacity}</div>
                </div>
                <StatusBadge status={s.status} />
              </div>
            ))}
          </div>
        </div>

        {/* Audit & Notification Outbox */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="glass-card p-5 space-y-3">
            <h2 className="font-semibold text-base">Recent Audit Activity</h2>
            {(activityData?.audit_logs || []).map((l) => (
              <div key={l.audit_code} className="glass-elevated p-3 flex justify-between items-center text-xs">
                <div>
                  <div className="font-semibold">{l.action}</div>
                  <div className="text-[#71717A]">{l.audit_code} • {l.actor_role}</div>
                </div>
                <StatusBadge status={l.result} />
              </div>
            ))}
          </div>
          <div className="glass-card p-5 space-y-3">
            <h2 className="font-semibold text-base">Queued Notifications (Demo Outbox)</h2>
            {(activityData?.notifications_outbox || []).map((n) => (
              <div key={n.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                <div>
                  <div className="font-semibold">{n.notification_type}</div>
                  <div className="text-[#71717A]">{n.recipient_email}</div>
                </div>
                <span className="text-[#FF9F43]">{n.delivery_status}</span>
              </div>
            ))}
          </div>
        </div>

        <Modal open={cancelOpen} title="Cancel Event Permanently" onClose={() => setCancelOpen(false)}>
          <div className="space-y-4">
            <div className="p-3 rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/30 text-xs text-[#EF4444] flex gap-2">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              <span>Cancelling preserves all historical records, blocks new registrations, and queues notifications to affected participants and staff.</span>
            </div>
            <textarea
              rows={3}
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="Provide mandatory cancellation reason (min 5 characters)..."
              className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setCancelOpen(false)} className="px-4 py-2 rounded-xl bg-[#1E1E1E] text-xs">
                Close
              </button>
              <button
                type="button"
                onClick={() => transitionMutation.mutate({ action: "cancel", body: { reason: cancelReason } })}
                className="px-4 py-2 rounded-xl bg-[#EF4444] text-white text-xs font-semibold"
              >
                Confirm Cancellation
              </button>
            </div>
          </div>
        </Modal>
      </div>
    </AppShell>
  );
}
