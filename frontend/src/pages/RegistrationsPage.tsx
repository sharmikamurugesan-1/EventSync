import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, Upload, UserPlus, XCircle } from "lucide-react";
import { API_BASE, apiFetch, ApiError, getAccessToken } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import { Modal } from "../components/ui/Modal";
import type { EventItem, ImportJobItem, PaginatedResponse, RegistrationItem, WaitlistEntryItem } from "../types/stage2";

export function RegistrationsPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const isStaffOrAbove = hasRole("super_admin", "admin", "organizer", "staff");
  const canApprove = hasRole("super_admin", "admin", "organizer");

  const [tab, setTab] = useState<"registrations" | "waitlist" | "imports">("registrations");
  const [statusFilter, setStatusFilter] = useState("");
  const [manualOpen, setManualOpen] = useState(false);
  const [manualForm, setManualForm] = useState({ event_id: "", full_name: "", email: "", phone: "" });
  const [importEventId, setImportEventId] = useState("");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [msg, setMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const { data: regsData } = useQuery({
    queryKey: ["registrations", statusFilter],
    queryFn: () => {
      const qs = statusFilter ? `?status=${statusFilter}` : "";
      return apiFetch<PaginatedResponse<RegistrationItem>>(`/registrations/${qs}`);
    },
  });

  const { data: waitlistData } = useQuery({
    queryKey: ["waitlist"],
    queryFn: () => apiFetch<PaginatedResponse<WaitlistEntryItem>>("/registrations/waitlist/"),
  });

  const { data: importsData } = useQuery({
    queryKey: ["import-jobs"],
    queryFn: () => apiFetch<PaginatedResponse<ImportJobItem>>("/registrations/imports/"),
    enabled: canApprove,
  });

  const { data: eventsData } = useQuery({
    queryKey: ["events-select"],
    queryFn: () => apiFetch<PaginatedResponse<EventItem>>("/events/"),
    enabled: isStaffOrAbove,
  });

  const regAction = useMutation({
    mutationFn: ({ id, action, body }: { id: number; action: string; body?: object }) =>
      apiFetch(`/registrations/${id}/${action}/`, {
        method: "POST",
        body: body ? JSON.stringify(body) : undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["registrations"] });
      qc.invalidateQueries({ queryKey: ["waitlist"] });
      setMsg({ type: "ok", text: "Registration updated." });
    },
    onError: (err) => setMsg({ type: "err", text: err instanceof ApiError ? err.message : "Action failed." }),
  });

  const confirmOffer = useMutation({
    mutationFn: (waitlistId: number) =>
      apiFetch(`/registrations/waitlist/${waitlistId}/confirm/`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["waitlist"] });
      qc.invalidateQueries({ queryKey: ["registrations"] });
      setMsg({ type: "ok", text: "Waitlist offer confirmed!" });
    },
    onError: (err) => setMsg({ type: "err", text: err instanceof ApiError ? err.message : "Failed to confirm." }),
  });

  const manualMutation = useMutation({
    mutationFn: () =>
      apiFetch("/registrations/manual/", {
        method: "POST",
        body: JSON.stringify({ ...manualForm, event_id: Number(manualForm.event_id) }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["registrations"] });
      setManualOpen(false);
      setMsg({ type: "ok", text: "Manual registration recorded." });
    },
    onError: (err) => setMsg({ type: "err", text: err instanceof ApiError ? err.message : "Failed." }),
  });

  const uploadImport = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("event_id", importEventId);
      if (importFile) fd.append("file", importFile);
      return apiFetch<ImportJobItem>("/registrations/imports/upload/", { method: "POST", body: fd });
    },
    onSuccess: (job) => {
      qc.invalidateQueries({ queryKey: ["import-jobs"] });
      qc.invalidateQueries({ queryKey: ["registrations"] });
      setMsg({
        type: "ok",
        text: `Import ${job.job_code}: ${job.successful_rows}/${job.total_rows} succeeded, ${job.failed_rows} failed.`,
      });
    },
    onError: (err) => setMsg({ type: "err", text: err instanceof ApiError ? err.message : "Import failed." }),
  });

  return (
    <AppShell title="Registration">
      <div className="space-y-5">
        <div className="flex flex-wrap justify-between items-center gap-4">
          <div>
            <h1 className="text-2xl font-bold">Registration &amp; Waitlist</h1>
            <p className="text-sm text-[#A1A1AA]">Manage approvals, FIFO waitlists (12h deadline), and CSV/Excel imports.</p>
          </div>
          {isStaffOrAbove && (
            <button
              type="button"
              onClick={() => setManualOpen(true)}
              className="px-4 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <UserPlus className="w-4 h-4" /> Manual Registration
            </button>
          )}
        </div>

        {msg && (
          <div className={`p-3 rounded-xl border text-xs ${msg.type === "ok" ? "bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]" : "bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]"}`}>
            {msg.text}
          </div>
        )}

        <div className="flex gap-2 border-b border-[#2A2A2A] pb-2">
          <button type="button" onClick={() => setTab("registrations")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "registrations" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
            Registrations
          </button>
          <button type="button" onClick={() => setTab("waitlist")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "waitlist" ? "bg-[#FF7A18] text-[#090909]" : "text-[#A1A1AA]"}`}>
            Waitlist
          </button>
          {canApprove && (
            <button type="button" onClick={() => setTab("imports")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "imports" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>
              Bulk CSV/Excel Import
            </button>
          )}
        </div>

        {tab === "registrations" && (
          <>
            <div className="flex gap-3">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs"
              >
                <option value="">All Statuses</option>
                <option value="pending_approval">Pending Approval</option>
                <option value="approved">Approved</option>
                <option value="waitlisted">Waitlisted</option>
                <option value="rejected">Rejected</option>
                <option value="cancelled">Cancelled</option>
              </select>
            </div>
            <div className="glass-card overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                  <tr>
                    <th className="p-3.5">Code</th>
                    <th className="p-3.5">Participant</th>
                    <th className="p-3.5">Event</th>
                    <th className="p-3.5">Source</th>
                    <th className="p-3.5">Status</th>
                    <th className="p-3.5">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#2A2A2A]">
                  {(regsData?.results || []).map((r) => (
                    <tr key={r.id}>
                      <td className="p-3.5 font-mono text-[#71717A]">{r.registration_code}</td>
                      <td className="p-3.5">
                        <div className="font-semibold text-white">{r.participant_name}</div>
                        <div className="text-[#71717A]">{r.participant_email}</div>
                      </td>
                      <td className="p-3.5">{r.event_title}</td>
                      <td className="p-3.5 capitalize">{r.source.replace("_", " ")}</td>
                      <td className="p-3.5"><StatusBadge status={r.status} /></td>
                      <td className="p-3.5 flex gap-2">
                        {canApprove && r.status === "pending_approval" && (
                          <>
                            <button type="button" onClick={() => regAction.mutate({ id: r.id, action: "approve" })} className="px-2.5 py-1 rounded-lg bg-[#22C55E] text-[#090909] font-semibold inline-flex items-center gap-1">
                              <CheckCircle2 className="w-3 h-3" /> Approve
                            </button>
                            <button type="button" onClick={() => { const reason = window.prompt("Rejection reason:"); if (reason) regAction.mutate({ id: r.id, action: "reject", body: { reason } }); }} className="px-2.5 py-1 rounded-lg bg-[#EF4444]/15 text-[#EF4444] inline-flex items-center gap-1">
                              <XCircle className="w-3 h-3" /> Reject
                            </button>
                          </>
                        )}
                        {["approved", "pending_approval", "waitlisted"].includes(r.status) && (
                          <button type="button" onClick={() => regAction.mutate({ id: r.id, action: "cancel", body: { reason: "Cancelled by user" } })} className="px-2.5 py-1 rounded-lg bg-[#1E1E1E] text-[#A1A1AA] hover:text-white">
                            Cancel
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {tab === "waitlist" && (
          <div className="glass-card overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                <tr>
                  <th className="p-3.5">Pos</th>
                  <th className="p-3.5">Participant</th>
                  <th className="p-3.5">Event</th>
                  <th className="p-3.5">Status</th>
                  <th className="p-3.5">12h Deadline</th>
                  <th className="p-3.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2A2A2A]">
                {(waitlistData?.results || []).map((w) => (
                  <tr key={w.id}>
                    <td className="p-3.5 font-bold text-[#FF9F43]">#{w.position}</td>
                    <td className="p-3.5">{w.participant_name}</td>
                    <td className="p-3.5">{w.event_title}</td>
                    <td className="p-3.5"><StatusBadge status={w.status} /></td>
                    <td className="p-3.5">{w.offer_expires_at ? new Date(w.offer_expires_at).toLocaleString() : "—"}</td>
                    <td className="p-3.5">
                      {w.status === "offered" && (
                        <button type="button" onClick={() => confirmOffer.mutate(w.id)} className="px-3 py-1 rounded-lg bg-[#22C55E] text-[#090909] font-semibold">
                          Confirm Seat
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "imports" && canApprove && (
          <div className="space-y-4">
            <form
              onSubmit={(e) => { e.preventDefault(); uploadImport.mutate(); }}
              className="glass-card p-5 flex flex-wrap gap-3 items-end"
            >
              <div>
                <label className="block text-xs text-[#A1A1AA] mb-1">Target Event</label>
                <select required value={importEventId} onChange={(e) => setImportEventId(e.target.value)} className="px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs">
                  <option value="">Select event...</option>
                  {(eventsData?.results || []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs text-[#A1A1AA] mb-1">CSV / Excel (.csv, .xlsx)</label>
                <input required type="file" accept=".csv,.xlsx" onChange={(e) => setImportFile(e.target.files?.[0] || null)} className="text-xs" />
              </div>
              <button type="submit" disabled={uploadImport.isPending} className="px-4 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold inline-flex items-center gap-1.5">
                <Upload className="w-3.5 h-3.5" /> {uploadImport.isPending ? "Importing..." : "Upload & Import"}
              </button>
            </form>

            <div className="glass-card overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                  <tr><th className="p-3.5">Job</th><th className="p-3.5">File</th><th className="p-3.5">Total</th><th className="p-3.5">Success</th><th className="p-3.5">Failed</th><th className="p-3.5">Error Report</th></tr>
                </thead>
                <tbody className="divide-y divide-[#2A2A2A]">
                  {(importsData?.results || []).map((j) => (
                    <tr key={j.id}>
                      <td className="p-3.5 font-mono">{j.job_code}</td>
                      <td className="p-3.5">{j.file_name}</td>
                      <td className="p-3.5">{j.total_rows}</td>
                      <td className="p-3.5 text-[#22C55E] font-semibold">{j.successful_rows}</td>
                      <td className="p-3.5 text-[#EF4444] font-semibold">{j.failed_rows}</td>
                      <td className="p-3.5">
                        <a
                          href={`${API_BASE}/registrations/imports/${j.id}/error-report/`}
                          onClick={(e) => {
                            e.preventDefault();
                            fetch(`${API_BASE}/registrations/imports/${j.id}/error-report/`, {
                              headers: { Authorization: `Bearer ${getAccessToken()}` },
                            })
                              .then((r) => r.blob())
                              .then((b) => {
                                const url = URL.createObjectURL(b);
                                const a = document.createElement("a");
                                a.href = url;
                                a.download = `${j.job_code}_errors.csv`;
                                a.click();
                              });
                          }}
                          className="inline-flex items-center gap-1 text-[#FF9F43] hover:underline"
                        >
                          <Download className="w-3.5 h-3.5" /> CSV
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <Modal open={manualOpen} title="Manual Staff Registration" onClose={() => setManualOpen(false)}>
          <form onSubmit={(e) => { e.preventDefault(); manualMutation.mutate(); }} className="space-y-3">
            <select required value={manualForm.event_id} onChange={(e) => setManualForm({ ...manualForm, event_id: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm">
              <option value="">Select Event...</option>
              {(eventsData?.results || []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
            </select>
            <input required placeholder="Full Name" value={manualForm.full_name} onChange={(e) => setManualForm({ ...manualForm, full_name: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
            <input required type="email" placeholder="Email Address" value={manualForm.email} onChange={(e) => setManualForm({ ...manualForm, email: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
            <input placeholder="Phone (Optional)" value={manualForm.phone} onChange={(e) => setManualForm({ ...manualForm, phone: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-sm" />
            <button type="submit" className="w-full py-2.5 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Register Participant</button>
          </form>
        </Modal>
      </div>
    </AppShell>
  );
}
