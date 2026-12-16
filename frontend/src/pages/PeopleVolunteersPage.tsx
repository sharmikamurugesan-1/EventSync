import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Calendar, Check, Clock, Plus, Users, X } from "lucide-react";
import { apiFetch, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Modal } from "../components/ui/Modal";
import type { EventItem, PaginatedResponse } from "../types/stage2";

interface VolunteerProfileItem {
  id: number;
  user: number;
  public_id: string;
  full_name: string;
  email: string;
  availability: string;
  preferred_location: string;
  skills: string[];
  is_active: boolean;
}

interface VolunteerShiftItem {
  id: number;
  shift_code: string;
  event: number;
  event_title: string;
  volunteer: number;
  volunteer_name: string;
  title: string;
  assigned_role: string;
  start_time: string;
  end_time: string;
  status: string;
  attendance_status: string;
}

export function PeopleVolunteersPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const canManage = hasRole("super_admin", "admin", "organizer");
  const isVolunteer = hasRole("volunteer");

  const [tab, setTab] = useState<"my-dashboard" | "directory" | "shifts">(
    canManage ? "directory" : "my-dashboard"
  );
  const [shiftModal, setShiftModal] = useState(false);
  const [shiftForm, setShiftForm] = useState({
    event: "",
    volunteer: "",
    title: "",
    assigned_role: "Check-In Desk",
    start_time: "",
    end_time: "",
    instructions: "",
  });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const { data: myDash } = useQuery({
    queryKey: ["vol-my-dash"],
    queryFn: () =>
      apiFetch<{
        profile: VolunteerProfileItem | null;
        assigned_events: Array<{ id: number; event_code: string; title: string; status: string }>;
        shifts: VolunteerShiftItem[];
      }>("/volunteers/my-dashboard/"),
    enabled: isVolunteer || tab === "my-dashboard",
  });

  const { data: volsData } = useQuery({
    queryKey: ["volunteers-dir"],
    queryFn: () => apiFetch<PaginatedResponse<VolunteerProfileItem>>("/volunteers/"),
    enabled: canManage || hasRole("staff"),
  });

  const { data: shiftsData } = useQuery({
    queryKey: ["volunteer-shifts"],
    queryFn: () => apiFetch<PaginatedResponse<VolunteerShiftItem>>("/volunteers/shifts/"),
  });

  const { data: eventsData } = useQuery({
    queryKey: ["events-vol"],
    queryFn: () => apiFetch<PaginatedResponse<EventItem>>("/events/"),
    enabled: canManage,
  });

  const createShift = useMutation({
    mutationFn: () =>
      apiFetch("/volunteers/shifts/", {
        method: "POST",
        body: JSON.stringify({
          ...shiftForm,
          event: Number(shiftForm.event),
          volunteer: Number(shiftForm.volunteer),
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["volunteer-shifts"] });
      setShiftModal(false);
      setMsg({ ok: true, text: "Shift created and invitation sent." });
    },
    onError: (err) => setMsg({ ok: false, text: err instanceof ApiError ? err.message : "Failed to create shift." }),
  });

  const shiftAction = useMutation({
    mutationFn: ({ id, action, body }: { id: number; action: string; body?: object }) =>
      apiFetch(`/volunteers/shifts/${id}/${action}/`, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["volunteer-shifts"] });
      qc.invalidateQueries({ queryKey: ["vol-my-dash"] });
      setMsg({ ok: true, text: "Shift updated." });
    },
    onError: (err) => setMsg({ ok: false, text: err instanceof ApiError ? err.message : "Action failed." }),
  });

  return (
    <AppShell title="People & Volunteers">
      <div className="space-y-5">
        <div className="flex flex-wrap justify-between items-center gap-4">
          <div>
            <h1 className="text-2xl font-bold">Volunteers &amp; Shift Operations</h1>
            <p className="text-sm text-[#A1A1AA]">Manage volunteer profiles, event assignments, and conflict-free shifts.</p>
          </div>
          {canManage && (
            <button
              type="button"
              onClick={() => setShiftModal(true)}
              className="px-4 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Plus className="w-4 h-4" /> Create Shift
            </button>
          )}
        </div>

        {msg && (
          <div className={`p-3 rounded-xl border text-xs ${msg.ok ? "bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]" : "bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]"}`}>
            {msg.text}
          </div>
        )}

        <div className="flex gap-2 border-b border-[#2A2A2A] pb-2">
          {canManage && (
            <button type="button" onClick={() => setTab("directory")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "directory" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
              Volunteer Directory
            </button>
          )}
          <button type="button" onClick={() => setTab("shifts")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "shifts" ? "bg-[#FF7A18] text-[#090909]" : "text-[#A1A1AA]"}`}>
            Shift Management
          </button>
          <button type="button" onClick={() => setTab("my-dashboard")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "my-dashboard" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
            My Volunteer Dashboard
          </button>
        </div>

        {tab === "directory" && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {(volsData?.results || []).map((v) => (
              <div key={v.id} className="glass-card p-5 space-y-2">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-mono text-[#71717A]">{v.public_id}</span>
                  <StatusBadge status={v.is_active ? "approved" : "cancelled"} />
                </div>
                <h3 className="font-bold text-base flex items-center gap-2"><Users className="w-4 h-4 text-[#FF7A18]" /> {v.full_name}</h3>
                <div className="text-xs text-[#A1A1AA]">{v.email}</div>
                <div className="text-xs text-[#71717A]">Availability: <span className="text-white capitalize">{v.availability}</span></div>
              </div>
            ))}
            {(volsData?.results || []).length === 0 && (
              <div className="glass-card p-8 text-center text-xs text-[#71717A] md:col-span-3">No volunteer profiles registered yet.</div>
            )}
          </div>
        )}

        {tab === "shifts" && (
          <div className="glass-card overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                <tr><th className="p-3.5">Shift</th><th className="p-3.5">Event</th><th className="p-3.5">Volunteer</th><th className="p-3.5">Schedule</th><th className="p-3.5">Status</th><th className="p-3.5">Actions</th></tr>
              </thead>
              <tbody className="divide-y divide-[#2A2A2A]">
                {(shiftsData?.results || []).map((s) => (
                  <tr key={s.id}>
                    <td className="p-3.5"><div className="font-semibold text-white">{s.title}</div><div className="text-[#71717A]">{s.shift_code} • {s.assigned_role}</div></td>
                    <td className="p-3.5">{s.event_title}</td>
                    <td className="p-3.5">{s.volunteer_name}</td>
                    <td className="p-3.5">{new Date(s.start_time).toLocaleString()}</td>
                    <td className="p-3.5"><StatusBadge status={s.status} /></td>
                    <td className="p-3.5 flex gap-2">
                      {s.status === "invited" && (
                        <>
                          <button type="button" onClick={() => shiftAction.mutate({ id: s.id, action: "accept" })} className="px-2 py-1 rounded bg-[#22C55E] text-[#090909] font-semibold inline-flex items-center gap-1"><Check className="w-3 h-3" /> Accept</button>
                          <button type="button" onClick={() => shiftAction.mutate({ id: s.id, action: "reject" })} className="px-2 py-1 rounded bg-[#EF4444]/20 text-[#EF4444] inline-flex items-center gap-1"><X className="w-3 h-3" /> Reject</button>
                        </>
                      )}
                      {canManage && s.status === "accepted" && (
                        <button type="button" onClick={() => shiftAction.mutate({ id: s.id, action: "mark-attendance", body: { attendance_status: "present" } })} className="px-2.5 py-1 rounded bg-[#22C55E]/15 text-[#22C55E] font-semibold">
                          Mark Completed
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "my-dashboard" && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="glass-card p-5 space-y-3">
              <h2 className="font-semibold text-base flex items-center gap-2"><Calendar className="w-4 h-4 text-[#E53935]" /> Assigned Events</h2>
              {(myDash?.assigned_events || []).map((ev) => (
                <div key={ev.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                  <div><div className="font-semibold">{ev.title}</div><div className="text-[#71717A]">{ev.event_code}</div></div>
                  <StatusBadge status={ev.status} />
                </div>
              ))}
              {(myDash?.assigned_events || []).length === 0 && <p className="text-xs text-[#71717A]">No assigned events yet.</p>}
            </div>
            <div className="glass-card p-5 space-y-3">
              <h2 className="font-semibold text-base flex items-center gap-2"><Clock className="w-4 h-4 text-[#FF7A18]" /> My Shifts</h2>
              {(myDash?.shifts || []).map((s) => (
                <div key={s.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                  <div>
                    <div className="font-semibold">{s.title} ({s.assigned_role})</div>
                    <div className="text-[#71717A]">{s.event_title} • {new Date(s.start_time).toLocaleString()}</div>
                  </div>
                  <StatusBadge status={s.status} />
                </div>
              ))}
            </div>
          </div>
        )}

        <Modal open={shiftModal} title="Create Volunteer Shift" onClose={() => setShiftModal(false)}>
          <form onSubmit={(e) => { e.preventDefault(); createShift.mutate(); }} className="space-y-3">
            <select required value={shiftForm.event} onChange={(e) => setShiftForm({ ...shiftForm, event: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm">
              <option value="">Select Event...</option>
              {(eventsData?.results || []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
            </select>
            <select required value={shiftForm.volunteer} onChange={(e) => setShiftForm({ ...shiftForm, volunteer: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm">
              <option value="">Select Volunteer...</option>
              {(volsData?.results || []).map((v) => <option key={v.id} value={v.id}>{v.full_name}</option>)}
            </select>
            <input required placeholder="Shift Title" value={shiftForm.title} onChange={(e) => setShiftForm({ ...shiftForm, title: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
            <input placeholder="Assigned Role" value={shiftForm.assigned_role} onChange={(e) => setShiftForm({ ...shiftForm, assigned_role: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
            <div className="grid grid-cols-2 gap-3">
              <input required type="datetime-local" value={shiftForm.start_time} onChange={(e) => setShiftForm({ ...shiftForm, start_time: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <input required type="datetime-local" value={shiftForm.end_time} onChange={(e) => setShiftForm({ ...shiftForm, end_time: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
            </div>
            <button type="submit" className="w-full py-2.5 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Create Shift</button>
          </form>
        </Modal>
      </div>
    </AppShell>
  );
}
