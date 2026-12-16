import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Ban,
  Download,
  KeyRound,
  MapPin,
  QrCode,
  RefreshCw,
  Search,
  Ticket as TicketIcon,
  UserCheck,
} from "lucide-react";
import { apiFetch, ApiError, getAccessToken } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { EventItem, PaginatedResponse, RegistrationItem } from "../types/stage2";
import type {
  AttendanceStats,
  CheckInAttemptItem,
  EventAttendanceItem,
  TicketItem,
} from "../types/stage3";

export function CheckInAndTicketsPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const isStaffOrAbove = hasRole("super_admin", "admin", "organizer", "staff");
  const isVolunteerOrAbove = hasRole("super_admin", "admin", "organizer", "staff", "volunteer");
  const canManageTickets = hasRole("super_admin", "admin", "organizer");

  const [tab, setTab] = useState<"my-tickets" | "manage-tickets" | "scanner" | "live">(
    isVolunteerOrAbove ? "scanner" : "my-tickets"
  );
  const [selectedEventId, setSelectedEventId] = useState<string>("");
  const [ticketSearch, setTicketSearch] = useState("");
  const [qrInput, setQrInput] = useState("");
  const [geoCoords, setGeoCoords] = useState<{ lat: number; lon: number; acc: number } | null>(null);
  const [geoStatus, setGeoStatus] = useState<string>("Not captured");
  const [approveGeoExc, setApproveGeoExc] = useState(false);
  const [geoExcReason, setGeoExcReason] = useState("");
  const [otpInput, setOtpInput] = useState("");
  const [otpParticipantId, setOtpParticipantId] = useState("");
  const [wsConnected, setWsConnected] = useState(false);
  const [scanResult, setScanResult] = useState<{ ok: boolean; msg: string } | null>(null);

  const { data: eventsData } = useQuery({
    queryKey: ["events-stage3"],
    queryFn: () => apiFetch<PaginatedResponse<EventItem>>("/events/"),
  });

  const { data: myTicketsData } = useQuery({
    queryKey: ["my-tickets"],
    queryFn: () => apiFetch<{ results: TicketItem[] }>("/tickets/my-tickets/"),
  });

  const { data: allTicketsData } = useQuery({
    queryKey: ["all-tickets", ticketSearch, selectedEventId],
    queryFn: () => {
      const p = new URLSearchParams();
      if (ticketSearch) p.set("search", ticketSearch);
      if (selectedEventId) p.set("event", selectedEventId);
      return apiFetch<PaginatedResponse<TicketItem>>(`/tickets/?${p.toString()}`);
    },
    enabled: isStaffOrAbove && tab === "manage-tickets",
  });

  const { data: regsForManual } = useQuery({
    queryKey: ["regs-manual", selectedEventId],
    queryFn: () => apiFetch<PaginatedResponse<RegistrationItem>>(`/registrations/?event=${selectedEventId}&status=approved`),
    enabled: isStaffOrAbove && Boolean(selectedEventId) && tab === "scanner",
  });

  const { data: attStats } = useQuery({
    queryKey: ["att-stats", selectedEventId],
    queryFn: () => apiFetch<AttendanceStats>(`/attendance/stats/?event_id=${selectedEventId}`),
    enabled: isStaffOrAbove && Boolean(selectedEventId) && tab === "live",
  });

  const { data: attList } = useQuery({
    queryKey: ["att-list", selectedEventId],
    queryFn: () => apiFetch<PaginatedResponse<EventAttendanceItem>>(`/attendance/?event=${selectedEventId}`),
    enabled: isStaffOrAbove && Boolean(selectedEventId) && tab === "live",
  });

  const { data: attemptsList } = useQuery({
    queryKey: ["checkin-attempts", selectedEventId],
    queryFn: () => apiFetch<PaginatedResponse<CheckInAttemptItem>>(`/checkin/attempts/?event=${selectedEventId}`),
    enabled: isStaffOrAbove && Boolean(selectedEventId) && tab === "live",
  });

  // WebSocket live updates for selected event
  useEffect(() => {
    if (!selectedEventId || tab !== "live" || !isStaffOrAbove) return;
    const token = getAccessToken();
    if (!token) return;
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws/checkin/${selectedEventId}/?token=${token}`);
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = () => {
      qc.invalidateQueries({ queryKey: ["att-stats", selectedEventId] });
      qc.invalidateQueries({ queryKey: ["att-list", selectedEventId] });
      qc.invalidateQueries({ queryKey: ["checkin-attempts", selectedEventId] });
    };
    return () => ws.close();
  }, [selectedEventId, tab, isStaffOrAbove, qc]);

  const downloadPdf = async (ticketId: number, ticketCode: string) => {
    const res = await fetch(`/api/v1/tickets/${ticketId}/pdf/`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${ticketCode}.pdf`;
    a.click();
  };

  const captureGeo = () => {
    if (!navigator.geolocation) {
      setGeoStatus("Geolocation not supported by browser");
      return;
    }
    setGeoStatus("Capturing...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGeoCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude, acc: pos.coords.accuracy });
        setGeoStatus(`${pos.coords.latitude.toFixed(5)}, ${pos.coords.longitude.toFixed(5)} (±${Math.round(pos.coords.accuracy)}m)`);
      },
      (err) => setGeoStatus(`Denied/Unavailable: ${err.message}`)
    );
  };

  const qrCheckIn = useMutation({
    mutationFn: () =>
      apiFetch<{ message: string }>("/checkin/qr/", {
        method: "POST",
        body: JSON.stringify({
          token: qrInput,
          event_id: Number(selectedEventId),
          latitude: geoCoords?.lat ?? null,
          longitude: geoCoords?.lon ?? null,
          accuracy_m: geoCoords?.acc ?? null,
          approve_geo_exception: approveGeoExc,
          exception_reason: geoExcReason,
        }),
      }),
    onSuccess: (res) => {
      setScanResult({ ok: true, msg: res.message });
      setQrInput("");
      qc.invalidateQueries({ queryKey: ["att-stats", selectedEventId] });
    },
    onError: (err) => setScanResult({ ok: false, msg: err instanceof ApiError ? err.message : "Check-in failed." }),
  });

  const manualCheckIn = useMutation({
    mutationFn: (regId: number) =>
      apiFetch<{ message: string }>("/checkin/manual/", {
        method: "POST",
        body: JSON.stringify({
          event_id: Number(selectedEventId),
          registration_id: regId,
          latitude: geoCoords?.lat ?? null,
          longitude: geoCoords?.lon ?? null,
          approve_geo_exception: approveGeoExc,
          exception_reason: geoExcReason || "Manual desk verification",
        }),
      }),
    onSuccess: (res) => {
      setScanResult({ ok: true, msg: res.message });
      qc.invalidateQueries({ queryKey: ["att-stats", selectedEventId] });
    },
    onError: (err) => setScanResult({ ok: false, msg: err instanceof ApiError ? err.message : "Manual check-in failed." }),
  });

  const requestOtp = useMutation({
    mutationFn: () =>
      apiFetch<{ message: string; demo_otp?: string }>("/checkin/otp/request/", {
        method: "POST",
        body: JSON.stringify({
          event_id: Number(selectedEventId),
          participant_id: otpParticipantId ? Number(otpParticipantId) : null,
          channel: "email",
        }),
      }),
    onSuccess: (res) => setScanResult({ ok: true, msg: `${res.message}${res.demo_otp ? ` (Demo OTP: ${res.demo_otp})` : ""}` }),
    onError: (err) => setScanResult({ ok: false, msg: err instanceof ApiError ? err.message : "OTP request failed." }),
  });

  const verifyOtp = useMutation({
    mutationFn: () =>
      apiFetch<{ message: string }>("/checkin/otp/verify/", {
        method: "POST",
        body: JSON.stringify({
          event_id: Number(selectedEventId),
          participant_id: otpParticipantId ? Number(otpParticipantId) : null,
          otp: otpInput,
          latitude: geoCoords?.lat ?? null,
          longitude: geoCoords?.lon ?? null,
        }),
      }),
    onSuccess: (res) => {
      setScanResult({ ok: true, msg: res.message });
      setOtpInput("");
    },
    onError: (err) => setScanResult({ ok: false, msg: err instanceof ApiError ? err.message : "OTP verification failed." }),
  });

  const ticketAction = useMutation({
    mutationFn: ({ id, action, reason }: { id: number; action: "reissue" | "revoke"; reason: string }) =>
      apiFetch(`/tickets/${id}/${action}/`, { method: "POST", body: JSON.stringify({ reason }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["all-tickets"] });
      qc.invalidateQueries({ queryKey: ["my-tickets"] });
      setScanResult({ ok: true, msg: "Ticket updated." });
    },
    onError: (err) => setScanResult({ ok: false, msg: err instanceof ApiError ? err.message : "Action failed." }),
  });

  return (
    <AppShell title="Check-in & QR">
      <div className="space-y-5">
        <div className="flex flex-wrap justify-between items-center gap-4">
          <div>
            <h1 className="text-2xl font-bold">Tickets, QR &amp; Live Check-In</h1>
            <p className="text-sm text-[#A1A1AA]">Secure e-tickets, online QR/OTP check-in, geolocation verification, and live attendance.</p>
          </div>
          <select
            value={selectedEventId}
            onChange={(e) => setSelectedEventId(e.target.value)}
            className="px-3.5 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs min-w-[220px]"
          >
            <option value="">Select Event...</option>
            {(eventsData?.results || []).map((ev) => (
              <option key={ev.id} value={ev.id}>{ev.title} ({ev.event_code})</option>
            ))}
          </select>
        </div>

        {scanResult && (
          <div className={`p-3.5 rounded-xl border text-xs flex justify-between items-center ${scanResult.ok ? "bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]" : "bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]"}`}>
            <span>{scanResult.msg}</span>
            <button type="button" onClick={() => setScanResult(null)} className="underline">Dismiss</button>
          </div>
        )}

        <div className="flex flex-wrap gap-2 border-b border-[#2A2A2A] pb-2">
          <button type="button" onClick={() => setTab("my-tickets")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "my-tickets" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
            My Tickets
          </button>
          {isVolunteerOrAbove && (
            <button type="button" onClick={() => setTab("scanner")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "scanner" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
              Check-In Desk
            </button>
          )}
          {isStaffOrAbove && (
            <>
              <button type="button" onClick={() => setTab("manage-tickets")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "manage-tickets" ? "bg-[#FF7A18] text-[#090909]" : "text-[#A1A1AA]"}`}>
                Ticket Management
              </button>
              <button type="button" onClick={() => setTab("live")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "live" ? "bg-[#22C55E] text-[#090909]" : "text-[#A1A1AA]"}`}>
                Live Attendance
              </button>
            </>
          )}
        </div>

        {/* MY TICKETS */}
        {tab === "my-tickets" && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(myTicketsData?.results || []).map((t) => (
              <div key={t.id} className="glass-card p-5 space-y-3">
                <div className="flex justify-between items-center">
                  <span className="font-mono text-xs text-[#FF9F43]">{t.ticket_code} (v{t.version})</span>
                  <StatusBadge status={t.status} />
                </div>
                <h3 className="font-bold text-base">{t.event_title}</h3>
                <div className="text-xs text-[#A1A1AA]">{t.venue_name} • {new Date(t.event_start).toLocaleString()}</div>
                {t.qr_token_value && (
                  <div className="glass-elevated p-3 text-xs space-y-1">
                    <div className="text-[#71717A]">Active QR Token (No PII embedded):</div>
                    <code className="text-[#FF9F43] break-all font-mono">{t.qr_token_value}</code>
                  </div>
                )}
                <button
                  type="button"
                  onClick={() => downloadPdf(t.id, t.ticket_code)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold"
                >
                  <Download className="w-3.5 h-3.5" /> Download PDF Ticket
                </button>
              </div>
            ))}
            {(myTicketsData?.results || []).length === 0 && (
              <div className="glass-card p-8 text-center text-xs text-[#71717A] md:col-span-2">
                <TicketIcon className="w-7 h-7 mx-auto mb-2 text-[#FF7A18]" />
                No tickets issued yet. Approved event registrations automatically receive tickets.
              </div>
            )}
          </div>
        )}

        {/* CHECK-IN DESK */}
        {tab === "scanner" && isVolunteerOrAbove && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="glass-card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-base flex items-center gap-2"><QrCode className="w-4 h-4 text-[#E53935]" /> QR Check-In</h2>
                <button type="button" onClick={captureGeo} className="px-3 py-1.5 rounded-lg bg-[#1E1E1E] border border-[#2A2A2A] text-xs inline-flex items-center gap-1.5">
                  <MapPin className="w-3.5 h-3.5 text-[#FF7A18]" /> Capture GPS
                </button>
              </div>
              <div className="text-xs text-[#71717A]">GPS Status: <span className="text-white">{geoStatus}</span></div>

              <form onSubmit={(e) => { e.preventDefault(); if (selectedEventId) qrCheckIn.mutate(); }} className="space-y-3">
                <input
                  required
                  value={qrInput}
                  onChange={(e) => setQrInput(e.target.value)}
                  placeholder="Scan or paste EVS-QR-... token"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[#101010] border border-[#2A2A2A] font-mono text-sm"
                />
                {isStaffOrAbove && (
                  <div className="glass-elevated p-3 space-y-2 text-xs">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input type="checkbox" checked={approveGeoExc} onChange={(e) => setApproveGeoExc(e.target.checked)} />
                      Approve Geolocation Exception (Authorized Staff)
                    </label>
                    {approveGeoExc && (
                      <input
                        value={geoExcReason}
                        onChange={(e) => setGeoExcReason(e.target.value)}
                        placeholder="Mandatory exception reason (min 5 chars)"
                        className="w-full px-3 py-1.5 rounded-lg bg-[#101010] border border-[#2A2A2A]"
                      />
                    )}
                  </div>
                )}
                <button type="submit" disabled={!selectedEventId || qrCheckIn.isPending} className="w-full py-2.5 rounded-xl bg-[#E53935] hover:bg-[#B91C1C] disabled:opacity-50 text-xs font-semibold text-white">
                  {qrCheckIn.isPending ? "Verifying..." : "Verify & Check In"}
                </button>
              </form>
            </div>

            <div className="space-y-4">
              {isStaffOrAbove && (
                <div className="glass-card p-5 space-y-3">
                  <h2 className="font-semibold text-base flex items-center gap-2"><UserCheck className="w-4 h-4 text-[#22C55E]" /> Manual Lookup Check-In</h2>
                  {!selectedEventId ? (
                    <p className="text-xs text-[#71717A]">Select an event above to view approved registrations.</p>
                  ) : (
                    <div className="space-y-2 max-h-48 overflow-y-auto">
                      {(regsForManual?.results || []).map((r) => (
                        <div key={r.id} className="glass-elevated p-2.5 flex justify-between items-center text-xs">
                          <div>
                            <div className="font-semibold">{r.participant_name}</div>
                            <div className="text-[#71717A]">{r.registration_code} • {r.participant_email}</div>
                          </div>
                          <button type="button" onClick={() => manualCheckIn.mutate(r.id)} className="px-3 py-1 rounded-lg bg-[#22C55E] text-[#090909] font-semibold">
                            Check In
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              <div className="glass-card p-5 space-y-3">
                <h2 className="font-semibold text-base flex items-center gap-2"><KeyRound className="w-4 h-4 text-[#FF7A18]" /> Email/SMS OTP Check-In</h2>
                {isStaffOrAbove && (
                  <input
                    value={otpParticipantId}
                    onChange={(e) => setOtpParticipantId(e.target.value)}
                    placeholder="Participant User ID (optional for self)"
                    className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs"
                  />
                )}
                <div className="flex gap-2">
                  <button type="button" disabled={!selectedEventId} onClick={() => requestOtp.mutate()} className="px-3.5 py-2 rounded-xl bg-[#1E1E1E] border border-[#2A2A2A] text-xs font-semibold">
                    Send OTP
                  </button>
                  <input
                    value={otpInput}
                    onChange={(e) => setOtpInput(e.target.value)}
                    maxLength={6}
                    placeholder="6-digit OTP"
                    className="flex-1 px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs font-mono"
                  />
                  <button type="button" disabled={!selectedEventId || otpInput.length !== 6} onClick={() => verifyOtp.mutate()} className="px-3.5 py-2 rounded-xl bg-[#FF7A18] text-[#090909] text-xs font-semibold">
                    Verify
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TICKET MANAGEMENT */}
        {tab === "manage-tickets" && isStaffOrAbove && (
          <div className="space-y-4">
            <div className="glass-card p-4 flex gap-3 items-center">
              <Search className="w-4 h-4 text-[#71717A]" />
              <input
                value={ticketSearch}
                onChange={(e) => setTicketSearch(e.target.value)}
                placeholder="Search by ticket ID, participant name, email, registration code..."
                className="flex-1 bg-transparent text-sm focus:outline-none"
              />
            </div>
            <div className="glass-card overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                  <tr><th className="p-3.5">Ticket</th><th className="p-3.5">Participant</th><th className="p-3.5">Event</th><th className="p-3.5">Status</th><th className="p-3.5">Actions</th></tr>
                </thead>
                <tbody className="divide-y divide-[#2A2A2A]">
                  {(allTicketsData?.results || []).map((t) => (
                    <tr key={t.id}>
                      <td className="p-3.5 font-mono">{t.ticket_code} (v{t.version})</td>
                      <td className="p-3.5">{t.participant_name}<div className="text-[#71717A]">{t.participant_email}</div></td>
                      <td className="p-3.5">{t.event_title}</td>
                      <td className="p-3.5"><StatusBadge status={t.status} /></td>
                      <td className="p-3.5 flex gap-2">
                        {canManageTickets && t.status === "active" && (
                          <>
                            <button type="button" onClick={() => ticketAction.mutate({ id: t.id, action: "reissue", reason: "Reissued by staff" })} className="px-2.5 py-1 rounded-lg bg-[#FF7A18]/15 text-[#FF9F43] inline-flex items-center gap-1">
                              <RefreshCw className="w-3 h-3" /> Reissue
                            </button>
                            <button type="button" onClick={() => { const r = window.prompt("Revocation reason:"); if (r) ticketAction.mutate({ id: t.id, action: "revoke", reason: r }); }} className="px-2.5 py-1 rounded-lg bg-[#EF4444]/15 text-[#EF4444] inline-flex items-center gap-1">
                              <Ban className="w-3 h-3" /> Revoke
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* LIVE ATTENDANCE */}
        {tab === "live" && isStaffOrAbove && (
          <div className="space-y-4">
            {!selectedEventId ? (
              <div className="glass-card p-8 text-center text-xs text-[#71717A]">Select an event above to monitor live WebSocket attendance.</div>
            ) : (
              <>
                <div className="flex justify-between items-center">
                  <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold ${wsConnected ? "bg-[#22C55E]/15 text-[#22C55E]" : "bg-[#F59E0B]/15 text-[#F59E0B]"}`}>
                    <Activity className="w-3.5 h-3.5" /> {wsConnected ? "Live WebSocket Connected" : "REST Polling Fallback"}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      fetch(`/api/v1/attendance/export/?event_id=${selectedEventId}`, {
                        headers: { Authorization: `Bearer ${getAccessToken()}` },
                      }).then((r) => r.blob()).then((b) => {
                        const u = URL.createObjectURL(b); const a = document.createElement("a"); a.href = u; a.download = "attendance.csv"; a.click();
                      });
                    }}
                    className="px-3.5 py-1.5 rounded-xl bg-[#1E1E1E] border border-[#2A2A2A] text-xs font-semibold inline-flex items-center gap-1.5"
                  >
                    <Download className="w-3.5 h-3.5" /> Export CSV
                  </button>
                </div>

                <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
                  <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Registrations</div><div className="text-2xl font-bold mt-1">{attStats?.total_registrations ?? 0}</div></div>
                  <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Tickets Issued</div><div className="text-2xl font-bold mt-1">{attStats?.tickets_issued ?? 0}</div></div>
                  <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Checked In</div><div className="text-2xl font-bold text-[#22C55E] mt-1">{attStats?.checked_in ?? 0}</div></div>
                  <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Remaining</div><div className="text-2xl font-bold text-[#F59E0B] mt-1">{attStats?.remaining ?? 0}</div></div>
                  <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Attendance %</div><div className="text-2xl font-bold text-[#FF7A18] mt-1">{attStats?.attendance_percentage ?? 0}%</div></div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <div className="glass-card p-4 space-y-2">
                    <h3 className="font-semibold text-sm">Checked-In Records ({attList?.results?.length || 0})</h3>
                    {(attList?.results || []).map((a) => (
                      <div key={a.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                        <div>
                          <div className="font-semibold">{a.participant_name}</div>
                          <div className="text-[#71717A]">{a.attendance_code} • {a.check_in_method.toUpperCase()} • {a.verification_status}</div>
                        </div>
                        <StatusBadge status={a.status} />
                      </div>
                    ))}
                  </div>
                  <div className="glass-card p-4 space-y-2">
                    <h3 className="font-semibold text-sm">Recent Scan Attempts ({attemptsList?.results?.length || 0})</h3>
                    {(attemptsList?.results || []).map((att) => (
                      <div key={att.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                        <div>
                          <div className="font-semibold">{att.participant_name || "Unknown"} ({att.method.toUpperCase()})</div>
                          <div className="text-[#71717A]">{att.reason || "Verified"}</div>
                        </div>
                        <StatusBadge status={att.result} />
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
