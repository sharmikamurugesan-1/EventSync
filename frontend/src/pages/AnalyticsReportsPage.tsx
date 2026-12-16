import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, Download, FileSpreadsheet } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { API_BASE, apiFetch, getAccessToken } from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import { StatusBadge } from "../components/ui/StatusBadge";
import type { EventItem, PaginatedResponse } from "../types/stage2";

interface AnalyticsData {
  events: { total: number; published: number; completed: number; cancelled: number; upcoming: number };
  registrations: { total: number; approved: number; pending_approval: number; waitlisted: number; cancellation_rate_pct: number };
  attendance: { tickets_issued: number; checked_in: number; attendance_percentage: number; no_show_rate_pct: number };
  volunteers: { total_volunteers: number; active_volunteers: number; completed_shifts: number; total_shifts: number };
  notifications: { queued_demo: number; total_outbox: number; failed_attempts: number };
  operations: { qr_failures: number; otp_failures: number; total_attempts: number };
  trends: { registrations: Array<{ date: string; count: number }>; attendance: Array<{ date: string; count: number }> };
}

interface ReportItem {
  id: number;
  report_code: string;
  report_type: string;
  export_format: string;
  status: string;
  total_records: number;
  created_at: string;
}

export function AnalyticsReportsPage() {
  const qc = useQueryClient();
  const [eventId, setEventId] = useState("");
  const [reportType, setReportType] = useState("attendance");
  const [exportFormat, setExportFormat] = useState("csv");

  const { data: eventsData } = useQuery({
    queryKey: ["events-analytics"],
    queryFn: () => apiFetch<PaginatedResponse<EventItem>>("/events/"),
  });

  const { data: analytics } = useQuery({
    queryKey: ["analytics-overview", eventId],
    queryFn: () => apiFetch<AnalyticsData>(`/analytics/overview/${eventId ? `?event_id=${eventId}` : ""}`),
  });

  const { data: reportsData } = useQuery({
    queryKey: ["reports-list"],
    queryFn: () => apiFetch<PaginatedResponse<ReportItem>>("/reports/"),
  });

  const generateReport = useMutation({
    mutationFn: () =>
      apiFetch("/reports/", {
        method: "POST",
        body: JSON.stringify({
          report_type: reportType,
          export_format: exportFormat,
          event: eventId ? Number(eventId) : null,
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reports-list"] }),
  });

  const downloadReport = (id: number, code: string, fmt: string) => {
    fetch(`${API_BASE}/reports/${id}/download/`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    })
      .then((r) => r.blob())
      .then((b) => {
        const u = URL.createObjectURL(b);
        const a = document.createElement("a");
        a.href = u;
        a.download = `${code}.${fmt}`;
        a.click();
      });
  };

  return (
    <AppShell title="Analytics & Reports">
      <div className="space-y-6">
        <div className="flex flex-wrap justify-between items-center gap-4">
          <div>
            <h1 className="text-2xl font-bold">Rule-Based Analytics &amp; Reports</h1>
            <p className="text-sm text-[#A1A1AA]">Live database aggregations and downloadable CSV, Excel, and PDF reports.</p>
          </div>
          <select
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
            className="px-3.5 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs"
          >
            <option value="">All Events</option>
            {(eventsData?.results || []).map((ev) => (
              <option key={ev.id} value={ev.id}>{ev.title}</option>
            ))}
          </select>
        </div>

        {/* KPI Grid */}
        <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
          <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Events</div><div className="text-2xl font-bold mt-1">{analytics?.events.total ?? 0}</div></div>
          <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Registrations</div><div className="text-2xl font-bold mt-1">{analytics?.registrations.total ?? 0}</div></div>
          <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Attendance %</div><div className="text-2xl font-bold text-[#22C55E] mt-1">{analytics?.attendance.attendance_percentage ?? 0}%</div></div>
          <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Volunteers</div><div className="text-2xl font-bold text-[#FF7A18] mt-1">{analytics?.volunteers.total_volunteers ?? 0}</div></div>
          <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Outbox (Demo)</div><div className="text-2xl font-bold mt-1">{analytics?.notifications.total_outbox ?? 0}</div></div>
          <div className="glass-card p-4"><div className="text-xs text-[#A1A1AA]">Scan Failures</div><div className="text-2xl font-bold text-[#EF4444] mt-1">{(analytics?.operations.qr_failures ?? 0) + (analytics?.operations.otp_failures ?? 0)}</div></div>
        </div>

        {/* Recharts Trends */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="glass-card p-5">
            <h2 className="font-semibold text-sm mb-4 flex items-center gap-2"><BarChart3 className="w-4 h-4 text-[#FF7A18]" /> Registration Trend</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics?.trends.registrations || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#2A2A2A" />
                  <XAxis dataKey="date" stroke="#71717A" fontSize={11} />
                  <YAxis stroke="#71717A" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: "#171717", borderColor: "#2A2A2A" }} />
                  <Bar dataKey="count" fill="#FF7A18" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="glass-card p-5">
            <h2 className="font-semibold text-sm mb-4 flex items-center gap-2"><BarChart3 className="w-4 h-4 text-[#22C55E]" /> Attendance Trend</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={analytics?.trends.attendance || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#2A2A2A" />
                  <XAxis dataKey="date" stroke="#71717A" fontSize={11} />
                  <YAxis stroke="#71717A" fontSize={11} allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: "#171717", borderColor: "#2A2A2A" }} />
                  <Bar dataKey="count" fill="#22C55E" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        {/* Report Generator */}
        <div className="glass-card p-5 space-y-4">
          <h2 className="font-semibold text-base flex items-center gap-2"><FileSpreadsheet className="w-4 h-4 text-[#E53935]" /> Generate Exportable Report</h2>
          <div className="flex flex-wrap gap-3 items-center">
            <select value={reportType} onChange={(e) => setReportType(e.target.value)} className="px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs">
              <option value="event_summary">Event Summary</option>
              <option value="registrations">Registrations</option>
              <option value="attendance">Event Attendance</option>
              <option value="session_attendance">Session Attendance</option>
              <option value="volunteers">Volunteers</option>
              <option value="shifts">Volunteer Shifts</option>
              <option value="waitlist">Waitlist</option>
              <option value="tickets">Tickets</option>
              <option value="notifications">Notifications</option>
            </select>
            <select value={exportFormat} onChange={(e) => setExportFormat(e.target.value)} className="px-3 py-2 rounded-xl bg-[#101010] border border-[#2A2A2A] text-xs">
              <option value="csv">CSV</option>
              <option value="xlsx">Excel (XLSX)</option>
              <option value="pdf">PDF</option>
            </select>
            <button type="button" onClick={() => generateReport.mutate()} className="px-4 py-2 rounded-xl bg-[#E53935] text-white text-xs font-semibold">
              {generateReport.isPending ? "Generating..." : "Generate Report"}
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#101010] border-b border-[#2A2A2A] text-[#71717A] uppercase">
                <tr><th className="p-3">Code</th><th className="p-3">Type</th><th className="p-3">Format</th><th className="p-3">Rows</th><th className="p-3">Status</th><th className="p-3">Download</th></tr>
              </thead>
              <tbody className="divide-y divide-[#2A2A2A]">
                {(reportsData?.results || []).map((r) => (
                  <tr key={r.id}>
                    <td className="p-3 font-mono">{r.report_code}</td>
                    <td className="p-3 capitalize">{r.report_type.replace("_", " ")}</td>
                    <td className="p-3 uppercase">{r.export_format}</td>
                    <td className="p-3">{r.total_records}</td>
                    <td className="p-3"><StatusBadge status={r.status} /></td>
                    <td className="p-3">
                      {r.status === "completed" && (
                        <button type="button" onClick={() => downloadReport(r.id, r.report_code, r.export_format)} className="text-[#FF9F43] inline-flex items-center gap-1 hover:underline">
                          <Download className="w-3.5 h-3.5" /> Download
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
