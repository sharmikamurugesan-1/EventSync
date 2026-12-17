import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CheckCircle2, Download, MessageSquare, ShieldCheck } from "lucide-react";
import { API_BASE, apiFetch, ApiError, getAccessToken } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { EventItem, PaginatedResponse } from "../types/stage2";

interface CertTemplate {
  id: number;
  event: number;
  event_title: string;
  name: string;
  title: string;
  certificate_type: string;
}

interface CertItem {
  id: number;
  certificate_number: string;
  verification_code: string;
  event_title: string;
  certificate_type: string;
  recipient_name: string;
  status: string;
  issued_at: string | null;
}

interface FeedbackItem {
  id: number;
  event_title: string;
  participant_name: string;
  rating: number;
  comments: string;
  is_anonymous: boolean;
  moderation_status: string;
}

export function CertificatesFeedbackPage() {
  const { hasRole } = useAuth();
  const qc = useQueryClient();
  const canManage = hasRole("super_admin", "admin", "organizer");

  const [tab, setTab] = useState<"my-certs" | "manage-certs" | "verify" | "feedback">(
    canManage ? "manage-certs" : "my-certs"
  );
  const [verifyCode, setVerifyCode] = useState("");
  const [verifyResult, setVerifyResult] = useState<string>("");
  const [tplForm, setTplForm] = useState({ event: "", name: "", title: "Certificate of Participation", signatory_name: "Event Lead" });
  const [fbForm, setFbForm] = useState({ event: "", rating: 5, comments: "", is_anonymous: false });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const { data: eventsData } = useQuery({
    queryKey: ["events-cf"],
    queryFn: () => apiFetch<PaginatedResponse<EventItem>>("/events/"),
  });

  const { data: myCerts } = useQuery({
    queryKey: ["my-certs"],
    queryFn: () => apiFetch<{ results: CertItem[] }>("/certificates/my-certificates/"),
  });

  const { data: templates } = useQuery({
    queryKey: ["cert-templates"],
    queryFn: () => apiFetch<PaginatedResponse<CertTemplate>>("/certificates/templates/"),
    enabled: canManage,
  });

  const { data: feedbacks } = useQuery({
    queryKey: ["feedback-list"],
    queryFn: () => apiFetch<PaginatedResponse<FeedbackItem>>("/feedback/"),
  });

  const createTpl = useMutation({
    mutationFn: () => apiFetch("/certificates/templates/", { method: "POST", body: JSON.stringify({ ...tplForm, event: Number(tplForm.event) }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cert-templates"] });
      setMsg({ ok: true, text: "Certificate template created." });
    },
    onError: (err) => setMsg({ ok: false, text: err instanceof ApiError ? err.message : "Failed." }),
  });

  const bulkIssue = useMutation({
    mutationFn: (templateId: number) =>
      apiFetch<{ issued: string[]; ineligible: Array<{ email: string }> }>("/certificates/bulk-issue/", {
        method: "POST",
        body: JSON.stringify({ template_id: templateId }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["my-certs"] });
      setMsg({ ok: true, text: `Issued ${res.issued.length} certificates (${res.ineligible.length} ineligible).` });
    },
  });

  const submitFb = useMutation({
    mutationFn: () => apiFetch("/feedback/", { method: "POST", body: JSON.stringify({ ...fbForm, event: Number(fbForm.event) }) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["feedback-list"] });
      setFbForm({ ...fbForm, comments: "" });
      setMsg({ ok: true, text: "Feedback submitted." });
    },
    onError: (err) => setMsg({ ok: false, text: err instanceof ApiError ? err.message : "Failed." }),
  });

  const verifyCert = async () => {
    try {
      const res = await apiFetch<{ valid: boolean; certificate_number: string; recipient_name: string; event_title: string; status: string }>(
        `/certificates/verify/${verifyCode.trim()}/`
      );
      setVerifyResult(
        res.valid
          ? `VALID: ${res.certificate_number} issued to ${res.recipient_name} for ${res.event_title}`
          : `NOT VALID (status: ${res.status})`
      );
    } catch {
      setVerifyResult("Certificate verification code not found.");
    }
  };

  const downloadCertPdf = (id: number, num: string) => {
    fetch(`${API_BASE}/certificates/${id}/pdf/`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    })
      .then((r) => r.blob())
      .then((b) => {
        const u = URL.createObjectURL(b);
        const a = document.createElement("a");
        a.href = u;
        a.download = `${num}.pdf`;
        a.click();
      });
  };

  return (
    <AppShell title="Certificates & Feedback">
      <div className="space-y-5">
        <div>
          <h1 className="text-2xl font-bold">Certificates &amp; Feedback</h1>
          <p className="text-sm text-[#A1A1AA]">Create event certificates, verify authenticity, and collect participant feedback.</p>
        </div>

        {msg && (
          <div className={`p-3 rounded-xl border text-xs ${msg.ok ? "bg-[#22C55E]/10 border-[#22C55E]/40 text-[#22C55E]" : "bg-[#EF4444]/10 border-[#EF4444]/40 text-[#EF4444]"}`}>
            {msg.text}
          </div>
        )}

        <div className="flex flex-wrap gap-2 border-b border-[#2A2A2A] pb-2">
          <button type="button" onClick={() => setTab("my-certs")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "my-certs" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>My Certificates</button>
          {canManage && <button type="button" onClick={() => setTab("manage-certs")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "manage-certs" ? "bg-[#FF7A18] text-[#090909]" : "text-[#A1A1AA]"}`}>Manage Certificates</button>}
          <button type="button" onClick={() => setTab("verify")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "verify" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>Verify Certificate</button>
          <button type="button" onClick={() => setTab("feedback")} className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold ${tab === "feedback" ? "bg-[#E53935] text-white" : "text-[#A1A1AA]"}`}>Feedback</button>
        </div>

        {tab === "my-certs" && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(myCerts?.results || []).map((c) => (
              <div key={c.id} className="glass-card p-5 space-y-2.5">
                <div className="flex justify-between items-center">
                  <span className="font-mono text-xs text-[#FF9F43]">{c.certificate_number}</span>
                  <StatusBadge status={c.status} />
                </div>
                <h3 className="font-bold text-base flex items-center gap-2"><Award className="w-4 h-4 text-[#FF7A18]" /> {c.event_title}</h3>
                <div className="text-xs text-[#71717A]">Verification Code: <code className="text-white">{c.verification_code}</code></div>
                {c.status === "issued" && (
                  <button type="button" onClick={() => downloadCertPdf(c.id, c.certificate_number)} className="px-3.5 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold inline-flex items-center gap-1.5">
                    <Download className="w-3.5 h-3.5" /> Download PDF
                  </button>
                )}
              </div>
            ))}
            {(myCerts?.results || []).length === 0 && <div className="glass-card p-8 text-center text-xs text-[#71717A] md:col-span-2">No certificates issued to you yet.</div>}
          </div>
        )}

        {tab === "manage-certs" && canManage && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <form onSubmit={(e) => { e.preventDefault(); createTpl.mutate(); }} className="glass-card p-5 space-y-3">
              <h2 className="font-semibold text-base">Create Certificate Template</h2>
              <select required value={tplForm.event} onChange={(e) => setTplForm({ ...tplForm, event: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs">
                <option value="">Select Event...</option>
                {(eventsData?.results || []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
              </select>
              <input required placeholder="Template Name" value={tplForm.name} onChange={(e) => setTplForm({ ...tplForm, name: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs" />
              <input required placeholder="Certificate Title" value={tplForm.title} onChange={(e) => setTplForm({ ...tplForm, title: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs" />
              <input required placeholder="Signatory Name" value={tplForm.signatory_name} onChange={(e) => setTplForm({ ...tplForm, signatory_name: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs" />
              <button type="submit" className="w-full py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Save Template</button>
            </form>

            <div className="glass-card p-5 space-y-3">
              <h2 className="font-semibold text-base">Templates &amp; Bulk Issue</h2>
              {(templates?.results || []).map((t) => (
                <div key={t.id} className="glass-elevated p-3 flex justify-between items-center text-xs">
                  <div><div className="font-semibold">{t.name}</div><div className="text-[#71717A]">{t.event_title}</div></div>
                  <button type="button" onClick={() => bulkIssue.mutate(t.id)} className="px-3 py-1.5 rounded-lg bg-[#22C55E] text-[#090909] font-semibold inline-flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Bulk Issue Eligible
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "verify" && (
          <div className="glass-card p-5 max-w-lg space-y-3">
            <h2 className="font-semibold text-base flex items-center gap-2"><ShieldCheck className="w-4 h-4 text-[#22C55E]" /> Public Certificate Verification</h2>
            <div className="flex gap-2">
              <input value={verifyCode} onChange={(e) => setVerifyCode(e.target.value)} placeholder="EVS-CERT-..." className="flex-1 px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs font-mono" />
              <button type="button" onClick={verifyCert} className="px-4 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Verify</button>
            </div>
            {verifyResult && <div className="p-3 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs">{verifyResult}</div>}
          </div>
        )}

        {tab === "feedback" && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <form onSubmit={(e) => { e.preventDefault(); submitFb.mutate(); }} className="glass-card p-5 space-y-3">
              <h2 className="font-semibold text-base flex items-center gap-2"><MessageSquare className="w-4 h-4 text-[#FF7A18]" /> Submit Event Feedback</h2>
              <select required value={fbForm.event} onChange={(e) => setFbForm({ ...fbForm, event: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs">
                <option value="">Select Event...</option>
                {(eventsData?.results || []).map((ev) => <option key={ev.id} value={ev.id}>{ev.title}</option>)}
              </select>
              <select value={fbForm.rating} onChange={(e) => setFbForm({ ...fbForm, rating: Number(e.target.value) })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs">
                {[5, 4, 3, 2, 1].map((n) => <option key={n} value={n}>{n} Stars</option>)}
              </select>
              <textarea rows={3} placeholder="Comments..." value={fbForm.comments} onChange={(e) => setFbForm({ ...fbForm, comments: e.target.value })} className="w-full px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs" />
              <label className="flex items-center gap-2 text-xs text-[#A1A1AA]">
                <input type="checkbox" checked={fbForm.is_anonymous} onChange={(e) => setFbForm({ ...fbForm, is_anonymous: e.target.checked })} /> Submit anonymously
              </label>
              <button type="submit" className="w-full py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold">Submit Feedback</button>
            </form>

            <div className="glass-card p-5 space-y-3">
              <h2 className="font-semibold text-base">Feedback Responses ({feedbacks?.results?.length || 0})</h2>
              {(feedbacks?.results || []).map((f) => (
                <div key={f.id} className="glass-elevated p-3 text-xs space-y-1">
                  <div className="flex justify-between"><strong>{f.participant_name}</strong><span className="text-[#FF9F43]">{f.rating}/5 ★</span></div>
                  <div className="text-[#A1A1AA]">{f.comments || "No comment"}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
