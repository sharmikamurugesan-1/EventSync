import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CalendarDays,
  CheckCircle2,
  Copy,
  Eye,
  Plus,
  Search,
  Send,
  Settings2,
  XCircle,
} from "lucide-react";
import { apiFetch, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Modal } from "../components/ui/Modal";
import type { EventItem, PaginatedResponse, Venue } from "../types/stage2";

export function EventsPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const canManage = hasRole("super_admin", "admin", "organizer");
  const canApprove = hasRole("super_admin", "admin");

  const [tab, setTab] = useState<"all" | "approvals">("all");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizardStep, setWizardStep] = useState(1);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const [form, setForm] = useState({
    title: "",
    short_description: "",
    description: "",
    event_type: "workshop",
    event_format: "in_person",
    venue: "",
    start_datetime: "",
    end_datetime: "",
    registration_open_at: "",
    registration_close_at: "",
    max_capacity: 50,
    requires_approval: false,
    waitlist_enabled: true,
    geolocation_required: true,
    geolocation_radius_m: 200,
    certificate_enabled: true,
  });

  const { data: eventsData, isLoading } = useQuery({
    queryKey: ["events", search, statusFilter],
    queryFn: () => {
      const params = new URLSearchParams();
      if (search) params.set("search", search);
      if (statusFilter) params.set("status", statusFilter);
      return apiFetch<PaginatedResponse<EventItem>>(`/events/?${params.toString()}`);
    },
  });

  const { data: pendingData } = useQuery({
    queryKey: ["events-pending"],
    queryFn: () => apiFetch<{ results: EventItem[] }>("/events/pending-approvals/"),
    enabled: canApprove,
  });

  const { data: venuesData } = useQuery({
    queryKey: ["venues-list"],
    queryFn: () => apiFetch<PaginatedResponse<Venue>>("/venues/"),
    enabled: canManage,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<EventItem>("/events/", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          venue: form.venue ? Number(form.venue) : null,
          registration_open_at: form.registration_open_at || null,
          registration_close_at: form.registration_close_at || null,
        }),
      }),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["events"] });
      setWizardOpen(false);
      setWizardStep(1);
      setFeedback({ type: "ok", msg: `Event '${created.title}' (${created.event_code}) created as Draft.` });
    },
    onError: (err) => {
      setFeedback({ type: "err", msg: err instanceof ApiError ? err.message : "Failed to create event." });
    },
  });

  const lifecycleAction = useMutation({
    mutationFn: ({ id, action, body }: { id: number; action: string; body?: object }) =>
      apiFetch<EventItem>(`/events/${id}/${action}/`, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      }),
    onSuccess: (_, vars) => {
      qc.invalidateQueries({ queryKey: ["events"] });
      qc.invalidateQueries({ queryKey: ["events-pending"] });
      setFeedback({ type: "ok", msg: `Event ${vars.action} completed.` });
    },
    onError: (err) => {
      setFeedback({ type: "err", msg: err instanceof ApiError ? err.message : "Action failed." });
    },
  });

  const events = eventsData?.results || [];
  const pendingEvents = pendingData?.results || [];

  return (
    <AppShell title="Events">
      <div className="space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Events &amp; Lifecycle</h1>
            <p className="text-sm text-[#A1A1AA]">
              Discover workshops, manage approval queues, and launch event command centres.
            </p>
          </div>
          {canManage && (
            <button
              type="button"
              onClick={() => setWizardOpen(true)}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#E53935] hover:bg-[#B91C1C] text-sm font-semibold text-white transition"
            >
              <Plus className="w-4 h-4" />
              <span>Create Event</span>
            </button>
          )}
        </div>

        {feedback && (
          <div
            className={`p-3.5 rounded-xl border text-sm flex justify-between items-center ${
              feedback.type === "ok"
                ? "bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]"
                : "bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]"
            }`}
          >
            <span>{feedback.msg}</span>
            <button type="button" onClick={() => setFeedback(null)} className="text-xs underline">
              Dismiss
            </button>
          </div>
        )}

        {canApprove && (
          <div className="flex gap-2 border-b border-[#2A2A2A] pb-2">
            <button
              type="button"
              onClick={() => setTab("all")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${
                tab === "all" ? "bg-[#E53935] text-white" : "text-[#A1A1AA] hover:text-white"
              }`}
            >
              All Events ({events.length})
            </button>
            <button
              type="button"
              onClick={() => setTab("approvals")}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${
                tab === "approvals" ? "bg-[#FF7A18] text-[#090909]" : "text-[#A1A1AA] hover:text-white"
              }`}
            >
              Approval Queue ({pendingEvents.length})
            </button>
          </div>
        )}

        {tab === "all" ? (
          <>
            <div className="glass-card p-4 flex flex-wrap gap-3 items-center">
              <div className="relative flex-1 min-w-[220px]">
                <Search className="w-4 h-4 text-[#71717A] absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search events by title or code..."
                  className="w-full pl-9 pr-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
                />
              </div>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm focus:outline-none focus:border-[#FF7A18]"
              >
                <option value="">All Statuses</option>
                <option value="draft">Draft</option>
                <option value="pending_approval">Pending Approval</option>
                <option value="published">Published</option>
                <option value="registration_closed">Registration Closed</option>
                <option value="ongoing">Ongoing</option>
                <option value="completed">Completed</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>

            {isLoading ? (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {[1, 2, 3].map((i) => (
                  <div key={i} className="glass-card p-5 h-52 animate-pulse bg-[#171717]" />
                ))}
              </div>
            ) : events.length === 0 ? (
              <div className="glass-card p-10 text-center">
                <CalendarDays className="w-8 h-8 text-[#FF7A18] mx-auto mb-2" />
                <div className="font-semibold">No events found</div>
                <p className="text-xs text-[#71717A] mt-1">Adjust filters or create a new event.</p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {events.map((ev) => (
                  <div key={ev.id} className="glass-card p-5 flex flex-col justify-between gap-4 hover:border-[#FF7A18]/40 transition">
                    <div>
                      <div className="flex items-center justify-between gap-2 mb-2.5">
                        <span className="text-[11px] font-mono text-[#71717A]">{ev.event_code}</span>
                        <StatusBadge status={ev.status} />
                      </div>
                      <h3 className="font-bold text-base text-white line-clamp-1">{ev.title}</h3>
                      <p className="text-xs text-[#A1A1AA] mt-1 line-clamp-2">
                        {ev.short_description || ev.description}
                      </p>
                      <div className="mt-3 space-y-1 text-xs text-[#A1A1AA]">
                        <div>Format: <span className="text-white capitalize">{ev.event_format.replace("_", " ")}</span></div>
                        <div>Venue: <span className="text-white">{ev.venue_name || "Online / TBD"}</span></div>
                        <div>
                          Seats: <span className="text-[#FF9F43] font-semibold">{ev.approved_registrations_count}/{ev.max_capacity}</span>
                          {ev.waitlist_count > 0 && <span className="ml-2 text-[#71717A]">({ev.waitlist_count} waitlisted)</span>}
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-2 pt-3 border-t border-[#2A2A2A]">
                      <Link
                        to={`/events/${ev.id}`}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1E1E1E] hover:bg-[#2A2A2A] text-xs font-medium"
                      >
                        <Eye className="w-3.5 h-3.5" /> View
                      </Link>
                      {canManage && (
                        <>
                          <Link
                            to={`/events/${ev.id}/command`}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#E53935]/15 text-[#FF9F43] hover:bg-[#E53935]/25 text-xs font-semibold"
                          >
                            <Settings2 className="w-3.5 h-3.5" /> Command
                          </Link>
                          {ev.status === "draft" && (
                            <button
                              type="button"
                              onClick={() =>
                                lifecycleAction.mutate({
                                  id: ev.id,
                                  action: ev.requires_approval ? "submit" : "publish",
                                })
                              }
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#22C55E]/15 text-[#22C55E] text-xs font-semibold"
                            >
                              <Send className="w-3 h-3" /> {ev.requires_approval ? "Submit" : "Publish"}
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => lifecycleAction.mutate({ id: ev.id, action: "clone" })}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#1E1E1E] text-[#A1A1AA] hover:text-white text-xs"
                            title="Clone event"
                          >
                            <Copy className="w-3 h-3" />
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="glass-card overflow-hidden">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#101010] border-b border-[#2A2A2A] text-xs uppercase text-[#71717A]">
                <tr>
                  <th className="p-3.5">Event</th>
                  <th className="p-3.5">Organiser</th>
                  <th className="p-3.5">Capacity</th>
                  <th className="p-3.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2A2A2A]">
                {pendingEvents.map((ev) => (
                  <tr key={ev.id}>
                    <td className="p-3.5">
                      <div className="font-semibold text-white">{ev.title}</div>
                      <div className="text-xs text-[#71717A]">{ev.event_code}</div>
                    </td>
                    <td className="p-3.5 text-xs text-[#A1A1AA]">{ev.organiser_name}</td>
                    <td className="p-3.5 text-xs">{ev.max_capacity}</td>
                    <td className="p-3.5 flex gap-2">
                      <button
                        type="button"
                        onClick={() => lifecycleAction.mutate({ id: ev.id, action: "approve", body: { notes: "Approved via queue" } })}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#22C55E] text-[#090909] font-semibold text-xs"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" /> Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          const reason = window.prompt("Enter rejection reason:");
                          if (reason) lifecycleAction.mutate({ id: ev.id, action: "reject", body: { reason } });
                        }}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/30 text-xs font-semibold"
                      >
                        <XCircle className="w-3.5 h-3.5" /> Reject
                      </button>
                    </td>
                  </tr>
                ))}
                {pendingEvents.length === 0 && (
                  <tr>
                    <td colSpan={4} className="p-8 text-center text-xs text-[#71717A]">
                      No events pending approval.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        <Modal open={wizardOpen} title={`Create Event Wizard (Step ${wizardStep}/3)`} onClose={() => setWizardOpen(false)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (wizardStep < 3) setWizardStep((s) => s + 1);
              else createMutation.mutate();
            }}
            className="space-y-4"
          >
            {wizardStep === 1 && (
              <>
                <div>
                  <label className="block text-xs text-[#A1A1AA] mb-1">Event Title *</label>
                  <input
                    required
                    value={form.title}
                    onChange={(e) => setForm({ ...form, title: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-[#A1A1AA] mb-1">Short Description</label>
                  <input
                    value={form.short_description}
                    onChange={(e) => setForm({ ...form, short_description: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs text-[#A1A1AA] mb-1">Full Description *</label>
                  <textarea
                    required
                    rows={3}
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">Type</label>
                    <select
                      value={form.event_type}
                      onChange={(e) => setForm({ ...form, event_type: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    >
                      <option value="workshop">Workshop</option>
                      <option value="seminar">Seminar</option>
                      <option value="bootcamp">Bootcamp</option>
                      <option value="conference">Conference</option>
                      <option value="community">Community</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">Format</label>
                    <select
                      value={form.event_format}
                      onChange={(e) => setForm({ ...form, event_format: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    >
                      <option value="in_person">In-Person</option>
                      <option value="online">Online</option>
                      <option value="hybrid">Hybrid</option>
                    </select>
                  </div>
                </div>
              </>
            )}

            {wizardStep === 2 && (
              <>
                <div>
                  <label className="block text-xs text-[#A1A1AA] mb-1">Venue</label>
                  <select
                    value={form.venue}
                    onChange={(e) => setForm({ ...form, venue: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                  >
                    <option value="">No physical venue / Online</option>
                    {(venuesData?.results || []).map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.name} ({v.city} • Cap {v.capacity})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">Start Date &amp; Time *</label>
                    <input
                      type="datetime-local"
                      required
                      value={form.start_datetime}
                      onChange={(e) => setForm({ ...form, start_datetime: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">End Date &amp; Time *</label>
                    <input
                      type="datetime-local"
                      required
                      value={form.end_datetime}
                      onChange={(e) => setForm({ ...form, end_datetime: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">Reg Opens</label>
                    <input
                      type="datetime-local"
                      value={form.registration_open_at}
                      onChange={(e) => setForm({ ...form, registration_open_at: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">Reg Closes</label>
                    <input
                      type="datetime-local"
                      value={form.registration_close_at}
                      onChange={(e) => setForm({ ...form, registration_close_at: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    />
                  </div>
                </div>
              </>
            )}

            {wizardStep === 3 && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">Max Capacity *</label>
                    <input
                      type="number"
                      min={1}
                      required
                      value={form.max_capacity}
                      onChange={(e) => setForm({ ...form, max_capacity: Number(e.target.value) })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-[#A1A1AA] mb-1">Geo Radius (m)</label>
                    <input
                      type="number"
                      min={10}
                      value={form.geolocation_radius_m}
                      onChange={(e) => setForm({ ...form, geolocation_radius_m: Number(e.target.value) })}
                      className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm"
                    />
                  </div>
                </div>
                <div className="space-y-2 text-xs text-[#A1A1AA]">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={form.requires_approval}
                      onChange={(e) => setForm({ ...form, requires_approval: e.target.checked })}
                    />
                    Require Admin approval before publishing
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={form.waitlist_enabled}
                      onChange={(e) => setForm({ ...form, waitlist_enabled: e.target.checked })}
                    />
                    Enable FIFO Waitlist (12-hour confirmation window)
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={form.certificate_enabled}
                      onChange={(e) => setForm({ ...form, certificate_enabled: e.target.checked })}
                    />
                    Enable Certificates
                  </label>
                </div>
              </>
            )}

            <div className="flex justify-between pt-3 border-t border-[#2A2A2A]">
              {wizardStep > 1 ? (
                <button
                  type="button"
                  onClick={() => setWizardStep((s) => s - 1)}
                  className="px-4 py-2 rounded-xl bg-[#1E1E1E] text-xs font-semibold"
                >
                  Back
                </button>
              ) : (
                <div />
              )}
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="px-4 py-2 rounded-xl bg-[#E53935] hover:bg-[#B91C1C] text-xs font-semibold text-white"
              >
                {wizardStep < 3 ? "Next" : createMutation.isPending ? "Creating..." : "Create Draft Event"}
              </button>
            </div>
          </form>
        </Modal>
      </div>
    </AppShell>
  );
}
