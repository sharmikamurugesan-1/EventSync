import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, Mic, Plus, Clock } from "lucide-react";
import { apiFetch, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Modal } from "../components/ui/Modal";
import type { EventItem, PaginatedResponse, SessionItem, Speaker, Venue } from "../types/stage2";

export function VenuesSessionsPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const canManage = hasRole("super_admin", "admin", "organizer");

  const [tab, setTab] = useState<"venues" | "sessions" | "speakers">("venues");
  const [modalOpen, setModalOpen] = useState(false);
  const [msg, setMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const [vForm, setVForm] = useState({ name: "", address: "", city: "", capacity: 100 });
  const [sForm, setSForm] = useState({ event: "", venue: "", title: "", room_name: "", start_time: "", end_time: "", capacity: 30 });
  const [spForm, setSpForm] = useState({ event: "", name: "", designation: "", organisation_name: "", contact_email: "" });

  const { data: venuesData } = useQuery({
    queryKey: ["venues"],
    queryFn: () => apiFetch<PaginatedResponse<Venue>>("/venues/"),
  });
  const { data: sessionsData } = useQuery({
    queryKey: ["sessions"],
    queryFn: () => apiFetch<PaginatedResponse<SessionItem>>("/sessions/"),
  });
  const { data: speakersData } = useQuery({
    queryKey: ["speakers"],
    queryFn: () => apiFetch<PaginatedResponse<Speaker>>("/sessions/speakers/"),
  });
  const { data: eventsData } = useQuery({
    queryKey: ["events-for-select"],
    queryFn: () => apiFetch<PaginatedResponse<EventItem>>("/events/"),
    enabled: canManage,
  });

  const createVenue = useMutation({
    mutationFn: () => apiFetch("/venues/", { method: "POST", body: JSON.stringify(vForm) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["venues"] });
      setModalOpen(false);
      setMsg({ type: "ok", text: "Venue created." });
    },
    onError: (err) => setMsg({ type: "err", text: err instanceof ApiError ? err.message : "Failed to create venue." }),
  });

  const createSession = useMutation({
    mutationFn: () =>
      apiFetch("/sessions/", {
        method: "POST",
        body: JSON.stringify({
          ...sForm,
          event: Number(sForm.event),
          venue: sForm.venue ? Number(sForm.venue) : null,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sessions"] });
      setModalOpen(false);
      setMsg({ type: "ok", text: "Session created." });
    },
    onError: (err) => setMsg({ type: "err", text: err instanceof ApiError ? err.message : "Failed to create session." }),
  });

  const createSpeaker = useMutation({
    mutationFn: () =>
      apiFetch("/sessions/speakers/", {
        method: "POST",
        body: JSON.stringify({ ...spForm, event: Number(spForm.event) }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["speakers"] });
      setModalOpen(false);
      setMsg({ type: "ok", text: "Speaker added." });
    },
    onError: (err) => setMsg({ type: "err", text: err instanceof ApiError ? err.message : "Failed to add speaker." }),
  });

  return (
    <AppShell title="Venues & Sessions">
      <div className="space-y-5">
        <div className="flex flex-wrap justify-between items-center gap-4">
          <div>
            <h1 className="text-2xl font-bold">Venues, Sessions &amp; Speakers</h1>
            <p className="text-sm text-[#A1A1AA]">Manage physical venues, session schedules, and speaker profiles.</p>
          </div>
          {canManage && (
            <button
              type="button"
              onClick={() => setModalOpen(true)}
              className="px-4 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Plus className="w-4 h-4" />
              <span>Add {tab === "venues" ? "Venue" : tab === "sessions" ? "Session" : "Speaker"}</span>
            </button>
          )}
        </div>

        {msg && (
          <div className={`p-3 rounded-xl border text-xs ${msg.type === "ok" ? "bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]" : "bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]"}`}>
            {msg.text}
          </div>
        )}

        <div className="flex gap-2 border-b border-[#2A2A2A] pb-2">
          {(["venues", "sessions", "speakers"] as const).map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setTab(t)}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold capitalize ${
                tab === t ? "bg-[#E53935] text-white" : "text-[#A1A1AA] hover:text-white"
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {tab === "venues" && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(venuesData?.results || []).map((v) => (
              <div key={v.id} className="glass-card p-5 space-y-2">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-mono text-[#71717A]">{v.code}</span>
                  <MapPin className="w-4 h-4 text-[#FF7A18]" />
                </div>
                <h3 className="font-bold text-base">{v.name}</h3>
                <p className="text-xs text-[#A1A1AA]">{v.address}, {v.city}</p>
                <div className="text-xs text-[#FF9F43] font-semibold">Capacity: {v.capacity}</div>
              </div>
            ))}
          </div>
        )}

        {tab === "sessions" && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(sessionsData?.results || []).map((s) => (
              <div key={s.id} className="glass-card p-5 space-y-2">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-mono text-[#71717A]">{s.session_code}</span>
                  <StatusBadge status={s.status} />
                </div>
                <h3 className="font-bold text-base">{s.title}</h3>
                <div className="text-xs text-[#A1A1AA]">{s.event_title} • {s.venue_name || s.room_name || "TBD"}</div>
                <div className="text-xs text-[#71717A] flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5 text-[#FF7A18]" />
                  <span>{new Date(s.start_time).toLocaleString()} – {new Date(s.end_time).toLocaleTimeString()}</span>
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === "speakers" && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {(speakersData?.results || []).map((sp) => (
              <div key={sp.id} className="glass-card p-5 space-y-1.5">
                <div className="flex justify-between items-center">
                  <span className="text-xs font-mono text-[#71717A]">{sp.code}</span>
                  <Mic className="w-4 h-4 text-[#E53935]" />
                </div>
                <h3 className="font-bold text-base">{sp.name}</h3>
                <div className="text-xs text-[#FF9F43]">{sp.designation} {sp.organisation_name ? `@ ${sp.organisation_name}` : ""}</div>
                {sp.contact_email && <div className="text-xs text-[#71717A]">Contact: {sp.contact_email}</div>}
              </div>
            ))}
          </div>
        )}

        <Modal
          open={modalOpen}
          title={`Add ${tab === "venues" ? "Venue" : tab === "sessions" ? "Session" : "Speaker"}`}
          onClose={() => setModalOpen(false)}
        >
          {tab === "venues" && (
            <form onSubmit={(e) => { e.preventDefault(); createVenue.mutate(); }} className="space-y-3">
              <input required placeholder="Venue Name" value={vForm.name} onChange={(e) => setVForm({ ...vForm, name: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <input required placeholder="Address" value={vForm.address} onChange={(e) => setVForm({ ...vForm, address: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <div className="grid grid-cols-2 gap-3">
                <input required placeholder="City" value={vForm.city} onChange={(e) => setVForm({ ...vForm, city: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
                <input required type="number" min={1} placeholder="Capacity" value={vForm.capacity} onChange={(e) => setVForm({ ...vForm, capacity: Number(e.target.value) })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              </div>
              <button type="submit" className="w-full py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Save Venue</button>
            </form>
          )}
          {tab === "sessions" && (
            <form onSubmit={(e) => { e.preventDefault(); createSession.mutate(); }} className="space-y-3">
              <select required value={sForm.event} onChange={(e) => setSForm({ ...sForm, event: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm">
                <option value="">Select Event...</option>
                {(eventsData?.results || []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
              </select>
              <input required placeholder="Session Title" value={sForm.title} onChange={(e) => setSForm({ ...sForm, title: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <div className="grid grid-cols-2 gap-3">
                <input required type="datetime-local" value={sForm.start_time} onChange={(e) => setSForm({ ...sForm, start_time: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
                <input required type="datetime-local" value={sForm.end_time} onChange={(e) => setSForm({ ...sForm, end_time: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              </div>
              <input required type="number" min={1} placeholder="Capacity" value={sForm.capacity} onChange={(e) => setSForm({ ...sForm, capacity: Number(e.target.value) })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <button type="submit" className="w-full py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Save Session</button>
            </form>
          )}
          {tab === "speakers" && (
            <form onSubmit={(e) => { e.preventDefault(); createSpeaker.mutate(); }} className="space-y-3">
              <select required value={spForm.event} onChange={(e) => setSpForm({ ...spForm, event: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm">
                <option value="">Select Event...</option>
                {(eventsData?.results || []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
              </select>
              <input required placeholder="Speaker Name" value={spForm.name} onChange={(e) => setSpForm({ ...spForm, name: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <input placeholder="Designation" value={spForm.designation} onChange={(e) => setSpForm({ ...spForm, designation: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <input placeholder="Organisation" value={spForm.organisation_name} onChange={(e) => setSpForm({ ...spForm, organisation_name: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
              <button type="submit" className="w-full py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Save Speaker</button>
            </form>
          )}
        </Modal>
      </div>
    </AppShell>
  );
}
